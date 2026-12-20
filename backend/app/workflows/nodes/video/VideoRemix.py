"""Non-destructive CLIPTORA video remix nodes.

Each transformation consumes/returns a versioned JSON clip_manifest. Only
video.remix_render calls FFmpeg; preview operations never transcode media.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import random
import re
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

from app.workflows.engine.Node import Node
from app.workflows.engine.InputResolver import resolve_input_path
from app.workflows.storage.MediaStorage import run_media_dir
from app.helpers import Media as media

PREFIX = 'video.remix_'
RENDER_CHUNK_SIZE = 12
RENDER_CACHE_VERSION = 1


def _num(value: Any, label: str, minimum: float = 0, maximum: float = 86400) -> float:
    try:
        parsed = float(value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError(f'{label} must be a finite number') from exc
    if not math.isfinite(parsed) or not minimum <= parsed <= maximum:
        raise ValueError(f'{label} must be between {minimum} and {maximum}')
    return parsed


def _render_chunk_key(
    source: Path,
    clips: list[dict[str, Any]],
    *,
    width: int,
    height: int,
    audio: bool,
) -> str:
    """Return a content key so completed chunks survive node/run retries."""
    stat = source.stat()
    payload = {
        'version': RENDER_CACHE_VERSION,
        'source': str(source.resolve()),
        'source_size': stat.st_size,
        'source_mtime_ns': stat.st_mtime_ns,
        'width': width,
        'height': height,
        'audio': audio,
        'clips': clips,
    }
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(',', ':'),
    ).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def _filter_file_command(
    command: list[str],
    filters: list[str],
    script: Path,
    *,
    timeout: int,
    total_seconds: float,
    progress_callback=None,
) -> None:
    """Run a filtergraph file with fallbacks for older FFmpeg builds."""
    script.write_text(';'.join(filters), encoding='utf-8')
    try:
        media.tool_progress(
            *command,
            timeout=timeout,
            total_seconds=total_seconds,
            progress_callback=progress_callback,
        )
        return
    except RuntimeError as exc:
        message = str(exc).casefold()
        if 'unrecognized option' not in message or 'filter_complex' not in message:
            raise

    legacy = list(command)
    legacy[legacy.index('-/filter_complex')] = '-filter_complex_script'
    try:
        media.tool_progress(
            *legacy,
            timeout=timeout,
            total_seconds=total_seconds,
            progress_callback=progress_callback,
        )
        return
    except RuntimeError as exc:
        message = str(exc).casefold()
        if 'unrecognized option' not in message or 'filter_complex_script' not in message:
            raise

    inline = list(legacy)
    option_index = inline.index('-filter_complex_script')
    inline[option_index:option_index + 2] = ['-filter_complex', ';'.join(filters)]
    if len(subprocess.list2cmdline(inline)) >= 30000:
        raise RuntimeError(
            'This FFmpeg build does not support filtergraph files, and the '
            'remix graph is too large for the Windows command line. Update '
            'FFmpeg to a current build.'
        )
    media.tool_progress(
        *inline,
        timeout=timeout,
        total_seconds=total_seconds,
        progress_callback=progress_callback,
    )


def _render_chunk(
    source: Path,
    clips: list[dict[str, Any]],
    target: Path,
    *,
    width: int,
    height: int,
    audio: bool,
    progress_callback=None,
) -> None:
    """Seek directly to each clip and encode one bounded, resumable chunk."""
    filters: list[str] = []
    concat: list[str] = []
    command = [
        'ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
        '-nostats', '-progress', 'pipe:1', '-y',
    ]
    chunk_duration = sum(float(clip['duration']) for clip in clips)

    for index, clip in enumerate(clips):
        start = float(clip['source_start'])
        source_seconds = max(1 / 240, float(clip['source_end']) - start)
        command.extend([
            '-ss', f'{start:.6f}',
            '-t', f'{source_seconds:.6f}',
            '-i', str(source),
        ])
        zoom = _num(
            (clip.get('transforms') or {}).get('zoom', 1),
            'Zoom', 1, 3,
        )
        chain = f'[{index}:v:0]setpts=PTS-STARTPTS'
        if clip.get('freeze_frame'):
            padding = max(0.0, float(clip['duration']) - source_seconds)
            chain += f',tpad=stop_mode=clone:stop_duration={padding:.6f}'
        chain += f',trim=duration={float(clip["duration"]):.6f},setpts=PTS-STARTPTS'
        if zoom > 1:
            chain += (
                f',crop=trunc(iw/{zoom:.6f}/2)*2:'
                f'trunc(ih/{zoom:.6f}/2)*2:(iw-ow)/2:(ih-oh)/2'
            )
        chain += f',scale={width}:{height},setsar=1,format=yuv420p[v{index}]'
        filters.append(chain)
        concat.append(f'[v{index}]')

        if audio:
            filters.append(
                f'[{index}:a:0]asetpts=PTS-STARTPTS,aresample=48000,'
                f'apad=whole_dur={float(clip["duration"]):.6f},'
                f'atrim=duration={float(clip["duration"]):.6f}[a{index}]'
            )
            concat.append(f'[a{index}]')

    filters.append(
        ''.join(concat)
        + f'concat=n={len(clips)}:v=1:a={int(audio)}[joinedv]'
        + ('[joineda]' if audio else '')
    )
    filters.append(
        f'[joinedv]trim=duration={chunk_duration:.6f},'
        'setpts=PTS-STARTPTS[outv]'
    )
    if audio:
        filters.append(
            f'[joineda]atrim=duration={chunk_duration:.6f},'
            'asetpts=PTS-STARTPTS[outa]'
        )

    temporary = target.with_suffix('.tmp.mp4')
    temporary.unlink(missing_ok=True)
    script = target.with_suffix('.filters.txt')
    command.extend(['-/filter_complex', str(script), '-map', '[outv]'])
    if audio:
        command.extend(['-map', '[outa]'])
    else:
        command.append('-an')
    command.extend([
        '-c:v', 'libx264', '-preset', 'veryfast', '-pix_fmt', 'yuv420p',
        '-crf', '20',
    ])
    if audio:
        command.extend(['-c:a', 'aac', '-b:a', '192k'])
    command.extend(['-movflags', '+faststart', str(temporary)])

    try:
        _filter_file_command(
            command,
            filters,
            script,
            timeout=1800,
            total_seconds=chunk_duration,
            progress_callback=progress_callback,
        )
        if not temporary.is_file() or temporary.stat().st_size <= 0:
            raise RuntimeError('FFmpeg produced no render chunk')
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
        script.unlink(missing_ok=True)


def _int(value: Any, label: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool):
        raise ValueError(f'{label} must be an integer')
    try:
        n = int(value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError(f'{label} must be an integer') from exc
    if str(n) != str(value).strip() and not (isinstance(value, float) and value.is_integer()):
        raise ValueError(f'{label} must be an integer')
    if not minimum <= n <= maximum:
        raise ValueError(f'{label} must be between {minimum} and {maximum}')
    return n


def _label(index: int) -> str:
    result = ''
    while True:
        index, r = divmod(index, 26)
        result = chr(65 + r) + result
        if index == 0:
            return result
        index -= 1


def _extract(outputs: dict[str, Any], path: str, field: str) -> Any:
    if path.strip():
        value = resolve_input_path(outputs, path)
        if isinstance(value, dict) and field in value:
            return value[field]
        return value
    candidates = []
    for item in outputs.values():
        if not isinstance(item, dict):
            continue
        if field in item:
            candidates.append(item[field])
        elif field == 'highlights' and isinstance(item.get('json'), dict) and 'highlights' in item['json']:
            candidates.append(item['json']['highlights'])
        elif field == 'highlights' and 'compact_highlights' in item:
            candidates.append(item['compact_highlights'])
    if len(candidates) != 1:
        raise ValueError(f'Connect exactly one {field} source or select Input Data path')
    return candidates[0]


def _highlights(outputs: dict[str, Any], path: str) -> list[dict]:
    value = _extract(outputs, path, 'highlights')
    if not isinstance(value, list):
        raise ValueError('Highlights input must be a JSON array')
    return value



def _normalize_timed_words(value: Any) -> list[dict[str, Any]]:
    """Normalize original Whisper word timings in source-video seconds.

    The word's midpoint is its unique owner when intervals are subdivided. This
    prevents a word from being narrated twice on two neighboring clips.
    """
    if not isinstance(value, list):
        raise ValueError('Word timings must be a words[] array from Transcribe Every Word')
    normalized: list[dict[str, Any]] = []
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            raise ValueError(f'Invalid timed word #{index + 1}')
        word = str(item.get('text') or item.get('word') or '').strip()
        if not word:
            continue
        start = _num(item.get('start'), f'Word #{index + 1} start')
        end = _num(item.get('end'), f'Word #{index + 1} end')
        if end <= start:
            raise ValueError(f'Word #{index + 1} has nonpositive duration')
        normalized.append({
            'id': item.get('id', index + 1),
            'text': word,
            'start': start,
            'end': end,
        })
    normalized.sort(key=lambda item: (item['start'], item['end']))
    return normalized


def _connected_timed_words(outputs: dict[str, Any]) -> list[dict[str, Any]] | None:
    """Read a directly connected Whisper output, without inventing missing data."""
    candidates = [item['words'] for item in outputs.values()
                  if isinstance(item, dict) and isinstance(item.get('words'), list)]
    if not candidates:
        return None
    if any(candidate != candidates[0] for candidate in candidates[1:]):
        raise ValueError('Multiple different word-timing sources: connect one Transcribe Every Word output')
    return _normalize_timed_words(candidates[0])


def _interval_words(words: list[dict[str, Any]], left: float, right: float) -> list[dict[str, Any]]:
    """Assign every word to at most one adjoining interval using its midpoint."""
    return [word for word in words
            if left <= (word['start'] + word['end']) / 2 < right]


def _spoken_text(words: list[dict[str, Any]]) -> str:
    text = ' '.join(word['text'] for word in words)
    if len(text) > 5000:
        raise ValueError('Clip narration exceeds 5000 characters; split the clip further')
    return text


def _word_aligned_edges(start: float, end: float, count: int,
                        words: list[dict[str, Any]], minimum: float,
                        maximum: float) -> tuple[list[float], int]:
    """Prefer breaks between Whisper words while preserving clip duration bounds.

    If there is no feasible word break, keep the time-based split instead of
    silently generating a clip outside the configured duration range.
    """
    if count <= 1:
        return [start, end], 0
    duration = end - start
    typical = duration / count
    effective_min = min(minimum, typical)
    effective_max = max(maximum, typical)
    ordered = _interval_words(words, start, end)
    choices: list[float] = []
    for previous, following in zip(ordered, ordered[1:]):
        # In a pause the midpoint is a safe, natural cut position. When Whisper
        # words overlap, put the boundary between their word midpoints.
        if previous['end'] <= following['start']:
            candidate = (previous['end'] + following['start']) / 2
        else:
            candidate = (
                (previous['start'] + previous['end']) / 2
                + (following['start'] + following['end']) / 2
            ) / 2
        if start < candidate < end:
            choices.append(candidate)
    edges = [start]
    unsnapped = 0
    for boundary_index in range(1, count):
        remaining = count - boundary_index
        lower = max(edges[-1] + effective_min, end - remaining * effective_max)
        upper = min(edges[-1] + effective_max, end - remaining * effective_min)
        ideal = start + duration * boundary_index / count
        if lower > upper + 1e-7:
            raise ValueError('Impossible clip duration bounds during word alignment')
        options = [value for value in choices if lower - 1e-8 <= value <= upper + 1e-8
                   and value > edges[-1] + 1e-8]
        if options:
            chosen = min(options, key=lambda value: (abs(value - ideal), value))
        else:
            unsnapped += 1
            chosen = min(max(ideal, lower), upper)
        edges.append(chosen)
    edges.append(end)
    return edges, unsnapped

def _manifest(outputs: dict[str, Any], path: str) -> dict:
    value = None

    if not path:
        candidates = [
            item['clip_manifest']
            for item in outputs.values()
            if (
                isinstance(item, dict)
                and isinstance(item.get('clip_manifest'), dict)
            )
        ]
        voiced = [
            manifest
            for manifest in candidates
            if any(
                isinstance(group.get('voiceover'), dict)
                for group in manifest.get('groups') or []
                if isinstance(group, dict)
            )
        ]
        silent = [manifest for manifest in candidates if manifest not in voiced]

        if len(voiced) == 1 and silent:
            def edit_score(manifest: dict) -> tuple[int, int, int]:
                groups = manifest.get('groups') or []
                clips = [
                    clip
                    for group in groups
                    if isinstance(group, dict)
                    for clip in group.get('clips') or []
                    if isinstance(clip, dict)
                ]
                return (
                    sum(bool(clip.get('transforms')) for clip in clips),
                    sum(bool(clip.get('duplicate_of')) for clip in clips),
                    len(clips),
                )

            value = copy.deepcopy(max(silent, key=edit_score))
            voice_groups = {
                str(group.get('group_id')): group
                for group in voiced[0].get('groups') or []
                if isinstance(group, dict)
            }
            expected = {
                str(group.get('group_id'))
                for group in value.get('groups') or []
                if isinstance(group, dict)
            }

            if set(voice_groups) != expected:
                raise ValueError(
                    'Voice-over groups do not match the edited montage groups'
                )

            for group in value['groups']:
                source_group = voice_groups[str(group.get('group_id'))]
                group['voiceover'] = copy.deepcopy(source_group['voiceover'])
                if source_group.get('narration_text'):
                    group['narration_text'] = source_group['narration_text']

    if value is None:
        value = _extract(outputs, path, 'clip_manifest')
    if not isinstance(value, dict) or value.get('version') != 1 or not isinstance(value.get('groups'), list):
        raise ValueError('Expected clip_manifest version 1 with groups array')
    result = copy.deepcopy(value)
    seen: set[str] = set()
    for group in result['groups']:
        if not isinstance(group, dict) or not isinstance(group.get('clips'), list):
            raise ValueError('Invalid clip group')
        for clip in group['clips']:
            if not isinstance(clip, dict):
                raise ValueError('Invalid clip entry')
            key = str(clip.get('instance_id') or '')
            if not key or key in seen:
                raise ValueError('Clip instance IDs must be nonempty and unique')
            seen.add(key)
            a = _num(clip.get('source_start'), 'clip start')
            b = _num(clip.get('source_end'), 'clip end')
            if b <= a:
                raise ValueError('Clip end must be greater than start')
    return result


def _include_original_audio(manifest: dict, cfg: dict) -> bool:
    """A dedicated audio-policy node overrides the render checkbox."""
    policy = manifest.get('audio_policy')
    if (
        isinstance(policy, dict)
        and policy.get('include_original_audio') is False
    ):
        return False
    return bool(cfg.get('include_audio', True))


def _clip_seconds(clip: dict) -> float:
    value = clip.get('timeline_duration')
    if value is not None:
        return _num(value, 'Clip timeline duration', 1 / 240, 86400)
    return _num(clip.get('source_end'), 'Clip end') - _num(
        clip.get('source_start'), 'Clip start'
    )


def _set_clip_seconds(clip: dict, seconds: float) -> None:
    seconds = _num(seconds, 'Clip timeline duration', 1 / 240, 86400)
    if (clip.get('transforms') or {}).get('freeze_frame'):
        clip['timeline_duration'] = round(seconds, 6)
    else:
        clip['source_end'] = round(float(clip['source_start']) + seconds, 6)
        clip.pop('timeline_duration', None)
    clip['duration'] = round(seconds, 6)


def _source_video_duration(source: Path | None) -> float | None:
    if source is None or not source.is_file():
        return None
    try:
        probe = subprocess.run(
            ['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
             '-of', 'default=noprint_wrappers=1:nokey=1', str(source)],
            capture_output=True, text=True, timeout=20, check=True,
        )
        return _num(probe.stdout.strip(), 'Source duration', 0.001, 86400)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def _match_montage_to_audio(
    manifest: dict,
    *,
    source_duration: float | None,
    cfg: dict,
) -> tuple[dict, dict]:
    """Make every group timeline follow its measured narration duration."""
    result = copy.deepcopy(manifest)
    fps = _num(cfg.get('target_fps', 30), 'Target FPS', 1, 240)
    frame = 1.0 / fps
    min_clip = _num(cfg.get('minimum_visual_seconds', 0.35),
                    'Minimum visual seconds', frame, 10)
    context_window = _num(cfg.get('context_window_seconds', 12),
                          'Context window seconds', 0, 120)
    max_context_clip = _num(cfg.get('max_context_clip_seconds', 3),
                            'Maximum context clip seconds', frame, 30)
    max_freeze = _num(cfg.get('max_freeze_seconds', 0.6),
                      'Maximum freeze seconds', 0, 5)
    seed = _int(cfg.get('smart_seed', 42), 'Smart montage seed',
                -2147483648, 2147483647)
    reports = []

    for group in result['groups']:
        gid = str(group.get('group_id') or '')
        voice = group.get('voiceover')
        if not isinstance(voice, dict):
            raise ValueError(f'Audio-first montage requires voice-over for {gid}')

        target = _num(
            voice.get('measured_duration', voice.get('duration')),
            f'Voice duration for {gid}', frame, 86400,
        )
        clips = [copy.deepcopy(clip) for clip in group['clips']]
        if not clips:
            raise ValueError(f'Group {gid} has no visual clips')

        before = sum(_clip_seconds(clip) for clip in clips)
        actions = {'trimmed': 0, 'context_added': 0,
                   'duplicated': 0, 'freeze_frames': 0, 'removed': 0}

        # Audio is shorter: discard expendable duplicates first, then shorten
        # the longest remaining shots without changing their instance IDs.
        excess = before - target
        if excess > frame:
            for index in range(len(clips) - 1, -1, -1):
                clip = clips[index]
                duration = _clip_seconds(clip)
                if (
                    clip.get('duplicate_of') is not None
                    and len(clips) > 1
                    and duration <= excess + frame
                ):
                    excess -= duration
                    clips.pop(index)
                    actions['removed'] += 1

            while excess > frame and len(clips) > 1:
                removable = [
                    clip for clip in clips
                    if _clip_seconds(clip) <= excess + frame
                ]
                if not removable:
                    break
                clip = max(removable, key=_clip_seconds)
                excess -= _clip_seconds(clip)
                clips.remove(clip)
                actions['removed'] += 1

            while excess > frame:
                candidates = [
                    clip for clip in clips
                    if _clip_seconds(clip) > min_clip + frame
                ]
                if not candidates:
                    if len(clips) <= 1:
                        raise ValueError(
                            f'Cannot shorten {gid} to its narration duration'
                        )
                    removed = clips.pop()
                    excess -= _clip_seconds(removed)
                    actions['removed'] += 1
                    continue

                clip = max(candidates, key=_clip_seconds)
                available = _clip_seconds(clip) - min_clip
                change = min(excess, available)
                _set_clip_seconds(clip, _clip_seconds(clip) - change)
                clip.setdefault('audio_first', {})['trimmed_seconds'] = round(change, 6)
                actions['trimmed'] += 1
                excess -= change

        current = sum(_clip_seconds(clip) for clip in clips)
        gap = target - current

        # Audio is longer: use adjacent source context from the same highlight
        # before creating any synthetic repetition.
        if gap > frame and source_duration is not None and context_window > 0:
            source_left = min(float(clip['source_start']) for clip in clips)
            source_right = max(float(clip['source_end']) for clip in clips)
            after_limit = min(source_duration, source_right + context_window)
            before_limit = max(0.0, source_left - context_window)
            context_ranges = [(source_right, after_limit), (before_limit, source_left)]
            context_index = 0

            for start, end in context_ranges:
                cursor = start
                while gap > frame and end - cursor > frame:
                    seconds = min(gap, max_context_clip, end - cursor)
                    if seconds <= frame:
                        break
                    context_index += 1
                    template = clips[-1] if start == source_right else clips[0]
                    context = copy.deepcopy(template)
                    context['instance_id'] = f'{gid}_context_{context_index:04d}'
                    context['clip_id'] = context['instance_id']
                    context['original_clip_id'] = context['instance_id']
                    context['duplicate_of'] = None
                    context['source_start'] = round(cursor, 6)
                    context['source_end'] = round(cursor + seconds, 6)
                    context['selected_text'] = ''
                    context['text_source'] = 'adjacent_context'
                    context['transforms'] = dict(context.get('transforms') or {})
                    context['audio_first'] = {'strategy': 'adjacent_context'}
                    _set_clip_seconds(context, seconds)
                    clips.append(context)
                    actions['context_added'] += 1
                    gap -= seconds
                    cursor += seconds

        # If contextual source is exhausted, repeat a relevant clip from this
        # group with deterministic zoom/reframe variation.
        rng = _rng(seed, gid)
        duplicate_index = 0
        originals = [clip for clip in clips if clip.get('duplicate_of') is None]
        while gap > max(max_freeze, frame) and originals:
            source_clip = originals[duplicate_index % len(originals)]
            seconds = min(gap, _clip_seconds(source_clip))
            duplicate_index += 1
            duplicate = copy.deepcopy(source_clip)
            duplicate['instance_id'] = f'{source_clip["instance_id"]}_audiofit_{duplicate_index:04d}'
            duplicate['duplicate_of'] = source_clip['instance_id']
            duplicate['selected_text'] = ''
            duplicate['text_source'] = 'audio_first_duplicate'
            transforms = dict(duplicate.get('transforms') or {})
            transforms.update({
                'zoom': round(max(1.04, float(transforms.get('zoom') or 1))
                              + rng.uniform(0.03, 0.10), 5),
                'position_x': round(rng.uniform(0.42, 0.58), 4),
                'position_y': round(rng.uniform(0.42, 0.58), 4),
            })
            duplicate['transforms'] = transforms
            duplicate['audio_first'] = {'strategy': 'smart_duplicate'}
            _set_clip_seconds(duplicate, seconds)
            clips.append(duplicate)
            actions['duplicated'] += 1
            gap -= seconds

        # A sub-second residual may use a still frame. Render understands the
        # explicit timeline_duration and clones the final frame.
        if gap > frame:
            if gap > max_freeze + frame:
                raise ValueError(f'Cannot fill {gap:.3f}s visual gap for {gid}')
            base = clips[-1]
            freeze = copy.deepcopy(base)
            freeze['instance_id'] = f'{base["instance_id"]}_freeze'
            freeze['clip_id'] = freeze['instance_id']
            freeze['duplicate_of'] = base['instance_id']
            freeze['source_start'] = round(max(
                float(base['source_start']), float(base['source_end']) - frame
            ), 6)
            freeze['source_end'] = round(float(base['source_end']), 6)
            freeze['selected_text'] = ''
            freeze['text_source'] = 'audio_first_freeze'
            freeze['transforms'] = {
                **dict(freeze.get('transforms') or {}),
                'freeze_frame': True,
            }
            freeze['audio_first'] = {'strategy': 'freeze_frame'}
            _set_clip_seconds(freeze, gap)
            clips.append(freeze)
            actions['freeze_frames'] += 1

        final = sum(_clip_seconds(clip) for clip in clips)
        drift = target - final
        if abs(drift) > frame:
            raise ValueError(
                f'Audio-first sync failed for {gid}: drift {drift:.4f}s'
            )
        if abs(drift) > 1e-6:
            last = clips[-1]
            _set_clip_seconds(last, _clip_seconds(last) + drift)
            final = sum(_clip_seconds(clip) for clip in clips)

        for order, clip in enumerate(clips):
            clip['order'] = order
        voice['timeline_duration'] = round(target, 6)
        voice['measured_duration'] = round(target, 6)
        group['clips'] = clips
        group['audio_first'] = {
            'target_audio_seconds': round(target, 6),
            'video_seconds_before': round(before, 6),
            'video_seconds_after': round(final, 6),
            'drift_seconds': round(final - target, 6),
            'drift_frames': round((final - target) * fps, 4),
            **actions,
        }
        reports.append({'group_id': gid, **group['audio_first']})

    return result, {
        'mode': 'audio_first',
        'fps': fps,
        'frame_tolerance_seconds': round(frame, 8),
        'groups': reports,
        'ready': all(abs(item['drift_frames']) <= 1 for item in reports),
    }


def _inspect_preview_audio(path: Path) -> float:
    """Cheap decode sanity check. Never transcodes or writes to the MP3."""
    try:
        completed = subprocess.run(
            ['ffprobe', '-v', 'error', '-select_streams', 'a:0',
             '-show_entries', 'stream=codec_name:format=duration',
             '-of', 'json', str(path)],
            capture_output=True, text=True, timeout=20, check=True,
        )
        info = json.loads(completed.stdout)
        streams = info.get('streams') or []
        if not streams or streams[0].get('codec_name') != 'mp3':
            raise ValueError('not an MP3 audio stream')
        length = _num((info.get('format') or {}).get('duration'),
                      'Probed audio duration', 0.001, 86400)
        return length
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError,
            TypeError, KeyError, ValueError) as exc:
        raise ValueError('MP3 failed FFprobe verification') from exc


def _preview_timeline(manifest: dict, workdir: Path, cfg: dict) -> dict[str, Any]:
    """Build a browser-playable schedule. Never return filesystem paths in it.

    Each voice is checked against this exact run and its clip instance ID.
    The authenticated /audios/{file_id} endpoint already resolves the ID from
    the run's owned media folder; the browser never receives an arbitrary path.
    """
    workspace = Path(workdir).resolve()
    try:
        allowed = (run_media_dir(workspace) / 'audio' / 'voiceovers').resolve()
    except ValueError:
        # A manifest-only browser preview does not need run-owned media. Keep
        # unit tests and offline planning usable; actual voice files still
        # require the standard owned workflow workspace below.
        allowed = (workspace / 'audio' / 'voiceovers').resolve()
    project_id = workspace.parent.parent.name
    run_id = workspace.name
    if (not project_id.isdecimal() or not run_id.isdecimal()) and any(
        isinstance(clip.get('voiceover'), dict)
        for group in manifest['groups'] for clip in group['clips']
    ):
        raise ValueError('Preview requires a standard CLIPTORA run workspace')

    timeline: list[dict[str, Any]] = []
    missing: list[str] = []
    invalid: list[dict[str, str]] = []
    position = 0.0
    voiced = 0
    silent = 0
    for group in manifest['groups']:
        for clip in group['clips']:
            ident = str(clip['instance_id'])
            length = _clip_seconds(clip)
            script = str(clip.get('selected_text') or '').strip()
            event: dict[str, Any] = {
                'instance_id': ident,
                'group_id': str(group.get('group_id') or ''),
                'label': str(clip.get('label') or ident)[:120],
                'timeline_start': round(position, 6),
                'timeline_end': round(position + length, 6),
                'duration': round(length, 6),
                'source_start': round(float(clip['source_start']), 6),
                'source_end': round(float(clip['source_end']), 6),
                'selected_text': script,
                'transforms': copy.deepcopy(clip.get('transforms') or {}),
                'voiceover': None,
                'voiceover_status': 'silent' if not script else 'missing',
            }
            position += length
            voice = clip.get('voiceover')
            if not isinstance(voice, dict):
                if script:
                    missing.append(ident)
                else:
                    silent += 1
            else:
                try:
                    if str(voice.get('instance_id') or ident) != ident:
                        raise ValueError('voiceover instance_id does not match this clip')
                    raw = voice.get('path')
                    if not isinstance(raw, str) or not raw:
                        raise ValueError('voiceover has no MP3 file path')
                    candidate = Path(raw)
                    if candidate.is_symlink() or candidate.suffix.casefold() != '.mp3':
                        raise ValueError('voiceover is not a regular MP3')
                    resolved = candidate.resolve()
                    if resolved.parent != allowed or not resolved.is_file() or resolved.stat().st_size <= 100:
                        raise ValueError('voiceover MP3 is missing or outside this run')
                    seconds = _num(voice.get('duration'), 'Voice-over duration', 0.001, 86400)
                    verified_seconds = _inspect_preview_audio(resolved)
                    if abs(verified_seconds - seconds) > 0.15:
                        raise ValueError('voiceover duration metadata disagrees with MP3')
                    if verified_seconds > length + 0.12:
                        raise ValueError(f'voiceover {verified_seconds:.2f}s exceeds clip {length:.2f}s')
                    file_id = hashlib.sha256(str(resolved).encode('utf-8')).hexdigest()[:24]
                    event['voiceover'] = {
                        'instance_id': ident,
                        'url': f'/api/v1/workflows/{project_id}/runs/{run_id}/audios/{file_id}',
                        'duration': round(seconds, 6),
                        'filename': resolved.name,
                        'mime_type': 'audio/mpeg',
                    }
                    event['voiceover_status'] = 'ready'
                    voiced += 1
                except (ValueError, OSError, TypeError) as exc:
                    invalid.append({'instance_id': ident, 'reason': str(exc)[:200]})
                    event['voiceover_status'] = 'invalid'
                    if not script:
                        silent += 1
            timeline.append(event)

    group_voiceovers = sum(isinstance(group.get('voiceover'), dict) for group in manifest['groups'])
    issues: list[str] = []
    if missing:
        issues.append(f'{len(missing)} narrated clips have no MP3')
    if invalid:
        issues.append(f'{len(invalid)} voice-over files failed validation')
    if group_voiceovers:
        issues.append('Legacy per-group voiceovers are not supported in per-clip browser preview')

    source_audio = _include_original_audio(manifest, cfg)
    original_volume = _num(cfg.get('original_audio_volume', 0.18), 'Original audio volume', 0, 1)
    return {
        'mode': 'browser',
        'requires_ffmpeg': False,
        'duration': round(position, 6),
        'clips': len(timeline),
        'voiced_clips': voiced,
        'silent_clips': silent,
        'missing_voiceovers': missing,
        'invalid_voiceovers': invalid,
        'issues': issues,
        'ready': not issues,
        'include_original_audio': source_audio,
        'original_audio_volume': original_volume,
        'timeline': timeline,
    }


def _stats(manifest: dict) -> dict:
    groups = manifest['groups']
    clips = [clip for group in groups for clip in group['clips']]
    return {
        'groups': len(groups), 'clips': len(clips),
        'duration': round(sum(_clip_seconds(clip) for clip in clips), 3),
        'duplicates': sum(bool(clip.get('duplicate_of')) for clip in clips),
    }


def _finish(manifest: dict, **extra: Any) -> dict:
    for group in manifest['groups']:
        for index, clip in enumerate(group['clips']):
            clip['order'] = index
            clip['duration'] = round(_clip_seconds(clip), 6)
    return {'clip_manifest': manifest, 'stats': _stats(manifest), **extra}


def _rng(seed: int, group: str) -> random.Random:
    return random.Random(f'cliptora-video-remix:{seed}:{group}')


def _ordered(clips: list[dict], rng: random.Random, avoid_adjacent: bool) -> list[dict]:
    pool = list(clips)
    if not avoid_adjacent:
        rng.shuffle(pool)
        return pool
    counts = Counter(str(clip.get('original_clip_id') or clip['clip_id']) for clip in pool)
    result: list[dict] = []
    while pool:
        previous = str(result[-1].get('original_clip_id') or result[-1]['clip_id']) if result else None
        options = [clip for clip in pool if str(clip.get('original_clip_id') or clip['clip_id']) != previous]
        if not options:
            # An identical neighbor is mathematically unavoidable when one
            # original has more copies than all other originals combined.
            # Keep the best deterministic arrangement instead of failing the
            # entire workflow after earlier expensive AI/TTS stages.
            options = list(pool)
        maximum = max(counts[str(c.get('original_clip_id') or c['clip_id'])] for c in options)
        choices = [c for c in options if counts[str(c.get('original_clip_id') or c['clip_id'])] == maximum]
        chosen = rng.choice(choices)
        pool.remove(chosen)
        counts[str(chosen.get('original_clip_id') or chosen['clip_id'])] -= 1
        result.append(chosen)
    return result


def _cut_plan(manifest: dict) -> list[dict]:
    result = []
    at = 0.0
    for group in manifest['groups']:
        for clip in group['clips']:
            duration = _clip_seconds(clip)
            result.append({
                'instance_id': clip['instance_id'],
                'group_id': group['group_id'],
                'source_start': round(clip['source_start'], 3),
                'source_end': round(clip['source_end'], 3),
                'duration': round(duration, 3),
                'timeline_start': round(at, 3),
                'transforms': clip.get('transforms', {}),
                'freeze_frame': bool(
                    (clip.get('transforms') or {}).get('freeze_frame')
                ),
                'selected_text': str(clip.get('selected_text') or ''),
                'voiceover_status': clip.get('voiceover_status'),
                'voiceover': copy.deepcopy(clip.get('voiceover')) if isinstance(clip.get('voiceover'), dict) else None,
            })
            at += duration
    return result


class VideoRemixNode(Node):
    family = 'video_remix'
    group = 'Video Remix'
    icon = 'lucide:clapperboard'

    @staticmethod
    def _op(action: str, icon: str, label: str, settings: dict) -> dict:
        return {'label': label, 'icon': icon, 'settings': {'input_path': '', **settings},
                'input_types': ['json'], 'output_types': ['json']}

    operations = {
        PREFIX + 'validate': _op.__func__('validate', 'lucide:shield-check', 'Validate Highlights', {'strict_text_match': False}),
        PREFIX + 'cut': _op.__func__('cut', 'lucide:scissors', 'Cut Highlights', {'padding': 0}),
        PREFIX + 'split': _op.__func__('split', 'lucide:split', 'Split Clips', {'min_seconds': 2.0, 'max_seconds': 3.0, 'remainder_policy': 'allow_short', 'require_word_timings': True, 'align_boundaries_to_words': True}),
        PREFIX + 'duplicate': _op.__func__('duplicate', 'lucide:copy', 'Duplicate Clips', {'min_duplicates': 1, 'max_duplicates': 2, 'seed': 42}),
        PREFIX + 'shuffle': _op.__func__('shuffle', 'lucide:shuffle', 'Shuffle Clips', {'seed': 42, 'avoid_adjacent_identical': True}),
        PREFIX + 'zoom': _op.__func__('zoom', 'lucide:zoom-in', 'Zoom & Reframe', {'min_zoom_percent': 10.0, 'max_zoom_percent': 20.0, 'seed': 42}),
        PREFIX + 'merge': _op.__func__('merge', 'lucide:combine', 'Merge Clips', {}),
        PREFIX + 'attach_voice': _op.__func__('attach_voice', 'lucide:audio-lines', 'Attach Voice-over to Groups', {}),
        PREFIX + 'preview': _op.__func__('preview', 'lucide:monitor-play', 'Preview Montage', {
            'include_audio': True, 'original_audio_volume': 0.18,
            'require_clip_voiceovers': False, 'require_group_voiceovers': True,
            'audio_first': True, 'target_fps': 30,
            'minimum_visual_seconds': 0.35, 'context_window_seconds': 12,
            'max_context_clip_seconds': 3, 'max_freeze_seconds': 0.6,
            'smart_seed': 42,
        }),
        PREFIX + 'render': _op.__func__('render', 'lucide:film', 'Render Remix MP4', {
            'include_audio': True, 'original_audio_volume': 0.18,
            'require_group_voiceovers': True, 'require_clip_voiceovers': False,
            'validate_audio_sync': True, 'target_fps': 30,
        }),
    }

    for _action in ('cut', 'split', 'duplicate', 'shuffle', 'zoom', 'merge', 'attach_voice'):
        operations[PREFIX + _action]['output_contract'] = {
            'type': 'object', 'properties': {
                'clip_manifest': {'type': 'object', 'x-semantic': 'clip_manifest', 'x-contract-version': 1,
                                  'properties': {
                                      'version': {'type': 'integer', 'const': 1},
                                      'groups': {'type': 'array', 'items': {'type': 'object'}}},
                                  'required': ['version', 'groups']},
                'stats': {'type': 'object'},
            }, 'required': ['clip_manifest', 'stats'],
        }

    parameter_fields = {
        kind: {'input_path': {'type': 'string', 'title': 'Input Data', 'widget': 'upstream', 'accepts': ['json']}}
        for kind in operations
    }

    parameter_fields[PREFIX + 'split'].update({
        'min_seconds': {'type': 'number', 'title': 'Min Clip (seconds)', 'minimum': 0.1, 'maximum': 60, 'expression': True},
        'max_seconds': {'type': 'number', 'title': 'Max Clip (seconds)', 'minimum': 0.1, 'maximum': 60, 'expression': True},
        'remainder_policy': {'type': 'string', 'title': 'Short Remainders', 'enum': ['allow_short', 'keep', 'skip', 'error']},
        'require_word_timings': {'type': 'boolean', 'title': 'Require Word Timings for Narrated Splits'},
        'align_boundaries_to_words': {'type': 'boolean', 'title': 'Prefer Cuts Between Spoken Words'},
    })

    parameter_fields[PREFIX + 'duplicate'].update({
        'min_duplicates': {'type': 'integer', 'title': 'Min Copies per Group', 'minimum': 0, 'maximum': 200},
        'max_duplicates': {'type': 'integer', 'title': 'Max Copies per Group', 'minimum': 0, 'maximum': 200},
        'seed': {'type': 'integer', 'title': 'Random Seed'},
    })

    parameter_fields[PREFIX + 'zoom'].update({
        'min_zoom_percent': {'type': 'number', 'title': 'Minimum Zoom Increase (%)', 'minimum': 0, 'maximum': 200},
        'max_zoom_percent': {'type': 'number', 'title': 'Maximum Zoom Increase (%)', 'minimum': 0, 'maximum': 200},
        'seed': {'type': 'integer', 'title': 'Random Seed'},
    })

    parameter_fields[PREFIX + 'preview'].update({
        'include_audio': {'type': 'boolean', 'title': 'Include Original Audio'},
        'original_audio_volume': {'type': 'number', 'title': 'Original Audio Volume with Voice-over',
                                  'minimum': 0, 'maximum': 1, 'default': 0.18},
        'require_clip_voiceovers': {'type': 'boolean', 'title': 'Require Voice-over for Every Clip with Text'},
        'require_group_voiceovers': {'type': 'boolean', 'title': 'Require Voice-over for Every Group'},
        'audio_first': {'type': 'boolean', 'title': 'Audio-First Smart Duration Matching'},
        'target_fps': {'type': 'number', 'title': 'Target FPS', 'minimum': 1, 'maximum': 240},
        'minimum_visual_seconds': {'type': 'number', 'title': 'Minimum Visual Clip Seconds', 'minimum': 0.05, 'maximum': 10},
        'context_window_seconds': {'type': 'number', 'title': 'Adjacent Context Window', 'minimum': 0, 'maximum': 120},
        'max_context_clip_seconds': {'type': 'number', 'title': 'Maximum Added Context Clip', 'minimum': 0.05, 'maximum': 30},
        'max_freeze_seconds': {'type': 'number', 'title': 'Maximum Final Freeze Frame', 'minimum': 0, 'maximum': 5},
        'smart_seed': {'type': 'integer', 'title': 'Smart Matching Seed'},
    })

    parameter_fields[PREFIX + 'render'].update({
        'include_audio': {'type': 'boolean', 'title': 'Include Original Audio'},
        'require_group_voiceovers': {'type': 'boolean', 'title': 'Require Voice-over for Every Group'},
        'require_clip_voiceovers': {'type': 'boolean', 'title': 'Require Voice-over for Every Clip with Text'},
        'validate_audio_sync': {'type': 'boolean', 'title': 'Validate Audio/Video Frame Sync'},
        'target_fps': {'type': 'number', 'title': 'Target FPS', 'minimum': 1, 'maximum': 240},
        'original_audio_volume': {'type': 'number', 'title': 'Original Audio Volume with Voice-over',
                                  'minimum': 0, 'maximum': 1, 'default': 0.18},
    })

    parameter_fields[PREFIX + 'shuffle'].update({
        'seed': {'type': 'integer', 'title': 'Random Seed'},
        'avoid_adjacent_identical': {'type': 'boolean', 'title': 'Prevent Identical Neighbors'},
    })

    def execute_operation(self, operation, node, outputs, source, workdir):
        cfg = node.get('settings') or {}
        path = str(cfg.get('input_path') or '')
        action = operation.removeprefix(PREFIX)

        if action == 'validate':
            candidates = _highlights(outputs, path)
            strict = bool(cfg.get('strict_text_match', False))
            direct_words = _connected_timed_words(outputs)
            if strict and direct_words is None:
                raise ValueError(
                    'Strict text matching requires a direct connection from '
                    'Transcribe Every Word to Validate Highlights'
                )

            validated, rejected = [], []
            known_duration = None
            if source is not None and source.is_file():
                try:
                    details = subprocess.run(
                        ['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                         '-of', 'default=noprint_wrappers=1:nokey=1', str(source)],
                        capture_output=True, text=True, timeout=20, check=True,
                    )
                    known_duration = _num(details.stdout.strip(), 'video duration')
                except (subprocess.SubprocessError, ValueError, FileNotFoundError):
                    pass

            for index, entry in enumerate(candidates):
                try:
                    if not isinstance(entry, dict):
                        raise ValueError('Not a highlight object')
                    a = _num(entry.get('start'), 'highlight start')
                    b = _num(entry.get('end'), 'highlight end')
                    if b <= a:
                        raise ValueError('End must follow start')
                    if known_duration is not None and b > known_duration + 0.05:
                        raise ValueError('Highlight ends beyond source video')

                    # Attach the *source* timed words to this highlight, so Cut
                    # and Split can keep them even when Whisper is not connected
                    # directly to those later nodes.
                    if direct_words is not None:
                        timed_words = _interval_words(direct_words, a, b)
                    elif isinstance(entry.get('timed_words'), list):
                        timed_words = _interval_words(
                            _normalize_timed_words(entry['timed_words']), a, b
                        )
                    else:
                        timed_words = None

                    if strict:
                        selected = re.sub(
                            r'\W+', ' ', str(entry.get('selected_text') or '').casefold()
                        ).strip()
                        spoken = re.sub(
                            r'\W+', ' ', _spoken_text(timed_words or []).casefold()
                        ).strip()
                        if not selected or selected != spoken:
                            raise ValueError('Selected text does not match timed transcript')

                    item = {
                        **entry,
                        'start': a,
                        'end': b,
                        'duration': round(b - a, 3),
                    }
                    if timed_words is not None:
                        item['timed_words'] = timed_words
                    validated.append(item)
                except (ValueError, TypeError) as exc:
                    rejected.append({'index': index, 'reason': str(exc)})

            return {
                'highlights': validated,
                'rejected': rejected,
                'stats': {
                    'valid': len(validated),
                    'rejected': len(rejected),
                    'word_timings_available': direct_words is not None
                    or any(isinstance(item.get('timed_words'), list) for item in validated),
                },
            }

        if action == 'cut':
            candidates = _highlights(outputs, path)
            direct_words = _connected_timed_words(outputs)
            padding = _num(cfg.get('padding', 0), 'padding', 0, 30)
            groups = []
            warnings = []

            for index, entry in enumerate(candidates):
                if not isinstance(entry, dict):
                    raise ValueError('Invalid highlight entry')
                selected_start = _num(entry.get('start'), 'highlight start')
                selected_end = _num(entry.get('end'), 'highlight end')
                if selected_end <= selected_start:
                    raise ValueError('Highlight end must be greater than start')
                start = max(0, selected_start - padding)
                end = selected_end + padding
                gid = f'group_{index + 1:04d}'
                cid = f'{gid}_clip_0001'

                if isinstance(entry.get('timed_words'), list):
                    timed_words = _interval_words(
                        _normalize_timed_words(entry['timed_words']),
                        selected_start, selected_end,
                    )
                elif direct_words is not None:
                    timed_words = _interval_words(direct_words, selected_start, selected_end)
                else:
                    timed_words = None

                original_text = str(entry.get('selected_text') or entry.get('text') or '').strip()
                if timed_words is not None and not timed_words and original_text:
                    raise ValueError(
                        f'{gid}: this highlight contains narration text but no '
                        'Whisper words in its source time range. Check source video, '
                        'word offsets and highlight start/end times.'
                    )
                selected_text = _spoken_text(timed_words) if timed_words is not None else original_text[:5000]
                if timed_words is None and original_text:
                    warnings.append(
                        f'{gid}: no word timings attached; connect Transcribe Every Word '
                        'to Validate Highlights (or Cut Highlights) before splitting narrated clips'
                    )

                group = {
                    'group_id': gid,
                    'label': _label(index),
                    'title': str(entry.get('title') or f'Highlight {index + 1}')[:160],
                    'selected_text': selected_text,
                    'word_timing_status': 'available' if timed_words is not None else 'missing',
                    'clips': [{
                        'clip_id': cid,
                        'original_clip_id': cid,
                        'instance_id': cid,
                        'label': f'{_label(index)}1',
                        'selected_text': selected_text,
                        'text_source': 'whisper_words' if timed_words is not None else 'highlight_text',
                        'source_start': round(start, 6),
                        'source_end': round(end, 6),
                        'duration': round(end - start, 3),
                        'order': 0,
                        'transforms': {},
                    }],
                }
                if timed_words is not None:
                    group['timed_words'] = timed_words
                groups.append(group)

            return _finish({'version': 1, 'groups': groups}, warnings=warnings)

        manifest = _manifest(outputs, path)
        warnings = []

        if action == 'split':
            low = _num(cfg.get('min_seconds', 2), 'Minimum clip seconds', 0.1, 60)
            high = _num(cfg.get('max_seconds', 3), 'Maximum clip seconds', 0.1, 60)
            if high < low:
                raise ValueError('Max clip duration cannot be less than min')

            policy = str(cfg.get('remainder_policy') or 'allow_short')
            if policy not in {'allow_short', 'keep', 'skip', 'error'}:
                raise ValueError('Invalid remainder policy')
            require_words = bool(cfg.get('require_word_timings', True))
            align_edges = bool(cfg.get('align_boundaries_to_words', True))
            direct_words = _connected_timed_words(outputs)
            split_stats = {'clips_with_text': 0, 'clips_without_text': 0,
                           'missing_timing_sources': 0, 'non_word_aligned_boundaries': 0}

            for group in manifest['groups']:
                split: list[dict] = []
                # Persisted timed words come from Cut Highlights. A direct
                # Whisper connection is also supported, but not required here.
                if isinstance(group.get('timed_words'), list):
                    group_words = _normalize_timed_words(group['timed_words'])
                elif direct_words is not None:
                    group_words = direct_words
                    group['timed_words'] = _interval_words(
                        direct_words,
                        min(clip['source_start'] for clip in group['clips'])
                        if group['clips'] else 0,
                        max(clip['source_end'] for clip in group['clips'])
                        if group['clips'] else 0,
                    )
                    group['word_timing_status'] = 'available'
                else:
                    group_words = None

                for clip in group['clips']:
                    duration = clip['source_end'] - clip['source_start']
                    minimum_count = math.ceil((duration - 1e-8) / high)
                    maximum_count = math.floor((duration + 1e-8) / low)

                    if minimum_count <= maximum_count and maximum_count >= 1:
                        count = max(1, minimum_count)
                    elif policy == 'skip':
                        warnings.append(
                            f'Skipped {clip["instance_id"]}: cannot split within duration bounds'
                        )
                        continue
                    elif policy == 'error':
                        raise ValueError(
                            f'Cannot split {clip["instance_id"]} into {low}-{high}s clips'
                        )
                    elif policy == 'keep':
                        if group_words is not None:
                            existing_words = _interval_words(
                                group_words, clip['source_start'], clip['source_end']
                            )
                            clip['selected_text'] = _spoken_text(existing_words)
                            clip['text_source'] = 'whisper_words'
                        split.append(clip)
                        warnings.append(
                            f'Kept {clip["instance_id"]}: outside duration bounds'
                        )
                        if str(clip.get('selected_text') or '').strip():
                            split_stats['clips_with_text'] += 1
                        else:
                            split_stats['clips_without_text'] += 1
                        continue
                    else:
                        count = max(1, minimum_count)
                        warnings.append(
                            f'{clip["instance_id"]}: allowed short section outside minimum duration'
                        )

                    own_words = (
                        _interval_words(group_words, clip['source_start'], clip['source_end'])
                        if group_words is not None else None
                    )
                    has_narration = bool(str(clip.get('selected_text') or
                                             group.get('selected_text') or '').strip())
                    if count > 1 and own_words is None and has_narration:
                        split_stats['missing_timing_sources'] += 1
                        if require_words:
                            raise ValueError(
                                f'Cannot produce correct per-clip text for {clip["instance_id"]}: '
                                'Whisper word timings are missing. Connect Transcribe Every '
                                'Word to Validate Highlights (or Cut Highlights), then rerun '
                                'Validate → Cut → Split.'
                            )
                        warnings.append(
                            f'{clip["instance_id"]}: no word timings; split clips will '
                            'have no narration rather than repeat an entire group script'
                        )

                    if align_edges and own_words is not None:
                        edges, not_aligned = _word_aligned_edges(
                            clip['source_start'], clip['source_end'], count,
                            own_words, low, high,
                        )
                        split_stats['non_word_aligned_boundaries'] += not_aligned
                        if not_aligned:
                            warnings.append(
                                f'{clip["instance_id"]}: {not_aligned} split boundaries '
                                'could not be placed between Whisper words'
                            )
                    else:
                        edges = [
                            clip['source_start'] + duration * i / count
                            for i in range(count + 1)
                        ]

                    for i in range(count):
                        left, right = edges[i], edges[i + 1]
                        new = copy.deepcopy(clip)
                        new['clip_id'] = f'{clip["clip_id"]}_s{i+1:03d}'
                        new['original_clip_id'] = new['clip_id']
                        new['instance_id'] = f'{clip["instance_id"]}_s{i+1:03d}'
                        new['duplicate_of'] = None
                        new['label'] = f"{group.get('label', group['group_id'])}{len(split)+1}"
                        new['source_start'] = round(left, 6)
                        new['source_end'] = round(right, 6)
                        if own_words is not None:
                            selected_words = _interval_words(own_words, left, right)
                            new['selected_text'] = _spoken_text(selected_words)
                            new['text_source'] = 'whisper_words'
                            new['word_start_id'] = selected_words[0]['id'] if selected_words else None
                            new['word_end_id'] = selected_words[-1]['id'] if selected_words else None
                        elif count == 1:
                            new['selected_text'] = str(clip.get('selected_text') or
                                                       group.get('selected_text') or '')[:5000]
                            new['text_source'] = 'highlight_text'
                        else:
                            new['selected_text'] = ''
                            new['text_source'] = 'missing_word_timings'
                        # Splitting invalidates any earlier audio generated for a parent.
                        new.pop('voiceover', None)
                        new.pop('voiceover_status', None)
                        new.pop('voiceover_error', None)
                        if new['selected_text']:
                            split_stats['clips_with_text'] += 1
                        else:
                            split_stats['clips_without_text'] += 1
                        split.append(new)

                group['clips'] = split

            return _finish(manifest, warnings=warnings, split_stats=split_stats)

        elif action == 'duplicate':
            minimum = _int(cfg.get('min_duplicates', 1), 'Min duplicates', 0, 200)
            maximum = _int(cfg.get('max_duplicates', 2), 'Max duplicates', 0, 200)

            if minimum > maximum:
                raise ValueError('Min duplicates cannot exceed max duplicates')

            seed = _int(cfg.get('seed', 42), 'Seed', -2147483648, 2147483647)

            for group in manifest['groups']:
                original = list(group['clips'])
                if not original:
                    continue

                rng = _rng(seed, group['group_id'])
                count = rng.randint(minimum, maximum)

                for i in range(count):
                    source_clip = rng.choice(original)
                    duplicate = copy.deepcopy(source_clip)
                    duplicate['instance_id'] = f'{source_clip["instance_id"]}_copy{i+1:04d}'
                    duplicate['duplicate_of'] = source_clip['instance_id']
                    group['clips'].append(duplicate)

        elif action == 'shuffle':
            seed = _int(cfg.get('seed', 42), 'Seed', -2147483648, 2147483647)
            avoid = bool(cfg.get('avoid_adjacent_identical', True))

            for group in manifest['groups']:
                group['clips'] = _ordered(
                    group['clips'],
                    _rng(seed, group['group_id']),
                    avoid,
                )
                identities = [
                    str(clip.get('original_clip_id') or clip['clip_id'])
                    for clip in group['clips']
                ]
                adjacent = sum(
                    left == right
                    for left, right in zip(identities, identities[1:])
                )
                if avoid and adjacent:
                    warnings.append(
                        f"{group['group_id']}: {adjacent} identical "
                        "neighbor pair(s) were unavoidable after duplication"
                    )

        elif action == 'zoom':
            low = _num(cfg.get('min_zoom_percent', 10), 'Min zoom', 0, 200)
            high = _num(cfg.get('max_zoom_percent', 20), 'Max zoom', 0, 200)

            if low > high:
                raise ValueError('Min zoom cannot exceed max zoom')

            seed = _int(cfg.get('seed', 42), 'Seed', -2147483648, 2147483647)

            for group in manifest['groups']:
                rng = _rng(seed, group['group_id'])

                for clip in group['clips']:
                    factor = round(1 + rng.uniform(low, high) / 100, 5)
                    clip.setdefault('transforms', {})['zoom'] = factor
                    clip['transforms']['position_x'] = 0.5
                    clip['transforms']['position_y'] = 0.5

        elif action == 'attach_voice':
            items = [item['voiceovers'] for item in outputs.values()
                     if isinstance(item, dict) and isinstance(item.get('voiceovers'), list)]
            if len(items) != 1:
                raise ValueError('Attach Voice-over requires exactly one AI Agent voiceovers output')
            entries = items[0]
            expected = {str(group['group_id']) for group in manifest['groups']}
            got = {str(item.get('group_id')) for item in entries if isinstance(item, dict)}
            if len(entries) != len(expected) or got != expected:
                raise ValueError('Each video group must have exactly one matching voice-over')
            folder = (run_media_dir(workdir) / 'audio' / 'voiceovers').resolve()
            by_group = {str(entry['group_id']): entry for entry in entries}
            for group in manifest['groups']:
                entry = by_group[str(group['group_id'])]
                path = Path(str(entry.get('path') or '')).resolve()
                if not path.is_file() or path.parent != folder or path.suffix.lower() != '.mp3':
                    raise ValueError('Voice-over file missing or outside this run')
                group_seconds = sum(float(clip['source_end']) - float(clip['source_start'])
                                    for clip in group['clips'])
                ffprobe = subprocess.run(
                    ['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                     '-of', 'default=noprint_wrappers=1:nokey=1', str(path)],
                    capture_output=True, text=True, timeout=30, check=True,
                )
                seconds = _num(ffprobe.stdout.strip(), 'Voice-over duration', 0.05, 3600)
                if seconds > group_seconds + 0.12:
                    raise ValueError(f'Voice-over for group {group["group_id"]} is too long. '
                                     'Shorten it and regenerate instead of cutting spoken words.')
                group['voiceover'] = {'path': str(path), 'mime_type': 'audio/mpeg',
                                      'duration': round(seconds, 3)}
            return _finish(manifest, cut_plan=_cut_plan(manifest), voiceovers_attached=len(entries))

        elif action in {'merge', 'preview'}:
            if action == 'preview':
                sync = None
                if cfg.get('require_group_voiceovers') is True and any(
                    not isinstance(group.get('voiceover'), dict)
                    for group in manifest['groups']
                ):
                    raise ValueError(
                        'Audio-first Preview requires one Edge-TTS MP3 per group'
                    )
                if cfg.get('audio_first') is True:
                    manifest, sync = _match_montage_to_audio(
                        manifest,
                        source_duration=_source_video_duration(source),
                        cfg=cfg,
                    )
                plan = _cut_plan(manifest)
                output = _finish(
                    manifest,
                    cut_plan=plan,
                    audio_first_sync=sync,
                )
                schedule = _preview_timeline(manifest, workdir, cfg)
                if cfg.get('require_clip_voiceovers') and not schedule['ready']:
                    raise ValueError('Preview cannot verify all clip voiceovers: '
                                     + '; '.join(schedule['issues']))
                output['preview'] = schedule
                return output

            plan = _cut_plan(manifest)
            return _finish(manifest, cut_plan=plan)

        elif action == 'render':
            return self._render(
                manifest,
                cfg,
                source,
                workdir,
                node.get('_progress_callback'),
            )

        else:
            raise ValueError(f'Unsupported video remix operation: {operation}')

        return _finish(manifest, warnings=warnings)

    @staticmethod
    def _render(
        manifest: dict,
        cfg: dict,
        source: Path | None,
        workdir: Path,
        progress_callback=None,
    ) -> dict:
        if source is None or not source.is_file():
            raise ValueError('Render Remix requires a selected source video')

        plan = _cut_plan(manifest)
        total_duration = sum(c['duration'] for c in plan)

        if not plan or len(plan) > 600:
            raise ValueError('Render requires 1 to 600 clips')
        if cfg.get('require_group_voiceovers') and any(
                not isinstance(group.get('voiceover'), dict) for group in manifest['groups']):
            raise ValueError('Voice-over is required for every group. Connect Attach Voice-over to Groups before Render.')
        if cfg.get('validate_audio_sync', True):
            fps = _num(cfg.get('target_fps', 30), 'Target FPS', 1, 240)
            tolerance = 1.0 / fps
            for group in manifest['groups']:
                voice = group.get('voiceover')
                if not isinstance(voice, dict):
                    continue
                audio_seconds = _num(
                    voice.get('measured_duration', voice.get('duration')),
                    'Measured voice-over duration', tolerance, 86400,
                )
                video_seconds = sum(_clip_seconds(clip) for clip in group['clips'])
                if abs(video_seconds - audio_seconds) > tolerance + 1e-6:
                    raise ValueError(
                        f'Final synchronization failed for {group.get("group_id")}: '
                        f'video={video_seconds:.4f}s, audio={audio_seconds:.4f}s, '
                        f'tolerance={tolerance:.4f}s'
                    )
        missing_clip_voiceovers = [
            str(clip.get('instance_id'))
            for group in manifest['groups']
            for clip in group['clips']
            if str(clip.get('selected_text') or '').strip()
            and not isinstance(clip.get('voiceover'), dict)
        ]
        if cfg.get('require_clip_voiceovers') and missing_clip_voiceovers:
            sample = ', '.join(missing_clip_voiceovers[:8])
            raise ValueError(
                f'{len(missing_clip_voiceovers)} clips with text have no voice-over: {sample}. '
                'Regenerate the missing clip audio before rendering.'
            )

        if any(isinstance(clip.get('voiceover'), dict)
               for group in manifest['groups'] for clip in group['clips']):
            preflight = _preview_timeline(manifest, workdir, cfg)
            if preflight['invalid_voiceovers']:
                raise ValueError('Invalid clip voiceovers: ' + ', '.join(
                    item['instance_id'] + ': ' + item['reason']
                    for item in preflight['invalid_voiceovers'][:5]))

        ffprobe = subprocess.run(
            [
                'ffprobe',
                '-v', 'error',
                '-show_entries', 'stream=codec_type,width,height',
                '-of', 'json',
                str(source),
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )

        streams = json.loads(ffprobe.stdout).get('streams') or []
        video = next(
            (s for s in streams if s.get('codec_type') == 'video'),
            None,
        )

        if not video:
            raise ValueError('Selected source has no video stream')

        width, height = int(video['width']), int(video['height'])

        if width < 2 or height < 2:
            raise ValueError('Invalid source resolution')

        width -= width % 2
        height -= height % 2

        audio = bool(
            _include_original_audio(manifest, cfg)
            and any(s.get('codec_type') == 'audio' for s in streams)
        )

        try:
            folder = run_media_dir(workdir) / 'videos'
        except ValueError:
            folder = Path(workdir) / 'videos'

        folder.mkdir(parents=True, exist_ok=True)

        target = folder / 'final.mp4'

        # A single graph with hundreds of trims makes FFmpeg decode and buffer
        # the long source for every branch. Render small direct-seek chunks
        # instead. The content-addressed project cache is intentionally outside
        # the run folder so a stopped job or a new retry can continue from the
        # last completed chunk.
        cache_root = workdir.resolve().parent.parent / 'render-cache'
        cache_root.mkdir(parents=True, exist_ok=True)
        chunk_paths: list[Path] = []
        completed_seconds = 0.0

        def chunk_progress(event: dict[str, Any]) -> None:
            if not callable(progress_callback):
                return
            current = float(event.get('processed_seconds') or 0)
            processed = min(total_duration, completed_seconds + current)
            enriched = dict(event)
            enriched.update({
                'stage': 'rendering',
                'message': 'Rendering resumable video chunks',
                'progress': round(processed / total_duration * 99, 2),
                'processed_seconds': round(processed, 3),
                'total_seconds': round(total_duration, 3),
            })
            speed = event.get('speed')
            if isinstance(speed, (int, float)) and speed > 0:
                enriched['eta_seconds'] = round(
                    max(0.0, total_duration - processed) / speed,
                    2,
                )
            progress_callback(enriched)

        for offset in range(0, len(plan), RENDER_CHUNK_SIZE):
            clips = plan[offset:offset + RENDER_CHUNK_SIZE]
            key = _render_chunk_key(
                source,
                clips,
                width=width,
                height=height,
                audio=audio,
            )
            chunk = cache_root / f'{key}.mp4'
            duration = sum(float(item['duration']) for item in clips)
            if not chunk.is_file() or chunk.stat().st_size <= 0:
                _render_chunk(
                    source,
                    clips,
                    chunk,
                    width=width,
                    height=height,
                    audio=audio,
                    progress_callback=chunk_progress,
                )
            chunk_paths.append(chunk)
            completed_seconds += duration
            if callable(progress_callback):
                progress_callback({
                    'stage': 'rendering',
                    'message': (
                        f'Rendered chunk {len(chunk_paths)} of '
                        f'{math.ceil(len(plan) / RENDER_CHUNK_SIZE)}'
                    ),
                    'progress': round(completed_seconds / total_duration * 99, 2),
                    'processed_seconds': round(completed_seconds, 3),
                    'total_seconds': round(total_duration, 3),
                    'unit': 'seconds',
                })

        with tempfile.TemporaryDirectory(
            prefix='cliptora-remix-',
            dir=folder,
        ) as tmp:
            output = Path(tmp) / 'output.mp4'
            concat_file = Path(tmp) / 'chunks.txt'
            concat_file.write_text(
                ''.join(
                    "file '" + str(path.resolve()).replace('\\', '/').replace("'", "'\\''") + "'\n"
                    for path in chunk_paths
                ),
                encoding='utf-8',
            )

            def concat_progress(event: dict[str, Any]) -> None:
                if not callable(progress_callback):
                    return
                progress_callback({
                    **event,
                    'stage': 'finalizing',
                    'message': 'Joining completed render chunks',
                    'progress': 99.0,
                    'processed_seconds': round(total_duration, 3),
                    'total_seconds': round(total_duration, 3),
                })

            media.tool_progress(
                'ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
                '-nostats', '-progress', 'pipe:1', '-y',
                '-f', 'concat', '-safe', '0', '-i', str(concat_file),
                '-t', f'{total_duration:.6f}', '-c', 'copy',
                '-movflags', '+faststart', str(output),
                timeout=600,
                total_seconds=total_duration,
                progress_callback=concat_progress,
            )

            if not output.is_file() or output.stat().st_size <= 0:
                raise RuntimeError('FFmpeg produced no output')

            # Add one voice-over per clip at its exact montage timestamp.
            clip_voice_items = [item for item in plan if isinstance(item.get('voiceover'), dict)]
            voice_groups = [g for g in manifest['groups'] if isinstance(g.get('voiceover'), dict)]
            if clip_voice_items and voice_groups:
                raise ValueError('Use either per-clip or per-group voice-overs, not both')
            if clip_voice_items:
                allowed_folder = (run_media_dir(workdir) / 'audio' / 'voiceovers').resolve()
                audio_inputs = []
                lines = []
                for j, item in enumerate(clip_voice_items, 1):
                    candidate = Path(str(item['voiceover'].get('path') or '')).resolve()
                    if (not candidate.is_relative_to(allowed_folder) or candidate.suffix.lower() != '.mp3'
                            or not candidate.is_file()):
                        raise ValueError('Clip voice-over must be a generated MP3 within this run')
                    audio_inputs.extend(['-i', str(candidate)])
                    start = float(item['timeline_start'])
                    duration = float(item['duration'])
                    delay = round(start * 1000)
                    lines.append(f'[{j}:a:0]atrim=duration={duration:.6f},asetpts=PTS-STARTPTS,'
                                 f'apad=whole_dur={duration:.6f},atrim=duration={duration:.6f},'
                                 f'adelay={delay}|{delay},apad=whole_dur={total_duration:.6f},'
                                 f'atrim=duration={total_duration:.6f}[c{j}]')
                if audio:
                    volume = _num(cfg.get('original_audio_volume', 0.18), 'Original audio volume', 0, 1)
                    lines.append(
                        f'[0:a:0]atrim=duration={total_duration:.6f},'
                        f'asetpts=PTS-STARTPTS,volume={volume:.4f}[bed]'
                    )
                else:
                    lines.append(f'anullsrc=r=48000:cl=stereo,atrim=duration={total_duration:.6f}[bed]')
                mixed = '[bed]' + ''.join(f'[c{j}]' for j in range(1, len(clip_voice_items)+1))
                lines.append(f'{mixed}amix=inputs={len(clip_voice_items)+1}:duration=first:'
                             f'dropout_transition=0,atrim=duration={total_duration:.6f}[mixed]')
                merged = Path(tmp) / 'remix_clip_voice.mp4'
                mix_cmd = ['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-y',
                           '-i',str(output),*audio_inputs,'-filter_complex',';'.join(lines),
                           '-map','0:v:0','-map','[mixed]','-c:v','copy','-c:a','aac',
                           '-b:a','192k','-t',f'{total_duration:.6f}',
                           '-movflags','+faststart',str(merged)]
                subprocess.run(mix_cmd, check=True, timeout=1200, capture_output=True)
                if not merged.is_file() or merged.stat().st_size <= 0:
                    raise RuntimeError('FFmpeg could not merge per-clip voice-overs')
                merged.replace(output)
            elif voice_groups:
                if len(voice_groups) != len(manifest['groups']):
                    raise ValueError('Some groups have no voice-over; refusing incomplete render')
                allowed_folder = (run_media_dir(workdir) / 'audio' / 'voiceovers').resolve()
                audio_inputs = []
                lines = []
                for j, group in enumerate(voice_groups, 1):
                    candidate = Path(group['voiceover']['path']).resolve()
                    if candidate.parent != allowed_folder or candidate.suffix.lower() != '.mp3' or not candidate.is_file():
                        raise ValueError('Voice-over must be a generated MP3 within this run')
                    duration = sum(_clip_seconds(c) for c in group['clips'])
                    audio_inputs.extend(['-i', str(candidate)])
                    lines.append(
                        f'[{j}:a:0]aresample=48000,'
                        'aformat=sample_fmts=fltp:channel_layouts=stereo,'
                        f'apad=whole_dur={duration:.6f},'
                        f'atrim=duration={duration:.6f},'
                        f'asetpts=PTS-STARTPTS[g{j}]'
                    )
                joined = ''.join(f'[g{j}]' for j in range(1, len(voice_groups) + 1))
                lines.append(
                    f'{joined}concat=n={len(voice_groups)}:v=0:a=1[voice]'
                )
                if audio:
                    volume = _num(cfg.get('original_audio_volume', 0.18), 'Original audio volume', 0, 1)
                    lines.append(
                        f'[0:a:0]atrim=duration={total_duration:.6f},'
                        'asetpts=PTS-STARTPTS,aresample=48000,'
                        'aformat=sample_fmts=fltp:channel_layouts=stereo,'
                        f'volume={volume:.4f}[bed]'
                    )
                else:
                    lines.append(f'anullsrc=r=48000:cl=stereo,atrim=duration={total_duration:.6f}[bed]')
                lines.append(f'[bed][voice]amix=inputs=2:duration=first:'
                             f'dropout_transition=0,atrim=duration={total_duration:.6f}[mixed]')
                merged = Path(tmp) / 'remix_voice.mp4'
                mix_cmd = ['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-y',
                           '-i',str(output),*audio_inputs,'-filter_complex',';'.join(lines),
                           '-map','0:v:0','-map','[mixed]','-c:v','copy','-c:a','aac',
                           '-b:a','192k','-t',f'{total_duration:.6f}',
                           '-movflags','+faststart',str(merged)]
                subprocess.run(mix_cmd, check=True, timeout=1200, capture_output=True)
                if not merged.is_file() or merged.stat().st_size <= 0:
                    raise RuntimeError('FFmpeg could not merge group voice-overs')
                merged.replace(output)

            if cfg.get('validate_audio_sync', True):
                probe = subprocess.run(
                    ['ffprobe', '-v', 'error', '-show_entries',
                     'stream=codec_type,duration:format=duration',
                     '-of', 'json', str(output)],
                    capture_output=True, text=True, timeout=30, check=True,
                )
                duration_data = json.loads(probe.stdout)
                durations = {
                    str(stream.get('codec_type')): _num(
                        stream.get('duration'),
                        f'Rendered {stream.get("codec_type")} duration',
                        0.001,
                        86400,
                    )
                    for stream in duration_data.get('streams') or []
                    if stream.get('codec_type') in {'video', 'audio'}
                    and stream.get('duration') not in {None, 'N/A'}
                }
                rendered_seconds = durations.get('video')
                if rendered_seconds is None:
                    rendered_seconds = _num(
                        (duration_data.get('format') or {}).get('duration'),
                        'Rendered duration', 0.001, 86400,
                    )
                tolerance = 1.0 / _num(
                    cfg.get('target_fps', 30), 'Target FPS', 1, 240
                )
                # Stream-copy concatenation can end on the next encoded packet.
                # Keep this bounded to 150 ms, while separately verifying that
                # audio and video end together below.
                if abs(rendered_seconds - total_duration) > max(0.15, tolerance + 0.02):
                    raise RuntimeError(
                        'Rendered video duration is outside frame tolerance: '
                        f'expected {total_duration:.4f}s, got {rendered_seconds:.4f}s'
                    )
                audio_seconds = durations.get('audio')
                if (
                    audio_seconds is not None
                    and abs(audio_seconds - rendered_seconds) > max(0.15, tolerance + 0.02)
                ):
                    raise RuntimeError(
                        'Rendered audio/video streams are out of sync: '
                        f'video={rendered_seconds:.4f}s, audio={audio_seconds:.4f}s'
                    )
            output.replace(target)

        return _finish(
            manifest,
            cut_plan=plan,
            render={
                'status': 'completed',
                'filename': 'final.mp4',
                'video_path': str(target),
                'mime_type': 'video/mp4',
                'duration': round(sum(c['duration'] for c in plan), 3),
                'audio_included': bool(
                    audio
                    or any(g.get('voiceover') for g in manifest['groups'])
                    or any(isinstance(c.get('voiceover'), dict) for g in manifest['groups'] for c in g['clips'])
                ),
                'voiceover_groups': sum(bool(g.get('voiceover')) for g in manifest['groups']),
                'voiceover_clips': sum(
                    isinstance(clip.get('voiceover'), dict)
                    for group in manifest['groups'] for clip in group['clips']
                ),
            },
        )

# CLIPTORA - Continuous Group Narration Preview
# Append after the VideoRemixNode class.

_original_remix_preview_timeline = _preview_timeline


def _preview_timeline(
    manifest: dict,
    workdir: Path,
    cfg: dict,
) -> dict[str, Any]:
    """
    Continuous audio for a whole remix group.

    Example:
        Group A = A1, A2, A3, A1, A5, A4

    The group has one MP3, while the video clips
    are split, duplicated and shuffled.
    """

    has_group_voice = any(
        isinstance(group.get("voiceover"), dict)
        for group in manifest["groups"]
    )

    if not has_group_voice:
        return _original_remix_preview_timeline(
            manifest, workdir, cfg
        )

    workspace = Path(workdir).resolve()

    folder = (
        run_media_dir(workspace)
        / "audio"
        / "voiceovers"
    ).resolve()

    project_id = workspace.parent.parent.name
    run_id = workspace.name

    if (
        not project_id.isdecimal()
        or not run_id.isdecimal()
    ):
        raise ValueError(
            "Invalid workflow workspace for audio preview"
        )

    items = []
    missing = []
    invalid = []
    issues = []

    position = 0.0
    voiced = 0
    silent = 0
    group_voices = 0

    for group in manifest["groups"]:
        group_start = position
        group_id = str(group.get("group_id") or "")
        clips = group["clips"]

        group_seconds = sum(
            _clip_seconds(clip)
            for clip in clips
        )

        source_voice = group.get("voiceover")
        playable = None
        problem = None

        if isinstance(source_voice, dict):
            group_voices += 1

            try:
                value = str(
                    source_voice.get("path") or ""
                )
                candidate = Path(value)

                if (
                    not value
                    or candidate.is_symlink()
                    or candidate.suffix.lower() != ".mp3"
                ):
                    raise ValueError(
                        "Group voiceover is not an MP3 file"
                    )

                resolved = candidate.resolve()

                if (
                    resolved.parent != folder
                    or not resolved.is_file()
                ):
                    raise ValueError(
                        "Group voiceover is missing "
                        "or outside this run"
                    )

                duration = _inspect_preview_audio(
                    resolved
                )

                expected = _num(
                    source_voice.get("duration"),
                    "Group voiceover duration",
                    0.001,
                    86400,
                )

                if abs(duration - expected) > 0.15:
                    raise ValueError(
                        "Group voiceover duration "
                        "metadata mismatch"
                    )

                if duration > group_seconds + 0.12:
                    raise ValueError(
                        "Group voiceover is longer "
                        "than its montage clips"
                    )

                audio_id = hashlib.sha256(
                    str(resolved).encode("utf8")
                ).hexdigest()[:24]

                playable = {
                    "url": (
                        f"/api/v1/workflows/{project_id}"
                        f"/runs/{run_id}/audios/{audio_id}"
                    ),
                    "duration": round(duration, 5),
                    "filename": resolved.name,
                    "mime_type": "audio/mpeg",
                    "playback_mode": "group",
                    "group_id": group_id,
                    "timeline_start": round(
                        group_start, 6
                    ),
                }

            except (
                ValueError, OSError, TypeError
            ) as exc:
                problem = str(exc)[:250]

        for clip in clips:
            identity = str(clip["instance_id"])

            seconds = _clip_seconds(clip)

            script = str(
                clip.get("selected_text") or ""
            ).strip()

            event = {
                "instance_id": identity,
                "group_id": group_id,
                "label": str(
                    clip.get("label") or identity
                )[:120],
                "timeline_start": round(
                    position, 6
                ),
                "timeline_end": round(
                    position + seconds, 6
                ),
                "duration": round(seconds, 6),
                "source_start": round(
                    float(clip["source_start"]), 6
                ),
                "source_end": round(
                    float(clip["source_end"]), 6
                ),
                "selected_text": script,
                "transforms": copy.deepcopy(
                    clip.get("transforms") or {}
                ),
                "voiceover": None,
                "voiceover_status": (
                    "missing" if script else "silent"
                ),
            }

            position += seconds

            clip_voice = clip.get("voiceover")

            if isinstance(clip_voice, dict):
                invalid.append({
                    "instance_id": identity,
                    "reason": (
                        "Do not mix group "
                        "and clip narration"
                    ),
                })
                event["voiceover_status"] = "invalid"

            elif source_voice is not None:
                if playable is None:
                    invalid.append({
                        "instance_id": identity,
                        "reason": (
                            problem
                            or "Invalid group voiceover"
                        ),
                    })
                    event["voiceover_status"] = "invalid"

                else:
                    event["voiceover"] = dict(playable)
                    event["voiceover_status"] = "ready"
                    voiced += 1

            elif script:
                missing.append(identity)

            else:
                silent += 1

            items.append(event)

    if missing:
        issues.append(
            f"{len(missing)} narrated clips have no audio"
        )

    if invalid:
        issues.append(
            f"{len(invalid)} clips have invalid narration"
        )

    return {
        "mode": "browser",
        "requires_ffmpeg": False,
        "duration": round(position, 6),
        "clips": len(items),
        "voiced_clips": voiced,
        "silent_clips": silent,
        "group_voiceovers": group_voices,
        "missing_voiceovers": missing,
        "invalid_voiceovers": invalid,
        "issues": issues,
        "ready": not issues,
        "include_original_audio": _include_original_audio(
            manifest, cfg
        ),
        "original_audio_volume": _num(
            cfg.get("original_audio_volume", 0.18),
            "Original audio volume",
            0,
            1,
        ),
        "timeline": items,
    }
