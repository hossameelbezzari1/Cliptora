"""CLIPTORA native Edge TTS workflow node.

One-file drop-in for backend/app/workflows/nodes/EdgeTTS.py.
Node registration, parameters, media output, and the existing run audio preview
all use CLIPTORA's current contracts. No new routes, services or UI files needed.

edge-tts connects to Microsoft's unofficial online Edge speech service. Network
access is needed; free/public endpoint availability is not guaranteed.
"""
from __future__ import annotations

import asyncio
import os
import uuid
import hashlib
import json
import math
import re
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable

from app.workflows.engine.Node import Node
from app.workflows.storage.MediaStorage import run_media_dir
from app.workflows.engine.InputResolver import resolve_input_path
from app.workflows.engine.ItemExecution import LiveItemTracker
from app.workflows.nodes.video.VideoRemix import _manifest as _validated_clip_manifest
from app.workflows.utils.AudioTiming import audio_duration
from app.workflows.utils.WordProsody import emphasis_keys, word_delivery, word_filter
from app.helpers import Media as media

DEFAULT_VOICE = "ar-BH-AliNeural"
MAX_MANAGED_CHARACTERS = 200_000
MAX_PARTS = 240
MAX_BATCH_ITEMS = 20
TICKS_PER_SECOND = 10_000_000

# This is a curated UI list, not the entire service catalog. With voice_mode
# 'auto', edge_tts.list_voices() discovers available voices at EXECUTION time.
VOICE_CHOICES = [
    ("ar-BH-AliNeural", "Arabic / Bahrain - Ali (Male)"),
    ("ar-MA-JamalNeural", "Arabic / Morocco - Jamal (Male)"),
    ("ar-MA-MounaNeural", "Arabic / Morocco - Mouna (Female)"),
    ("ar-SA-HamedNeural", "Arabic / Saudi Arabia - Hamed (Male)"),
    ("ar-SA-ZariyahNeural", "Arabic / Saudi Arabia - Zariyah (Female)"),
    ("ar-EG-ShakirNeural", "Arabic / Egypt - Shakir (Male)"),
    ("ar-EG-SalmaNeural", "Arabic / Egypt - Salma (Female)"),
    ("ar-DZ-IsmaelNeural", "Arabic / Algeria - Ismael (Male)"),
    ("ar-DZ-AminaNeural", "Arabic / Algeria - Amina (Female)"),
    ("ar-TN-HediNeural", "Arabic / Tunisia - Hedi (Male)"),
    ("ar-TN-ReemNeural", "Arabic / Tunisia - Reem (Female)"),
    ("fr-FR-HenriNeural", "French / France - Henri (Male)"),
    ("fr-FR-DeniseNeural", "French / France - Denise (Female)"),
    ("fr-CA-JeanNeural", "French / Canada - Jean (Male)"),
    ("fr-CA-SylvieNeural", "French / Canada - Sylvie (Female)"),
    ("en-US-GuyNeural", "English / USA - Guy (Male)"),
    ("en-US-AriaNeural", "English / USA - Aria (Female)"),
    ("en-GB-RyanNeural", "English / UK - Ryan (Male)"),
    ("en-GB-SoniaNeural", "English / UK - Sonia (Female)"),
    ("es-ES-AlvaroNeural", "Spanish / Spain - Alvaro (Male)"),
    ("es-ES-ElviraNeural", "Spanish / Spain - Elvira (Female)"),
    ("de-DE-ConradNeural", "German / Germany - Conrad (Male)"),
    ("de-DE-KatjaNeural", "German / Germany - Katja (Female)"),
]

VOICE_PROFILES = {
    "custom": None,
    "natural": (0, 0, 100),
    "slow_narration": (-15, -2, 100),
    "fast_short": (18, 0, 100),
    "deep_narration": (-8, -12, 100),
    "bright_explainer": (8, 6, 100),
}


_CONNECTION_ERROR_NAMES = {
    "ClientConnectorError",
    "ClientConnectorDNSError",
    "ClientOSError",
    "ConnectionError",
    "ConnectionRefusedError",
    "ConnectionResetError",
    "ServerDisconnectedError",
    "ServerTimeoutError",
    "TimeoutError",
    "gaierror",
}

_CONNECTION_ERROR_MARKERS = (
    "cannot connect",
    "connection refused",
    "connection reset",
    "dns failure",
    "getaddrinfo failed",
    "name resolution",
    "network is unreachable",
    "service unavailable",
    "temporary failure",
    "timed out",
    "timeout",
)


def _edge_tts_connection_error(error: BaseException) -> bool:
    current: BaseException | None = error
    seen: set[int] = set()

    while current is not None and id(current) not in seen:
        seen.add(id(current))
        message = str(current).lower()

        if (
            type(current).__name__ in _CONNECTION_ERROR_NAMES
            or (
                ("http" in message or "status" in message)
                and re.search(
                    r"\b(?:408|425|429|500|502|503|504)\b",
                    message,
                )
            )
            or any(
                marker in message
                for marker in _CONNECTION_ERROR_MARKERS
            )
        ):
            return True

        current = current.__cause__ or current.__context__

    return False


def _sleep_interruptibly(
    seconds: float,
    cancelled: Callable[[], bool] | None,
) -> None:
    deadline = time.monotonic() + max(0.0, seconds)

    while True:
        if callable(cancelled) and cancelled():
            raise RuntimeError("Group TTS cancelled")

        remaining = deadline - time.monotonic()

        if remaining <= 0:
            return

        time.sleep(min(0.25, remaining))


def _generate_with_connection_recovery(
    action: Callable[[], Any],
    *,
    retries: int,
    retry_delay: int,
    wait_for_connection: bool,
    cancelled: Callable[[], bool] | None,
    on_connection_wait: (
        Callable[[int, float, BaseException], None] | None
    ) = None,
) -> Any:
    normal_retries = 0
    connection_attempt = 0

    while True:
        if callable(cancelled) and cancelled():
            raise RuntimeError("Group TTS cancelled")

        try:
            return action()
        except Exception as error:
            if (
                wait_for_connection
                and _edge_tts_connection_error(error)
            ):
                connection_attempt += 1
                pause = float(min(
                    30,
                    max(1, retry_delay or 2)
                    * (2 ** min(connection_attempt - 1, 4)),
                ))

                if callable(on_connection_wait):
                    on_connection_wait(
                        connection_attempt,
                        pause,
                        error,
                    )

                _sleep_interruptibly(pause, cancelled)
                continue

            if normal_retries >= retries:
                raise

            normal_retries += 1
            _sleep_interruptibly(
                retry_delay * normal_retries,
                cancelled,
            )


def _integer(value: Any, title: str, low: int, high: int) -> int:
    if isinstance(value, bool) or not re.fullmatch(r"[+-]?\d+", str(value).strip()):
        raise ValueError(f"{title} must be an integer")
    number = int(str(value).strip())
    if not low <= number <= high:
        raise ValueError(f"{title} must be between {low} and {high}")
    return number


def _flag(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.lower() in {"true", "false"}:
        return value.lower() == "true"
    raise ValueError("A boolean parameter must be true or false")


def _choice(cfg: dict[str, Any], key: str, values: set[str], default: str) -> str:
    value = str(cfg.get(key, default) or default).strip()
    if value not in values:
        raise ValueError(f"Invalid {key}: {value}")
    return value


def _safe_name(value: Any, default: str, length: int = 54) -> str:
    return re.sub(r"[^A-Za-z0-9_-]", "_", str(value or default)).strip("_")[:length] or default


def _read_path(value: Any, dotted: str) -> Any:
    if not re.fullmatch(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+){0,15}", dotted):
        raise ValueError("Input Field must be a safe dotted JSON path")
    for part in dotted.split("."):
        if isinstance(value, dict):
            value = value.get(part)
        elif isinstance(value, list) and part.isdigit() and int(part) < len(value):
            value = value[int(part)]
        else:
            return None
    return value


def _upstream_values(outputs: dict[str, Any], field: str, *, want_batch: bool) -> list[str]:
    # 'outputs' contains ONLY nodes connected through depends_on.
    if field != "auto":
        try:
            explicit = resolve_input_path(outputs, field)
        except ValueError:
            explicit = None  # Keep legacy path resolution below for old workflows.
        if isinstance(explicit, str) and explicit.strip():
            return [explicit.strip()]
        if want_batch and isinstance(explicit, list):
            items = [item if isinstance(item, str) else (item.get("text") if isinstance(item, dict) else None)
                     for item in explicit]
            if items and all(isinstance(item, str) for item in items):
                return [item.strip() for item in items if item.strip()]
    for output in reversed(list(outputs.values())):
        if not isinstance(output, dict):
            continue
        found: Any = None
        if field != "auto":
            found = _read_path(output, field)
        elif want_batch:
            for key in ("texts", "scripts", "items", "batch_texts"):
                if isinstance(output.get(key), list):
                    found = output[key]
                    break
        else:
            for key in ("text", "script", "summary", "transcript", "content", "output"):
                candidate = output.get(key)
                if isinstance(candidate, str) and candidate.strip():
                    found = candidate
                    break
                if isinstance(candidate, dict):
                    sub = candidate.get("text") or candidate.get("content")
                    if isinstance(sub, str) and sub.strip():
                        found = sub
                        break
        if isinstance(found, str) and found.strip():
            return [found.strip()]
        if want_batch and isinstance(found, list):
            result = []
            for item in found:
                text = item if isinstance(item, str) else (item.get("text") if isinstance(item, dict) else None)
                if isinstance(text, str) and text.strip():
                    result.append(text.strip())
            if result:
                return result
    return []


def _batch_lines(raw: Any) -> list[str]:
    if isinstance(raw, list):
        if not all(isinstance(item, str) for item in raw):
            raise ValueError("Batch Texts must be a list of strings")
        return [item.strip() for item in raw if item.strip()]
    if not isinstance(raw, str):
        raise ValueError("Batch Texts must be lines of text or JSON array")
    if raw.lstrip().startswith("["):
        try:
            parsed = json.loads(raw)
        except ValueError as exc:
            raise ValueError("Batch Texts JSON is invalid") from exc
        return _batch_lines(parsed)
    return [line.strip() for line in raw.splitlines() if line.strip()]


def _normal_text(value: str, clean: bool) -> str:
    text = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    if clean:
        text = re.sub(r"[ \t\u00a0]+", " ", text)
        text = re.sub(r" *\n *", "\n", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
    return text


def _split_text(text: str, maximum: int, mode: str, enabled: bool) -> list[str]:
    """Prefer paragraph/sentence/word breaks; edge-tts itself is UTF-8 byte-safe."""
    if not enabled or len(text) <= maximum:
        return [text]
    pieces: list[str] = []
    remaining = text
    while remaining:
        if len(remaining) <= maximum:
            pieces.append(remaining.strip())
            break
        prefix = remaining[:maximum]
        cut = maximum
        if mode != "characters":
            candidates = []
            if mode == "paragraph":
                candidates.extend(m.end() for m in re.finditer(r"\n\s*\n", prefix))
            else:
                candidates.extend(m.end() for m in re.finditer(r"[.!?؟。؛]\s+|\n", prefix))
            candidates.extend(m.end() for m in re.finditer(r"\s+", prefix))
            suitable = [position for position in candidates if position >= maximum // 2]
            if suitable:
                cut = max(suitable)
        piece = remaining[:cut].strip()
        if piece:
            pieces.append(piece)
        remaining = remaining[cut:].lstrip()
    if not pieces:
        raise ValueError("No speech segments were produced")
    if len(pieces) > MAX_PARTS:
        raise ValueError(f"Too many segments ({len(pieces)}); maximum is {MAX_PARTS}")
    return pieces


def _duration(path: Path) -> float | None:
    try:
        return round(audio_duration(path), 4)
    except (OSError, RuntimeError, ValueError):
        return None


def _ffmpeg(arguments: list[str], *, timeout: int = 900, cwd: Path | None = None) -> None:
    media.tool(
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
        *arguments, timeout=timeout, cwd=cwd,
    )


def _subtitle_time(seconds: float, *, vtt: bool) -> str:
    value = max(0, round(seconds * 1000))
    hh, value = divmod(value, 3_600_000)
    mm, value = divmod(value, 60_000)
    ss, ms = divmod(value, 1000)
    return f"{hh:02d}:{mm:02d}:{ss:02d}{'.' if vtt else ','}{ms:03d}"


def _captions(timings: list[dict[str, Any]], mode: str) -> list[dict[str, Any]]:
    if mode == "sentence":
        return [{"text": t["text"], "start": t["start"], "end": t["end"]} for t in timings]
    groups: list[dict[str, Any]] = []
    group: list[dict[str, Any]] = []
    def flush() -> None:
        if group:
            groups.append({"text": " ".join(i["text"] for i in group),
                           "start": group[0]["start"], "end": group[-1]["end"]})
            group.clear()
    for item in timings:
        if group and (item["start"] - group[-1]["end"] >= 1.0 or len(group) >= 9):
            flush()
        group.append(item)
        if re.search(r"[.!?؟。؛]$", item["text"]):
            flush()
    flush()
    return groups


def _subtitle_content(items: list[dict[str, Any]], fmt: str) -> str:
    if fmt == "json":
        return json.dumps(items, ensure_ascii=False, indent=2)
    lines = ["WEBVTT", ""] if fmt == "vtt" else []
    for i, item in enumerate(items, start=1):
        if fmt == "srt":
            lines.append(str(i))
        lines.extend([
            f"{_subtitle_time(item['start'], vtt=fmt == 'vtt')} --> "
            f"{_subtitle_time(item['end'], vtt=fmt == 'vtt')}",
            item["text"].replace("-->", "→"), "",
        ])
    return "\n".join(lines)


async def _list_voices() -> list[dict[str, Any]]:
    try:
        import edge_tts
    except ImportError as exc:
        raise RuntimeError("Install edge-tts in the active FastAPI environment") from exc
    return await edge_tts.list_voices()


def _async_run(factory: Callable[[], Any]) -> Any:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(factory())
    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(lambda: asyncio.run(factory())).result()


def _resolve_voice(cfg: dict[str, Any]) -> str:
    mode = _choice(cfg, "voice_mode", {"selected", "auto"}, "selected")
    explicit = str(cfg.get("custom_voice") or cfg.get("voice") or DEFAULT_VOICE).strip()
    if mode == "selected":
        if not re.fullmatch(r"[a-z]{2,3}-[A-Za-z]{2,4}-[A-Za-z0-9]+Neural", explicit):
            raise ValueError("Voice identifier is invalid")
        return explicit
    language = str(cfg.get("language") or "ar").strip().lower()
    country = str(cfg.get("country") or "MA").strip().upper()
    gender = _choice(cfg, "gender", {"all", "Male", "Female"}, "all")
    voices = _async_run(_list_voices)
    candidates = [v for v in voices if str(v.get("Locale", "")).lower().startswith(language + "-")]
    if country != "ANY":
        regional = [v for v in candidates if str(v.get("Locale", "")).upper().endswith("-" + country)]
        if regional:
            candidates = regional
    if gender != "all":
        matching = [v for v in candidates if v.get("Gender") == gender]
        if matching:
            candidates = matching
    names = sorted(str(v.get("ShortName")) for v in candidates if v.get("ShortName"))
    if not names:
        raise ValueError("No Edge TTS voice matches the selected language")
    return names[0]


async def _generate(
    text: str, path: Path, *, voice: str, rate: int, pitch: int, volume: int,
    boundary: str, connect_timeout: int, receive_timeout: int,
) -> list[dict[str, Any]]:
    try:
        import edge_tts
    except ImportError as exc:
        raise RuntimeError(
            "edge-tts is missing from the FastAPI Python environment. "
            "Run: python -m pip install -U edge-tts"
        ) from exc
    client = edge_tts.Communicate(
        text, voice, rate=f"{rate:+d}%", pitch=f"{pitch:+d}Hz",
        volume=f"{volume - 100:+d}%", boundary=boundary,
        connect_timeout=connect_timeout, receive_timeout=receive_timeout,
    )
    timings: list[dict[str, Any]] = []
    with path.open("wb") as dest:
        async for event in client.stream():
            typ = event.get("type")
            if typ == "audio":
                dest.write(event["data"])
            elif typ in {"WordBoundary", "SentenceBoundary"}:
                start = float(event["offset"]) / TICKS_PER_SECOND
                duration = float(event["duration"]) / TICKS_PER_SECOND
                if duration > 0:
                    timings.append({"text": str(event.get("text") or ""),
                                    "start": round(start, 4), "end": round(start + duration, 4)})
    if not path.is_file() or path.stat().st_size == 0:
        raise RuntimeError("Edge TTS returned no audio")
    return timings


# The remix preview and renderer accept MP3 files only from this run's
# audio/voiceovers directory. Do not store per-clip speech under audio/.

def _clip_script(group: dict[str, Any], clip: dict[str, Any]) -> str:
    # An intentionally empty selected_text must remain silent after Split Clips.
    if "selected_text" in clip:
        return str(clip.get("selected_text") or "").strip()
    for field in ("text", "narration"):
        if isinstance(clip.get(field), str) and clip[field].strip():
            return clip[field].strip()
    if len(group.get("clips") or []) == 1:
        return str(group.get("selected_text") or "").strip()
    return ""


def _file_digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def _atomic_json(path: Path, payload: dict[str, Any]) -> None:
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_text(json.dumps(payload, ensure_ascii=False, sort_keys=True), encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _read_voice_cache(
    path: Path, metadata: Path, fingerprint: str, clip_seconds: float
) -> tuple[float, list[dict[str, Any]]] | None:
    try:
        if path.is_symlink() or metadata.is_symlink() or not path.is_file():
            return None
        info = json.loads(metadata.read_text(encoding="utf-8"))
        if info.get("fingerprint") != fingerprint or info.get("bytes") != path.stat().st_size:
            return None
        if info.get("sha256") != _file_digest(path):
            return None
        duration = _duration(path)
        if duration is None or duration > clip_seconds + 0.12:
            return None
        timings = info.get("word_timings")
        if not isinstance(timings, list):
            return None
        return duration, timings
    except (OSError, ValueError, TypeError, KeyError):
        return None


def _atempo_filter(speedup: float) -> str:
    if not 1.0 <= speedup <= 4.0:
        raise ValueError("Narration speedup must be between 1x and 4x")
    remaining = speedup
    filters = []
    while remaining > 2.0:
        filters.append("atempo=2.0")
        remaining /= 2.0
    filters.append(f"atempo={remaining:.8f}")
    return ",".join(filters)


_EDGE_VOICE_PATTERN = re.compile(
    r"[a-z]{2,3}-[A-Za-z]{2,4}-[A-Za-z0-9]+Neural"
)


def _directed_input(outputs: dict[str, Any], input_path: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Resolve Voice Director output without changing narration text."""
    raw: Any = None
    if input_path:
        raw = resolve_input_path(outputs, input_path)
    else:
        for candidate in reversed(list(outputs.values())):
            if isinstance(candidate, dict) and isinstance(candidate.get("directed_narration"), list):
                raw = candidate
                break
            if isinstance(candidate, list):
                raw = candidate
                break
    if raw is None:
        raise ValueError(
            "Dynamic and Hybrid modes require directed narration from AI Voice Director"
        )
    envelope = raw if isinstance(raw, dict) else {}
    rows = raw.get("directed_narration") if isinstance(raw, dict) else raw
    if not isinstance(rows, list) and isinstance(raw, dict):
        for key in ("segments", "items", "data"):
            if isinstance(raw.get(key), list):
                rows = raw[key]
                break
    if not isinstance(rows, list) or not rows:
        raise ValueError("Directed narration must contain a non-empty segment list")
    if len(rows) > MAX_PARTS:
        raise ValueError(f"Directed narration supports at most {MAX_PARTS} segments")

    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"Directed narration segment {index} must be an object")
        identifier = str(row.get("segment_id") or row.get("id") or "").strip()
        if not identifier:
            raise ValueError(f"Directed narration segment {index} has no segment_id")
        if identifier in seen:
            raise ValueError(f"Duplicate directed narration segment_id: {identifier}")
        seen.add(identifier)
        text = row.get("original_text", row.get("text"))
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"Directed narration segment {identifier} has no text")
        # Voice Director promises these are identical. Refuse modified AI text when
        # both fields exist instead of silently synthesizing a rewrite.
        if isinstance(row.get("original_text"), str) and isinstance(row.get("text"), str):
            if row["original_text"] != row["text"]:
                raise ValueError(
                    f"Directed narration segment {identifier} changed the original text"
                )
        result.append(dict(row, segment_id=identifier, text=text, original_text=text))
    return result, envelope


def _directive_number(value: Any, suffix: str) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return number if math.isfinite(number) else None
    match = re.fullmatch(
        rf"\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*{re.escape(suffix)}\s*",
        str(value), re.IGNORECASE,
    )
    if not match:
        return None
    number = float(match.group(1))
    return number if math.isfinite(number) else None


def _finite_optional(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _clamp_int(value: float, low: int, high: int) -> tuple[int, bool]:
    rounded = int(round(value))
    clamped = max(low, min(high, rounded))
    return clamped, clamped != rounded


def _directed_parameters(
    row: dict[str, Any], cfg: dict[str, Any], mode: str,
    base_voice: str, base_rate: int, base_pitch: int, base_volume: int,
) -> dict[str, Any]:
    warnings: list[str] = []
    raw_rate = _directive_number(row.get("rate_percent"), "%")
    if raw_rate is None:
        raw_rate = _directive_number(row.get("rate"), "%")
    if raw_rate is None and (row.get("rate_percent") is not None or row.get("rate") is not None):
        warnings.append("Invalid segment rate; configured rate was used")
    raw_pitch = _directive_number(row.get("pitch_hz"), "Hz")
    if raw_pitch is None:
        raw_pitch = _directive_number(row.get("pitch_directive", row.get("pitch")), "Hz")
    if raw_pitch is None and any(row.get(key) is not None for key in ("pitch_hz", "pitch_directive", "pitch")):
        warnings.append("Invalid segment pitch; configured pitch was used")
    raw_volume = _directive_number(row.get("volume_percent"), "%")
    if raw_volume is None:
        raw_volume = _directive_number(
            row.get("volume_directive", row.get("volume_adjustment", row.get("volume"))), "%"
        )
    if raw_volume is None and any(
        row.get(key) is not None
        for key in ("volume_percent", "volume_directive", "volume_adjustment", "volume")
    ):
        warnings.append("Invalid segment volume; configured volume was used")

    rate_value = base_rate if raw_rate is None else raw_rate + (base_rate if mode == "hybrid" else 0)
    pitch_value = base_pitch if raw_pitch is None else raw_pitch + (base_pitch if mode == "hybrid" else 0)
    volume_value = base_volume if raw_volume is None else raw_volume + (base_volume if mode == "hybrid" else 100)
    rate, rate_clamped = _clamp_int(rate_value, -100, 100)
    pitch, pitch_clamped = _clamp_int(pitch_value, -100, 100)
    volume, volume_clamped = _clamp_int(volume_value, 0, 200)
    if rate_clamped:
        warnings.append("Rate was clamped to Edge-TTS safe limits")
    if pitch_clamped:
        warnings.append("Pitch was clamped to Edge-TTS safe limits")
    if volume_clamped:
        warnings.append("Volume was clamped to Edge-TTS safe limits")

    voice = str(row.get("voice") or base_voice).strip()
    if not _EDGE_VOICE_PATTERN.fullmatch(voice):
        warnings.append("Invalid segment voice; configured voice was used")
        voice = base_voice
    max_pause = _integer(cfg.get("maximum_pause_duration_ms", 5000), "Maximum Pause", 0, 30000)
    before_raw = _finite_optional(row.get("pause_before_ms"))
    after_raw = _finite_optional(row.get("pause_after_ms"))
    pause_before, before_clamped = _clamp_int(before_raw or 0, 0, max_pause)
    pause_after, after_clamped = _clamp_int(after_raw or 0, 0, max_pause)
    if before_clamped or after_clamped:
        warnings.append("Pause duration was clamped to the configured maximum")
    target_duration = _finite_optional(row.get("target_duration"))
    if target_duration is None:
        start, end = _finite_optional(row.get("start")), _finite_optional(row.get("end"))
        if start is not None and end is not None and end > start:
            target_duration = end - start
    if target_duration is not None and target_duration <= 0:
        warnings.append("Invalid target duration was ignored")
        target_duration = None
    return {
        "voice": voice, "rate": rate, "pitch": pitch, "volume": volume,
        "pause_before_ms": pause_before, "pause_after_ms": pause_after,
        "target_duration": round(target_duration, 4) if target_duration is not None else None,
        "validation_warnings": warnings,
    }


def _edge_engine_version() -> str:
    try:
        from importlib.metadata import version
        return version("edge-tts")
    except Exception:
        return "unknown"


def _directed_fingerprint(row: dict[str, Any], params: dict[str, Any], cfg: dict[str, Any]) -> str:
    payload = {
        "version": 2, "engine": "edge-tts", "engine_version": _edge_engine_version(),
        "text": row["text"], "voice": params["voice"], "rate": params["rate"],
        "pitch": params["pitch"], "volume": params["volume"],
        "pause_before_ms": params["pause_before_ms"],
        "pause_after_ms": params["pause_after_ms"],
        "original_requested_pause_before_ms": params.get("original_requested_pause_before_ms"),
        "original_requested_pause_after_ms": params.get("original_requested_pause_after_ms"),
        "target_duration": params["target_duration"],
        "fit_to_target_duration": _flag(cfg.get("fit_to_target_duration"), True),
        "max_target_speedup": float(cfg.get("max_target_speedup", 2.0)),
        "boundary": "WordBoundary",
        "connect_timeout": int(cfg.get("connect_timeout", 10)),
        "receive_timeout": int(cfg.get("receive_timeout", 60)),
        "synchronization_mode": str(cfg.get("synchronization_mode") or "adaptive_fit"),
        "reduce_optional_pauses": _flag(cfg.get("reduce_optional_pauses"), True),
        "allow_rate_regeneration": _flag(cfg.get("allow_rate_regeneration"), True),
        "maximum_rate_adjustment_percent": int(cfg.get("maximum_rate_adjustment_percent", 12)),
        "maximum_tempo_adjustment": float(cfg.get("maximum_tempo_adjustment", 1.15)),
        "click_fade_ms": int(cfg.get("click_fade_ms", 5)),
    }
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _read_directed_cache(path: Path, metadata: Path, fingerprint: str) -> dict[str, Any] | None:
    try:
        if path.is_symlink() or metadata.is_symlink() or not path.is_file() or not metadata.is_file():
            return None
        info = json.loads(metadata.read_text(encoding="utf-8"))
        if info.get("fingerprint") != fingerprint or info.get("bytes") != path.stat().st_size:
            return None
        if info.get("sha256") != _file_digest(path):
            return None
        duration = _duration(path)
        if duration is None:
            return None
        return dict(info, duration=duration)
    except (OSError, ValueError, TypeError):
        return None


def _atomic_copy(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
    try:
        shutil.copyfile(source, temporary)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def _publish_directed_mp3(
    raw: Path, target: Path, *, pause_before_ms: int, pause_after_ms: int,
    target_duration: float | None, fit_to_target: bool, max_speedup: float,
) -> tuple[float, float, float]:
    """Add pauses and optionally fit speech without ever truncating narration."""
    speech_duration = _duration(raw)
    if speech_duration is None:
        raise RuntimeError("Edge TTS produced unreadable segment audio")
    with tempfile.TemporaryDirectory(prefix=".edge_directed_publish_", dir=target.parent) as folder:
        tempdir = Path(folder)
        processed = raw
        speedup = 1.0
        available = None
        if target_duration is not None:
            available = target_duration - (pause_before_ms + pause_after_ms) / 1000
            if fit_to_target and available <= 0:
                raise ValueError(
                    "Segment pauses consume the complete target duration; reduce pauses or extend timing"
                )
        if fit_to_target and available is not None and available > 0 and speech_duration > available + 0.08:
            required = speech_duration / available
            if required > max_speedup + 1e-8:
                raise ValueError(
                    f"Segment needs {required:.2f}x speed to meet target duration; "
                    f"configured maximum is {max_speedup:.2f}x"
                )
            speedup = min(max_speedup, required * 1.01)
            processed = tempdir / "fitted.mp3"
            _ffmpeg(["-i", str(raw), "-vn", "-af", _atempo_filter(speedup),
                     "-codec:a", "libmp3lame", "-b:a", "128k", str(processed)], timeout=120)

        if pause_before_ms or pause_after_ms:
            padded = tempdir / "padded.mp3"
            filters = f"adelay={pause_before_ms}:all=1,apad=pad_dur={pause_after_ms / 1000:.3f}"
            _ffmpeg(["-i", str(processed), "-vn", "-af", filters,
                     "-codec:a", "libmp3lame", "-b:a", "128k", str(padded)], timeout=120)
            processed = padded
        final_duration = _duration(processed)
        if final_duration is None:
            raise RuntimeError("Processed Edge TTS segment is unreadable")
        if fit_to_target and target_duration is not None and final_duration > target_duration + 0.12:
            raise ValueError(
                f"Processed segment is {final_duration:.2f}s but target duration is {target_duration:.2f}s"
            )
        _atomic_copy(processed, target)
    return final_duration, speech_duration, speedup


def _directed_sync_plan(
    *, mode: str, speech_duration: float, target_duration: float | None,
    pause_before_ms: int, pause_after_ms: int, current_rate: int,
    reduce_optional_pauses: bool, allow_rate_regeneration: bool,
    maximum_rate_adjustment: int, maximum_tempo: float,
) -> dict[str, Any]:
    """Plan bounded synchronization without ever truncating speech."""
    if mode not in {"strict_timeline", "adaptive_fit", "natural_narration", "audio_first"}:
        raise ValueError(f"Unsupported synchronization mode: {mode}")
    if not math.isfinite(speech_duration) or speech_duration <= 0:
        raise ValueError("Generated speech duration must be positive")
    before = max(0, int(pause_before_ms))
    after = max(0, int(pause_after_ms))
    requested_before, requested_after = before, after
    fit_timeline = mode in {"strict_timeline", "adaptive_fit"} and target_duration is not None
    tempo = 1.0
    rate_adjustment = 0
    actions: list[str] = []

    if fit_timeline:
        assert target_duration is not None
        if not math.isfinite(target_duration) or target_duration <= 0:
            raise ValueError("Target duration must be positive")
        overflow = speech_duration + (before + after) / 1000 - target_duration
        if overflow > 0 and reduce_optional_pauses:
            removable_ms = min(before + after, int(math.ceil(overflow * 1000)))
            take_after = min(after, removable_ms)
            after -= take_after
            removable_ms -= take_after
            before -= min(before, removable_ms)
            if before != requested_before or after != requested_after:
                actions.append("optional_pauses_reduced")

        speech_space = target_duration - (before + after) / 1000
        required = math.inf if speech_space <= 0 else speech_duration / speech_space
        if required > 1.001 and allow_rate_regeneration and current_rate < 100:
            current_factor = max(0.05, 1 + current_rate / 100)
            desired_rate = int(math.ceil((current_factor * required - 1) * 100))
            rate_adjustment = max(
                0, min(maximum_rate_adjustment, 100 - current_rate, desired_rate - current_rate)
            )
            if rate_adjustment:
                actions.append("edge_rate_regeneration_requested")
        if required > 1.001 and not rate_adjustment:
            tempo = min(required, maximum_tempo)
            if tempo > 1.001:
                actions.append("bounded_ffmpeg_tempo")
    expected = speech_duration / tempo + (before + after) / 1000
    conflict = bool(fit_timeline and target_duration is not None and expected > target_duration + 0.12)
    if conflict:
        actions.append("unresolved_timing_conflict")
    difference = None if target_duration is None else expected - target_duration
    return {
        "mode": mode,
        "requested_pause_before_ms": requested_before,
        "requested_pause_after_ms": requested_after,
        "applied_pause_before_ms": before,
        "applied_pause_after_ms": after,
        "generated_speech_duration": round(speech_duration, 4),
        "target_duration": round(target_duration, 4) if target_duration is not None else None,
        "available_timeline_space": round(target_duration, 4) if target_duration is not None else None,
        "edge_rate_adjustment_percent": rate_adjustment,
        "ffmpeg_tempo": round(tempo, 6),
        "expected_final_duration": round(expected, 4),
        "timing_difference": round(difference, 4) if difference is not None else None,
        "conflict": conflict,
        "actions": actions,
    }


def _process_directed_mp3(
    raw: Path, target: Path, *, plan: dict[str, Any], click_fade_ms: int,
) -> dict[str, Any]:
    """Apply bounded tempo, click prevention and exact requested silence."""
    speech_duration = _duration(raw)
    if speech_duration is None:
        raise RuntimeError("Edge TTS produced unreadable segment audio")
    tempo = float(plan["ffmpeg_tempo"])
    processed_speech = speech_duration / tempo
    fade_seconds = min(max(0, click_fade_ms) / 1000, processed_speech / 4)
    filters: list[str] = []
    if tempo > 1.001:
        filters.append(_atempo_filter(tempo))
    if fade_seconds > 0:
        filters.extend([
            f"afade=t=in:st=0:d={fade_seconds:.6f}",
            f"afade=t=out:st={max(0, processed_speech - fade_seconds):.6f}:d={fade_seconds:.6f}",
        ])
    # A limiter only catches unsafe peaks; it does not flatten emotional dynamics.
    filters.append("alimiter=limit=0.95:level=false")
    before = int(plan["applied_pause_before_ms"])
    after = int(plan["applied_pause_after_ms"])
    if before:
        filters.append(f"adelay={before}:all=1")
    if after:
        filters.append(f"apad=pad_dur={after / 1000:.6f}")
    with tempfile.TemporaryDirectory(prefix=".edge_cinematic_", dir=target.parent) as folder:
        candidate = Path(folder) / "processed.mp3"
        _ffmpeg([
            "-i", str(raw), "-vn", "-af", ",".join(filters),
            "-ar", "24000", "-ac", "1", "-codec:a", "libmp3lame",
            "-b:a", "128k", str(candidate),
        ], timeout=180)
        duration = _duration(candidate)
        if duration is None:
            raise RuntimeError("Processed Edge TTS segment is unreadable")
        _atomic_copy(candidate, target)
    result = dict(plan)
    result.update({
        "generated_speech_duration": round(speech_duration, 4),
        "final_processed_duration": round(duration, 4),
        "timing_difference": (
            round(duration - float(plan["target_duration"]), 4)
            if plan.get("target_duration") is not None else None
        ),
        "click_fade_ms": click_fade_ms,
        "clipping_prevention": "peak_limiter_0.95",
    })
    if plan.get("target_duration") is not None and duration > float(plan["target_duration"]) + 0.12:
        result["conflict"] = True
        if "unresolved_timing_conflict" not in result["actions"]:
            result["actions"].append("unresolved_timing_conflict")
    return result


def _merge_directed_audio(
    segments: list[dict[str, Any]], target: Path, *, normalize: bool,
    target_lufs: float, true_peak_db: float,
) -> float:
    """Mix timeline-positioned segments; gaps decode as real digital silence."""
    if not segments:
        raise ValueError("No directed audio segments to merge")
    arguments: list[str] = []
    filters: list[str] = []
    labels: list[str] = []
    for index, segment in enumerate(segments):
        arguments.extend(["-i", str(segment["path"])])
        delay = max(0, int(round(float(segment["merged_start"]) * 1000)))
        label = f"a{index}"
        filters.append(
            f"[{index}:a]aresample=24000,adelay={delay}:all=1[{label}]"
        )
        labels.append(f"[{label}]")
    chain = (
        "".join(labels)
        + f"amix=inputs={len(labels)}:duration=longest:normalize=0:dropout_transition=0"
    )
    if normalize:
        chain += f",loudnorm=I={target_lufs:.2f}:LRA=11:TP={true_peak_db:.2f}"
    chain += ",alimiter=limit=0.95:level=false[out]"
    filters.append(chain)
    with tempfile.TemporaryDirectory(prefix=".edge_merge_", dir=target.parent) as folder:
        candidate = Path(folder) / "merged.mp3"
        _ffmpeg([
            *arguments, "-filter_complex", ";".join(filters), "-map", "[out]",
            "-ar", "24000", "-ac", "1", "-codec:a", "libmp3lame",
            "-b:a", "160k", str(candidate),
        ], timeout=1800)
        duration = _duration(candidate)
        if duration is None:
            raise RuntimeError("Merged cinematic narration is unreadable")
        _atomic_copy(candidate, target)
    return duration


def _execute_directed_tts(
    node: dict[str, Any], outputs: dict[str, Any], workdir: Path, mode: str,
) -> dict[str, Any]:
    cfg = node.get("settings") or {}
    rows, envelope = _directed_input(outputs, str(cfg.get("directed_input_path") or "").strip())
    provider = re.sub(r"[^a-z0-9]", "", str(envelope.get("target_tts_provider") or "auto").lower())
    if _flag(cfg.get("validate_provider_capabilities"), True) and provider not in {
        "", "auto", "edge", "edgetts", "microsoftedge", "microsoftedgetts",
    }:
        raise ValueError(
            f"Directed narration targets {envelope.get('target_tts_provider')}; select Edge-TTS in AI Voice Director"
        )

    base_voice = _resolve_voice(cfg)
    profile = _choice(cfg, "voice_profile", set(VOICE_PROFILES), "custom")
    if VOICE_PROFILES[profile] is None:
        base_rate = _integer(cfg.get("rate", 0), "Speed", -100, 100)
        base_pitch = _integer(cfg.get("pitch", 0), "Pitch", -100, 100)
        base_volume = _integer(cfg.get("volume", 100), "Volume", 0, 200)
    else:
        base_rate, base_pitch, base_volume = VOICE_PROFILES[profile]
    concurrency = _integer(cfg.get("directed_concurrency", 3), "Directed Concurrency", 1, 8)
    connect_timeout = _integer(cfg.get("connect_timeout", 10), "Connect Timeout", 3, 120)
    receive_timeout = _integer(cfg.get("receive_timeout", 60), "Receive Timeout", 10, 240)
    retry_enabled = _flag(cfg.get("retry_on_fail"), True)
    retries = _integer(cfg.get("retry_limit_tts", 2), "Retries", 0, 5) if retry_enabled else 0
    retry_delay = _integer(cfg.get("retry_delay_seconds", 2), "Retry Delay", 0, 30)
    wait_for_connection = _flag(cfg.get("wait_for_connection"), False)
    use_cache = _flag(cfg.get("cache_generated_audio"), True)
    legacy_sync_default = (
        "adaptive_fit" if _flag(cfg.get("fit_to_target_duration"), True)
        else "natural_narration"
    )
    sync_mode = _choice(
        cfg, "synchronization_mode",
        {"strict_timeline", "adaptive_fit", "natural_narration", "audio_first"},
        legacy_sync_default,
    )
    reduce_pauses = _flag(cfg.get("reduce_optional_pauses"), True)
    allow_rate_regeneration = _flag(cfg.get("allow_rate_regeneration"), True)
    maximum_rate_adjustment = _integer(
        cfg.get("maximum_rate_adjustment_percent", 12), "Maximum Rate Adjustment", 0, 30
    )
    maximum_tempo = float(cfg.get("maximum_tempo_adjustment", 1.15))
    if not math.isfinite(maximum_tempo) or not 1 <= maximum_tempo <= 2:
        raise ValueError("Maximum Tempo Adjustment must be between 1x and 2x")
    click_fade_ms = _integer(cfg.get("click_fade_ms", 5), "Click Fade", 0, 50)
    merge_audio = _flag(cfg.get("merge_directed_audio"), True)
    normalize_merged = _flag(cfg.get("normalize_merged_audio"), True)
    target_lufs = float(cfg.get("target_loudness_lufs", -16.0))
    true_peak_db = float(cfg.get("true_peak_db", -1.5))
    if not math.isfinite(target_lufs) or not -24 <= target_lufs <= -10:
        raise ValueError("Target Loudness must be between -24 and -10 LUFS")
    if not math.isfinite(true_peak_db) or not -3 <= true_peak_db <= -0.1:
        raise ValueError("True Peak must be between -3 and -0.1 dBTP")
    crossfade_enabled = _flag(cfg.get("subtle_crossfades"), False)
    crossfade_ms = _integer(cfg.get("crossfade_duration_ms", 20), "Crossfade", 0, 100)
    fail_on_conflict = _flag(cfg.get("fail_on_timing_conflict"), False)
    if sum(len(row["text"]) for row in rows) > MAX_MANAGED_CHARACTERS:
        raise ValueError("Directed narration exceeds the 200,000-character safety limit")

    callback = node.get("_progress_callback")
    cancelled = node.get("_cancelled_callback")
    node_id = _safe_name(node.get("id"), "edge_tts", 48)
    output_dir = run_media_dir(workdir) / "audio"
    output_dir.mkdir(parents=True, exist_ok=True)
    segment_dir = output_dir / "voiceovers"
    segment_dir.mkdir(parents=True, exist_ok=True)
    workspace = Path(workdir).resolve()
    cache_root = (
        workspace.parent.parent / ".edge_tts_segment_cache"
        if workspace.parent.name.lower() == "runs"
        else workspace.parent / ".edge_tts_segment_cache"
    )
    if use_cache:
        cache_root.mkdir(parents=True, exist_ok=True)
    path_parts = str(workdir).replace("\\", "/")
    match = re.search(r"/([0-9]+)/([0-9]+)/runs/([0-9]+)$", path_parts)
    url_root = (
        f"/api/v1/workflows/{match.group(2)}/runs/{match.group(3)}/audio/{node_id}"
        if match else None
    )
    tracker = LiveItemTracker("edge_tts_directed_segments", [
        {"id": row["segment_id"], "label": f"Segment {index}: {row['segment_id'][:44]}"}
        for index, row in enumerate(rows, 1)
    ])

    def emit(stage: str, message: str, completed: int, *, force: bool = False, **extra: Any) -> None:
        if callable(callback):
            callback({
                "stage": stage, "message": message,
                "progress": round(100 * completed / len(rows), 2),
                "processed": completed, "total": len(rows), "unit": "segments",
                "item_execution_live": tracker.snapshot(), "force": force, **extra,
            })

    prepared: list[dict[str, Any]] = []
    for row in rows:
        params = _directed_parameters(
            row, cfg, mode, base_voice, base_rate, base_pitch, base_volume,
        )
        params["original_requested_pause_before_ms"] = params["pause_before_ms"]
        params["original_requested_pause_after_ms"] = params["pause_after_ms"]
        prepared.append(params)

    # A boundary pause is a single silence event. When adjacent segments ask
    # for both "after" and "before", keep the longer intention once.
    for index in range(1, len(rows)):
        previous_end = _finite_optional(rows[index - 1].get("end"))
        current_start = _finite_optional(rows[index].get("start"))
        adjacent = (
            previous_end is None or current_start is None
            or abs(current_start - previous_end) <= 0.05
        )
        if adjacent and prepared[index - 1]["pause_after_ms"] and prepared[index]["pause_before_ms"]:
            shared = max(
                prepared[index - 1]["pause_after_ms"], prepared[index]["pause_before_ms"]
            )
            prepared[index - 1]["pause_after_ms"] = shared
            prepared[index]["pause_before_ms"] = 0
            prepared[index - 1]["validation_warnings"].append(
                "Adjacent before/after pauses were coalesced into one boundary silence"
            )

    jobs: list[dict[str, Any]] = []
    for index, (row, params) in enumerate(zip(rows, prepared)):
        fingerprint = _directed_fingerprint(row, params, cfg)
        safe_id = _safe_name(row["segment_id"], f"segment_{index + 1}", 64)
        jobs.append({
            "index": index, "row": row, "params": params, "fingerprint": fingerprint,
            "target": segment_dir / f"{node_id}_directed_{index + 1:04d}_{safe_id}.mp3",
            "cache_audio": cache_root / f"{fingerprint}.mp3",
            "cache_meta": cache_root / f"{fingerprint}.json",
        })

    emit("directed_segments_ready", f"{len(rows)} directed speech segments queued", 0, force=True)

    def worker(job: dict[str, Any]) -> dict[str, Any]:
        if callable(cancelled) and cancelled():
            raise RuntimeError("Edge TTS directed synthesis cancelled")
        params = job["params"]
        cached = _read_directed_cache(job["cache_audio"], job["cache_meta"], job["fingerprint"]) if use_cache else None
        if cached is not None:
            _atomic_copy(job["cache_audio"], job["target"])
            return {"status": "reused", "duration": cached["duration"],
                    "speech_duration": cached.get("speech_duration"),
                    "speedup": cached.get("speedup", 1.0),
                    "applied_rate": cached.get("applied_rate", params["rate"]),
                    "timing": cached.get("timing") or {}}
        with tempfile.TemporaryDirectory(prefix=".edge_directed_", dir=segment_dir) as folder:
            raw = Path(folder) / "speech.mp3"
            def synthesize(rate: int, destination: Path) -> None:
                _generate_with_connection_recovery(
                    lambda: _async_run(lambda: _generate(
                    job["row"]["text"], destination, voice=params["voice"],
                    rate=rate, pitch=params["pitch"], volume=params["volume"],
                    boundary="WordBoundary", connect_timeout=connect_timeout,
                    receive_timeout=receive_timeout,
                    )),
                    retries=retries, retry_delay=retry_delay,
                    wait_for_connection=wait_for_connection, cancelled=cancelled,
                )

            applied_rate = params["rate"]
            synthesize(applied_rate, raw)
            speech_duration = _duration(raw)
            if speech_duration is None:
                raise RuntimeError("Edge TTS produced unreadable segment audio")
            plan = _directed_sync_plan(
                mode=sync_mode, speech_duration=speech_duration,
                target_duration=params["target_duration"],
                pause_before_ms=params["pause_before_ms"],
                pause_after_ms=params["pause_after_ms"], current_rate=applied_rate,
                reduce_optional_pauses=reduce_pauses,
                allow_rate_regeneration=allow_rate_regeneration,
                maximum_rate_adjustment=maximum_rate_adjustment,
                maximum_tempo=maximum_tempo,
            )
            if plan["edge_rate_adjustment_percent"]:
                applied_rate += int(plan["edge_rate_adjustment_percent"])
                regenerated = Path(folder) / "speech_regenerated.mp3"
                synthesize(applied_rate, regenerated)
                raw = regenerated
                speech_duration = _duration(raw)
                if speech_duration is None:
                    raise RuntimeError("Regenerated Edge TTS segment is unreadable")
                plan = _directed_sync_plan(
                    mode=sync_mode, speech_duration=speech_duration,
                    target_duration=params["target_duration"],
                    pause_before_ms=params["pause_before_ms"],
                    pause_after_ms=params["pause_after_ms"], current_rate=applied_rate,
                    reduce_optional_pauses=reduce_pauses,
                    allow_rate_regeneration=False,
                    maximum_rate_adjustment=maximum_rate_adjustment,
                    maximum_tempo=maximum_tempo,
                )
                plan["actions"].insert(0, "edge_rate_regenerated")
                plan["applied_edge_rate_percent"] = applied_rate
            timing = _process_directed_mp3(
                raw, job["target"], plan=plan, click_fade_ms=click_fade_ms,
            )
            duration = float(timing["final_processed_duration"])
            speedup = float(timing["ffmpeg_tempo"])
            if timing.get("conflict") and fail_on_conflict:
                raise ValueError(
                    f"Unresolved timing conflict for segment {job['row']['segment_id']}"
                )
        if use_cache:
            _atomic_copy(job["target"], job["cache_audio"])
            _atomic_json(job["cache_meta"], {
                "fingerprint": job["fingerprint"], "bytes": job["cache_audio"].stat().st_size,
                "sha256": _file_digest(job["cache_audio"]), "duration": duration,
                "speech_duration": speech_duration, "speedup": speedup,
                "applied_rate": applied_rate, "timing": timing,
            })
        return {"status": "generated", "duration": duration,
                "speech_duration": speech_duration, "speedup": speedup,
                "applied_rate": applied_rate, "timing": timing}

    results: list[dict[str, Any] | None] = [None] * len(jobs)
    completed = 0
    with ThreadPoolExecutor(max_workers=min(concurrency, len(jobs))) as executor:
        futures = {}
        for job in jobs:
            tracker.set(job["index"], "running")
            futures[executor.submit(worker, job)] = job
        for future in as_completed(futures):
            job = futures[future]
            try:
                results[job["index"]] = future.result()
                tracker.set(job["index"], "completed")
            except Exception as exc:
                tracker.set(job["index"], "failed", str(exc))
                emit("directed_segment_failed", f"Segment {job['row']['segment_id']} failed", completed, force=True)
                for pending in futures:
                    pending.cancel()
                raise
            completed += 1
            emit("directed_segment_completed", f"Segment {completed}/{len(jobs)} ready", completed,
                 force=completed == len(jobs), segment_id=job["row"]["segment_id"])

    directed: list[dict[str, Any]] = []
    audio_files: list[dict[str, Any]] = []
    for track, (job, worker_result) in enumerate(zip(jobs, results)):
        assert worker_result is not None
        row, params, target = job["row"], job["params"], job["target"]
        url = f"{url_root}/{track}" if url_root else None
        item = {
            **row,
            "voice": params["voice"], "rate": f"{int(worker_result['applied_rate']):+d}%",
            "pitch": f"{params['pitch']:+d}Hz", "volume": f"{params['volume'] - 100:+d}%",
            "rate_percent": int(worker_result["applied_rate"]), "pitch_hz": params["pitch"],
            "volume_percent": params["volume"] - 100,
            "pause_before_ms": worker_result["timing"].get(
                "applied_pause_before_ms", params["pause_before_ms"]
            ),
            "pause_after_ms": worker_result["timing"].get(
                "applied_pause_after_ms", params["pause_after_ms"]
            ),
            "target_duration": params["target_duration"],
            "validation_status": "adjusted" if params["validation_warnings"] else "valid",
            "validation_warnings": params["validation_warnings"],
            "audio_path": str(target.resolve()), "audio_url": url,
            "duration": worker_result["duration"],
            "speech_duration": worker_result["speech_duration"],
            "applied_speedup": worker_result["speedup"],
            "synthesis_status": worker_result["status"],
            "timing": worker_result["timing"],
        }
        directed.append(item)
        audio = {
            "path": str(target.resolve()), "filename": target.name, "url": url,
            "duration": worker_result["duration"], "format": "mp3",
            "mime_type": "audio/mpeg", "track": track,
            "segment_id": row["segment_id"], "voice": params["voice"],
            "emotion": row.get("emotion"), "synthesis_status": worker_result["status"],
        }
        audio_files.append(audio)

    numeric_starts = [
        value for value in (_finite_optional(item.get("start")) for item in directed)
        if value is not None
    ]
    timeline_origin = numeric_starts[0] if numeric_starts else 0.0
    previous_end = 0.0
    timeline_items: list[dict[str, Any]] = []
    timeline_conflicts: list[dict[str, Any]] = []
    for index, (item, audio) in enumerate(zip(directed, audio_files)):
        original_start = _finite_optional(item.get("start"))
        original_end = _finite_optional(item.get("end"))
        desired_start = (
            max(0.0, original_start - timeline_origin)
            if original_start is not None else previous_end
        )
        applied_crossfade = 0.0
        if sync_mode in {"strict_timeline", "adaptive_fit"}:
            merged_start = desired_start
        else:
            merged_start = max(desired_start, previous_end)
            if (
                index > 0 and crossfade_enabled and crossfade_ms
                and desired_start <= previous_end + 0.01
            ):
                applied_crossfade = min(
                    crossfade_ms / 1000,
                    float(item["duration"]) / 4,
                    float(directed[index - 1]["duration"]) / 4,
                )
                merged_start = max(0.0, previous_end - applied_crossfade)
        merged_end = merged_start + float(item["duration"])
        unauthorized_overlap = (
            sync_mode in {"strict_timeline", "adaptive_fit"}
            and index > 0 and merged_start < previous_end - 0.01
        )
        timing = dict(item.get("timing") or {})
        timing.update({
            "segment_id": item["segment_id"],
            "original_start": original_start,
            "original_end": original_end,
            "original_target_duration": item.get("target_duration"),
            "requested_pause_before_ms": jobs[index]["params"]["original_requested_pause_before_ms"],
            "requested_pause_after_ms": jobs[index]["params"]["original_requested_pause_after_ms"],
            "merged_start": round(merged_start, 4),
            "merged_end": round(merged_end, 4),
            "timeline_drift": round(merged_start - desired_start, 4),
            "crossfade_ms": round(applied_crossfade * 1000, 3),
            "unauthorized_overlap": unauthorized_overlap,
        })
        if unauthorized_overlap:
            timing["conflict"] = True
            timing.setdefault("actions", []).append("unauthorized_timeline_overlap")
        if timing.get("conflict"):
            timeline_conflicts.append({
                "segment_id": item["segment_id"],
                "reason": timing.get("actions") or ["unresolved_timing_conflict"],
            })
        item["timing"] = timing
        item["timeline_duration"] = float(item["duration"])
        audio["timeline_start"] = round(merged_start, 4)
        audio["timeline_end"] = round(merged_end, 4)
        timeline_items.append({
            "path": Path(audio["path"]), "merged_start": merged_start,
            "merged_end": merged_end, "segment_id": item["segment_id"],
        })
        previous_end = max(previous_end, merged_end)

    merged_audio: dict[str, Any] | None = None
    if merge_audio and not timeline_conflicts:
        emit("merging", "Merging cinematic narration timeline", len(rows), force=True)
        merged_path = output_dir / f"{node_id}_cinematic_narration.mp3"
        merged_duration = _merge_directed_audio(
            timeline_items, merged_path, normalize=normalize_merged,
            target_lufs=target_lufs, true_peak_db=true_peak_db,
        )
        merged_track = len(audio_files)
        merged_url = f"{url_root}/{merged_track}" if url_root else None
        merged_audio = {
            "path": str(merged_path.resolve()), "filename": merged_path.name,
            "url": merged_url, "duration": round(merged_duration, 4),
            "format": "mp3", "mime_type": "audio/mpeg", "track": merged_track,
            "kind": "merged_cinematic_narration", "normalized": normalize_merged,
            "target_loudness_lufs": target_lufs if normalize_merged else None,
            "true_peak_db": true_peak_db,
        }
        audio_files.append(merged_audio)

    emit("completed", "Directed Edge TTS audio is ready", len(rows), force=True)
    generated = sum(item["synthesis_status"] == "generated" for item in directed)
    timing_report = {
        "mode": sync_mode,
        "status": "conflicts" if timeline_conflicts else "synchronized",
        "timeline_origin": round(timeline_origin, 4),
        "segment_count": len(directed),
        "conflict_count": len(timeline_conflicts),
        "conflicts": timeline_conflicts,
        "requested_pause_ms": sum(
            item["timing"]["requested_pause_before_ms"]
            + item["timing"]["requested_pause_after_ms"] for item in directed
        ),
        "applied_pause_ms": sum(
            item["timing"].get("applied_pause_before_ms", 0)
            + item["timing"].get("applied_pause_after_ms", 0) for item in directed
        ),
        "merged_duration": merged_audio["duration"] if merged_audio else None,
        "normalization": {
            "scope": "merged_track" if normalize_merged else "disabled",
            "target_lufs": target_lufs if normalize_merged else None,
            "true_peak_db": true_peak_db,
            "preserves_relative_segment_dynamics": True,
        },
        "segments": [item["timing"] for item in directed],
    }
    clip_manifest: dict[str, Any] | None = None
    audio_first_compatible = False
    audio_first_note = "Audio First was not selected"
    if sync_mode == "audio_first":
        audio_first_note = (
            "Connect one clip manifest with matching group_id values to adapt video timing"
        )
        manifest_candidates = [
            value for value in outputs.values()
            if isinstance(value, dict) and isinstance(value.get("clip_manifest"), dict)
        ]
        if manifest_candidates:
            candidate = _validated_clip_manifest(outputs, "")
            by_group: dict[str, dict[str, Any]] = {}
            for item in directed:
                group_id = str(item.get("group_id") or item.get("segment_id") or "")
                if group_id in by_group:
                    by_group = {}
                    break
                by_group[group_id] = item
            expected = {str(group.get("group_id") or "") for group in candidate["groups"]}
            # Timed narration produced by for-each AI nodes may retain source
            # segment identifiers rather than remix group identifiers.  When
            # both ordered collections have the same cardinality, chronology
            # is an unambiguous and backwards-compatible mapping.
            if set(by_group) != expected and len(directed) == len(candidate["groups"]):
                by_group = {
                    str(group.get("group_id") or ""): item
                    for group, item in zip(candidate["groups"], directed)
                }
            if by_group and set(by_group) == expected:
                for group in candidate["groups"]:
                    group_id = str(group.get("group_id") or "")
                    item = by_group[group_id]
                    group["narration_text"] = item["text"]
                    group["voiceover"] = {
                        "group_id": group_id,
                        "path": item["audio_path"],
                        "filename": Path(item["audio_path"]).name,
                        "url": item.get("audio_url"),
                        "duration": item["duration"],
                        "measured_duration": item["duration"],
                        "timeline_duration": item["duration"],
                        "mime_type": "audio/mpeg",
                        "text": item["text"],
                    }
                clip_manifest = candidate
                audio_first_compatible = True
                audio_first_note = (
                    "Group voiceovers attached; Video Remix can adapt visual timing explicitly"
                )
            else:
                audio_first_note = (
                    "Connected manifest group IDs do not match directed narration segment/group IDs"
                )

    result = {
        "status": "completed_with_timing_conflicts" if timeline_conflicts else "completed",
        "provider": "edge-tts", "voice_control_mode": mode,
        "voice": base_voice, "text_preserved": True, "generates_audio": True,
        "directed_narration": directed, "voiceovers": directed,
        "audio_file": merged_audio or audio_files[0], "audio_files": audio_files,
        "merged_audio": merged_audio, "timing_report": timing_report,
        "segment_count": len(directed),
        "duration": merged_audio["duration"] if merged_audio else sum(item["duration"] for item in directed),
        "cache_stats": {"generated": generated, "reused": len(directed) - generated},
        "audio_first_sync": {
            "enabled": sync_mode == "audio_first",
            "explicit": sync_mode == "audio_first",
            "requires_video_timing_adaptation": sync_mode == "audio_first",
            "compatible_downstream": audio_first_compatible,
            "downstream": "video.remix audio_first" if audio_first_compatible else None,
            "note": audio_first_note,
            "segments": [
                {
                    "segment_id": item["segment_id"],
                    "original_target_duration": item.get("target_duration"),
                    "narration_duration": item["duration"],
                }
                for item in directed
            ] if sync_mode == "audio_first" else [],
        },
        "provider_capabilities": {
            "rate": True, "pitch": True, "volume": True, "pauses": "post_processed",
            "emotion_native": False, "custom_ssml": False,
        },
    }
    if clip_manifest is not None:
        result["clip_manifest"] = clip_manifest
    return result


def _publish_clip_mp3(raw: Path, target: Path, clip_seconds: float,
                      fit: bool, max_speedup: float) -> tuple[float, float]:
    """Publish a verified MP3 atomically; never truncate spoken content."""
    original_duration = _duration(raw)
    if original_duration is None:
        raise ValueError("Edge TTS produced an unreadable MP3")
    if original_duration > clip_seconds + 0.12 and not fit:
        raise ValueError(
            f"Speech {original_duration:.2f}s exceeds clip {clip_seconds:.2f}s; "
            "enable Fit Speech to Clip or shorten the narration"
        )
    speedup = 1.0
    with tempfile.TemporaryDirectory(prefix=".edge_voice_", dir=target.parent) as folder:
        candidate = raw
        if original_duration > clip_seconds + 0.12:
            speedup = original_duration / clip_seconds
            if speedup > max_speedup + 1e-8:
                raise ValueError(
                    f"Speech {original_duration:.2f}s exceeds clip {clip_seconds:.2f}s; "
                    f"requires {speedup:.2f}x, maximum {max_speedup:.2f}x. "
                    "Increase clip duration or shorten the narration"
                )
            # Allow a little room for MP3 encoder delay; do not exceed user cap.
            speedup = min(max_speedup, speedup * 1.015)
            candidate = Path(folder) / "adjusted.mp3"
            _ffmpeg(["-i", str(raw), "-vn", "-af", _atempo_filter(speedup),
                     "-codec:a", "libmp3lame", "-b:a", "192k", str(candidate)], timeout=120)
        verified_duration = _duration(candidate)
        if verified_duration is None or verified_duration > clip_seconds + 0.12:
            raise ValueError(
                f"Speech still exceeds the {clip_seconds:.2f}s clip after processing; "
                "shorten text or extend clip duration"
            )
        temporary = Path(folder) / "published.mp3"
        shutil.copyfile(candidate, temporary)
        os.replace(temporary, target)
    return verified_duration, original_duration


def _clip_voiceovers(node: dict[str, Any], outputs: dict[str, Any], workdir: Path) -> dict[str, Any]:
    cfg = node.get("settings") or {}
    chosen_path = str(cfg.get("input_path") or "").strip()
    # Reuse the existing remix validation (unique instance_id, clip ranges,
    # manifest version) and the native upstream-input path semantics.
    manifest = _validated_clip_manifest(outputs, chosen_path)
    indexed = [
        (group, clip)
        for group in manifest["groups"]
        for clip in group["clips"]
    ]
    if sum(len(str(_clip_script(group, clip))) for group, clip in indexed) > MAX_MANAGED_CHARACTERS:
        raise ValueError("Total clip narration exceeds the 200,000-character safety limit")
    limit = _integer(cfg.get("clip_limit", 200), "Clip Limit", 1, 200)
    if not 1 <= len(indexed) <= limit:
        raise ValueError(f"Per-clip synthesis requires 1 to {limit} clips")

    voice = _resolve_voice(cfg)
    profile = _choice(cfg, "voice_profile", set(VOICE_PROFILES), "custom")
    if VOICE_PROFILES[profile] is None:
        rate = _integer(cfg.get("rate", 0), "Speed", -100, 100)
        pitch = _integer(cfg.get("pitch", 0), "Pitch", -100, 100)
        volume = _integer(cfg.get("volume", 100), "Volume", 0, 200)
    else:
        rate, pitch, volume = VOICE_PROFILES[profile]

    fit = _flag(cfg.get("fit_to_clip"), True)
    max_speedup = float(cfg.get("max_speedup", 2.0))
    if not math.isfinite(max_speedup) or not 1 <= max_speedup <= 4:
        raise ValueError("Maximum Speedup must be between 1x and 4x")
    include_timings = _flag(cfg.get("include_timestamps"), True)
    boundary_mode = _choice(cfg, "boundary_mode", {"word", "sentence"}, "word")
    clean = _flag(cfg.get("normalize_text"), True)
    allow_partial = _flag(cfg.get("allow_partial"), False)
    use_cache = _flag(cfg.get("cache_generated_audio"), True)
    retry = _flag(cfg.get("retry_on_fail"), True)
    retries = _integer(cfg.get("retry_limit_tts", 2), "Retries", 0, 5) if retry else 0
    retry_delay = _integer(cfg.get("retry_delay_seconds", 2), "Retry Delay", 0, 30)
    connect_timeout = _integer(cfg.get("connect_timeout", 10), "Connect Timeout", 3, 120)
    receive_timeout = _integer(cfg.get("receive_timeout", 60), "Receive Timeout", 10, 240)
    maximum = _integer(cfg.get("max_chars_per_clip", 5000), "Max Characters per Clip", 1, 5000)
    folder = (run_media_dir(workdir) / "audio" / "voiceovers").resolve()
    folder.mkdir(parents=True, exist_ok=True)
    workspace = Path(workdir).resolve()
    project_id, run_id = workspace.parent.parent.name, workspace.name
    if not project_id.isdecimal() or not run_id.isdecimal():
        raise ValueError("Per-clip voiceovers require a standard workflow run workspace")

    callback = node.get("_progress_callback")
    cancelled = node.get("_cancelled_callback")
    tracker = LiveItemTracker("edge_tts_clips", [
        {"id": str(clip.get("instance_id") or f"clip_{i+1}"),
         "label": f"Clip {i+1}: {str(clip.get('instance_id') or '')[:44]}"}
        for i, (_, clip) in enumerate(indexed)
    ])
    def progress(done: int, stage: str, message: str) -> None:
        if callable(callback):
            callback({"stage": stage, "message": message,
                      "progress": round(100 * done / len(indexed), 2),
                      "processed": done, "total": len(indexed), "unit": "clips",
                      "item_execution_live": tracker.snapshot(),
                      "force": stage in {"ready", "failed", "finished"} or done < 4})
    progress(0, "ready", f"{len(indexed)} clip tasks queued")

    voiceovers: list[dict[str, Any]] = []
    audio_files: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    skipped: list[dict[str, str]] = []
    generated = reused = 0
    seen: set[str] = set()
    for idx, (group, clip) in enumerate(indexed, 1):
        if callable(cancelled) and cancelled():
            raise RuntimeError("Edge TTS per-clip synthesis cancelled")
        ident = str(clip.get("instance_id") or "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,120}", ident) or ident in seen:
            raise ValueError("Clip instance IDs must be unique, nonempty and safe")
        seen.add(ident)
        tracker.set(idx - 1, "running")
        progress(idx - 1, "synthesizing", f"Clip {idx}/{len(indexed)} running")
        clip.pop("voiceover", None)
        clip.pop("voiceover_error", None)
        script = _normal_text(_clip_script(group, clip), clean)
        clip["selected_text"] = script
        if not script:
            clip["voiceover_status"] = "skipped_no_text"
            tracker.set(idx - 1, "skipped")
            skipped.append({"instance_id": ident, "reason": "no_text"})
            progress(idx, "skipping", f"Clip {idx}/{len(indexed)}: no speech text")
            continue
        if len(script) > maximum:
            raise ValueError(f"Clip {ident} has {len(script)} characters (limit {maximum})")
        clip_seconds = float(clip["source_end"]) - float(clip["source_start"])
        if not 0.05 <= clip_seconds <= 86400:
            raise ValueError(f"Invalid duration for clip {ident}")

        target = folder / f"{ident}.mp3"
        metadata = folder / f"{ident}.json"
        fingerprint = hashlib.sha256(json.dumps({
            "version": 1, "instance_id": ident, "text": script,
            "clip_seconds": round(clip_seconds, 6), "voice": voice,
            "rate": rate, "pitch": pitch, "volume": volume,
            "fit": fit, "max_speedup": max_speedup,
            "boundary": boundary_mode, "include_timings": include_timings,
        }, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
        cached = _read_voice_cache(target, metadata, fingerprint, clip_seconds) if use_cache else None
        timings: list[dict[str, Any]] = []
        if cached is not None:
            duration, timings = cached
            reused += 1
            status = "reused"
        else:
            progress(idx - 1, "synthesizing", f"Generating voice for clip {idx}/{len(indexed)}")
            problem: Exception | None = None
            for attempt in range(retries + 1):
                if callable(cancelled) and cancelled():
                    raise RuntimeError("Edge TTS per-clip synthesis cancelled")
                try:
                    with tempfile.TemporaryDirectory(prefix=".edge_request_", dir=folder) as temp:
                        raw = Path(temp) / "speech.mp3"
                        raw_timings = _async_run(lambda: _generate(
                            script, raw, voice=voice, rate=rate, pitch=pitch,
                            volume=volume,
                            boundary="WordBoundary" if boundary_mode == "word" else "SentenceBoundary",
                            connect_timeout=connect_timeout, receive_timeout=receive_timeout,
                        ))
                        duration, original_duration = _publish_clip_mp3(
                            raw, target, clip_seconds, fit, max_speedup,
                        )
                        factor = duration / original_duration
                        if include_timings:
                            timings = [
                                {"text": str(t.get("text") or ""),
                                 "start": round(float(t["start"]) * factor, 4),
                                 "end": round(float(t["end"]) * factor, 4)}
                                for t in raw_timings
                            ]
                    _atomic_json(metadata, {
                        "fingerprint": fingerprint, "sha256": _file_digest(target),
                        "bytes": target.stat().st_size, "duration": duration,
                        "word_timings": timings,
                    })
                    problem = None
                    break
                except (ValueError, RuntimeError) as exc:
                    problem = exc
                    # A wrong format or an impossible speed ratio will not improve on retry.
                    if "requires" in str(exc) or "still exceeds" in str(exc) or "Enable Fit" in str(exc):
                        break
                    if attempt < retries and retry_delay:
                        time.sleep(retry_delay * (attempt + 1))
                except Exception as exc:
                    problem = exc
                    if attempt < retries and retry_delay:
                        time.sleep(retry_delay * (attempt + 1))
            if problem is not None:
                clip["voiceover_status"] = "failed"
                clip["voiceover_error"] = f"{type(problem).__name__}: {problem}"[:320]
                failed.append({"instance_id": ident, "error": clip["voiceover_error"]})
                tracker.set(idx - 1, "failed", clip["voiceover_error"])
                progress(idx, "failed", f"Clip {idx}/{len(indexed)} failed")
                if not allow_partial:
                    raise RuntimeError(
                        f"Failed voiceover for {ident}: {problem}; "
                        "previous completed clip MP3s remain cached for retry"
                    ) from problem
                continue
            generated += 1
            status = "generated"
        absolute = target.resolve()
        file_id = hashlib.sha256(str(absolute).encode("utf-8")).hexdigest()[:24]
        url = f"/api/v1/workflows/{project_id}/runs/{run_id}/audios/{file_id}"
        item = {
            "instance_id": ident, "path": str(absolute), "filename": absolute.name,
            "url": url, "mime_type": "audio/mpeg", "duration": round(duration, 4),
            "timeline_duration": round(clip_seconds, 4), "voice": voice,
            "text": script, "status": status,
        }
        if include_timings:
            item["word_timings" if boundary_mode == "word" else "sentence_timings"] = timings
        clip["voiceover"] = item
        clip["voiceover_status"] = status
        voiceovers.append(item)
        audio_files.append({
            "path": str(absolute), "filename": absolute.name, "url": url,
            "duration": item["duration"], "format": "mp3", "mime_type": "audio/mpeg",
            "instance_id": ident, "track": len(audio_files), "voice": voice,
        })
        tracker.set(idx - 1, "completed")
        progress(idx, "completed", f"Clip {idx}/{len(indexed)} ready")

    progress(len(indexed), "finished", "Clip narration tasks finished")
    if failed and not allow_partial:
        raise RuntimeError(f"{len(failed)} clip voiceovers failed")
    return {
        "status": "partial" if failed else "completed",
        "provider": "edge-tts", "voice": voice,
        "clip_manifest": manifest, "voiceovers": voiceovers,
        "audio_files": audio_files, "audio_file": audio_files[0] if audio_files else None,
        "voiceover_stats": {
            "total_clips": len(indexed), "generated": generated, "reused": reused,
            "skipped_no_text": len(skipped), "failed": len(failed),
        },
        "failed_voiceovers": failed, "skipped_voiceovers": skipped,
    }


class EdgeTTSNode(Node):
    family = "edge_tts"
    group = "Audio"
    icon = "lucide:mic-vocal"

    operations = {
        "audio.edge_tts": {
            "icon": "lucide:mic-vocal",
            "label": "Text to Speech (Edge TTS)",
            "input_types": ["text", "json"],
            "output_types": ["audio", "json", "text"],
            "settings": {
                "voice_control_mode": "manual", "directed_input_path": "",
                "input_mode": "auto", "text": "", "input_field": "auto",
                "batch_mode": False, "batch_texts": "",
                "voice_mode": "selected", "language": "ar", "country": "MA",
                "gender": "all", "voice": DEFAULT_VOICE, "custom_voice": "",
                "voice_profile": "custom", "rate": 0, "pitch": 0, "volume": 100,
                "preview_only": False,
                "preview_text": "مرحباً بكم في كليبتورا، منصة إنشاء الفيديوهات.",
                "max_characters": "40000", "split_long_text": True,
                "split_by": "sentence", "chunk_size": 2000, "normalize_text": True,
                "pause_between_segments_ms": 0, "save_individual_segments": False,
                "generate_subtitles": True, "boundary_mode": "word",
                "subtitle_format": "srt", "include_timestamps": True,
                "output_format": "mp3", "sample_rate": 24000,
                "channels": "mono", "normalize_volume": False,
                "trim_silence": False, "output_filename": "speech",
                "connect_timeout": 10, "receive_timeout": 60,
                "retry_on_fail": True, "retry_limit_tts": 2,
                "retry_delay_seconds": 2, "cache_generated_audio": True,
                "directed_concurrency": 3, "wait_for_connection": False,
                "validate_provider_capabilities": True,
                "fit_to_target_duration": True, "max_target_speedup": 2.0,
                "maximum_pause_duration_ms": 5000,
                "synchronization_mode": "adaptive_fit",
                "reduce_optional_pauses": True,
                "allow_rate_regeneration": True,
                "maximum_rate_adjustment_percent": 12,
                "maximum_tempo_adjustment": 1.15,
                "merge_directed_audio": True,
                "normalize_merged_audio": True,
                "target_loudness_lufs": -16.0,
                "true_peak_db": -1.5,
                "click_fade_ms": 5,
                "subtle_crossfades": False,
                "crossfade_duration_ms": 20,
                "fail_on_timing_conflict": False,
            },
        },
        "audio.edge_tts_clips": {
            "icon": "lucide:audio-lines", "label": "Per-Clip Voice-over (Edge TTS)",
            "input_types": ["json"], "output_types": ["json", "audio"],
            "settings": {
                "input_path": "", "voice_mode": "selected",
                "language": "ar", "country": "MA", "gender": "all",
                "voice": DEFAULT_VOICE, "custom_voice": "", "voice_profile": "custom",
                "rate": 0, "pitch": 0, "volume": 100,
                "normalize_text": True, "max_chars_per_clip": 5000,
                "clip_limit": 200, "fit_to_clip": True, "max_speedup": 2.0,
                "include_timestamps": True, "boundary_mode": "word",
                "allow_partial": False, "cache_generated_audio": True,
                "connect_timeout": 10, "receive_timeout": 60,
                "retry_on_fail": True, "retry_limit_tts": 2,
                "retry_delay_seconds": 2,
            },
        },
    }

    # Declarative contracts. The actual manifest is still verified by VideoRemix.
    operations['audio.edge_tts_clips']['input_contract'] = {
        'type': 'object', 'x-semantic': 'clip_manifest', 'x-contract-version': 1,
        'properties': {
            'version': {'type': 'integer', 'const': 1},
            'groups': {'type': 'array', 'items': {'type': 'object'}},
        }, 'required': ['version', 'groups'],
    }
    operations['audio.edge_tts_clips']['output_contract'] = {
        'type': 'object', 'properties': {
            'clip_manifest': {'type': 'object', 'x-semantic': 'clip_manifest', 'x-contract-version': 1},
            'voiceovers': {'type': 'array', 'items': {'type': 'object'}},
            'audio_files': {'type': 'array', 'items': {'type': 'object'}},
        }, 'required': ['clip_manifest', 'voiceovers', 'audio_files'],
    }

    parameter_fields = {
        "audio.edge_tts": {
            "voice_control_mode": {
                "type": "string", "title": "Voice Control Mode",
                "enum": ["manual", "dynamic", "hybrid"],
                "description": "Manual uses the configured controls. Dynamic applies AI Voice Director controls. Hybrid adds them to the configured base controls.",
            },
            "directed_input_path": {
                "type": "string", "title": "Directed Narration Input", "widget": "upstream",
                "accepts": ["json"], "description": "Optional path to AI Voice Director directed_narration output",
            },
            "input_mode": {"type": "string", "title": "Input Mode", "enum": ["auto", "manual", "upstream"]},
            "text": {"type": "string", "title": "Text to Speak", "widget": "textarea"},
            "input_field": {"type": "string", "title": "Upstream JSON Field", "description": "auto or a dot path like output.text"},
            "batch_mode": {"type": "boolean", "title": "Batch Mode"},
            "batch_texts": {"type": "string", "title": "Batch Texts (line or JSON array)", "widget": "textarea"},
            "voice_mode": {"type": "string", "title": "Voice Selection", "enum": ["selected", "auto"]},
            "language": {"type": "string", "title": "Auto Voice Language", "enum": ["ar", "fr", "en", "es", "de", "pt", "it", "tr", "hi", "ja", "zh"]},
            "country": {"type": "string", "title": "Auto Voice Country", "description": "ISO country code, e.g. MA, FR, US; ANY for all"},
            "gender": {"type": "string", "title": "Auto Voice Gender", "enum": ["all", "Male", "Female"]},
            "voice": {"type": "string", "title": "Voice", "options": [
                {"value": name, "label": label} for name, label in VOICE_CHOICES
            ]},
            "custom_voice": {"type": "string", "title": "Custom Voice ID", "description": "Overrides Voice; useful for any voice not in the curated list"},
            "voice_profile": {"type": "string", "title": "Voice Profile", "enum": list(VOICE_PROFILES)},
            "rate": {"type": "integer", "title": "Speed (%)", "minimum": -100, "maximum": 100},
            "pitch": {"type": "integer", "title": "Pitch (Hz)", "minimum": -100, "maximum": 100},
            "volume": {"type": "integer", "title": "Volume (%)", "minimum": 0, "maximum": 200},
            "preview_only": {"type": "boolean", "title": "Generate Short Preview"},
            "preview_text": {"type": "string", "title": "Preview Phrase", "widget": "textarea"},
            "max_characters": {"type": "string", "title": "Maximum Characters", "options": [
                {"value": "5000", "label": "5,000"},
                {"value": "10000", "label": "10,000"},
                {"value": "40000", "label": "40,000 (Default)"},
                {"value": "100000", "label": "100,000"},
                {"value": "unlimited", "label": "Managed unlimited (cap 200,000)"},
            ]},
            "split_long_text": {"type": "boolean", "title": "Split Long Text Automatically"},
            "split_by": {"type": "string", "title": "Split On", "enum": ["sentence", "paragraph", "characters"]},
            "chunk_size": {"type": "integer", "title": "Characters per Segment", "minimum": 200, "maximum": 3000},
            "normalize_text": {"type": "boolean", "title": "Remove Extra Spaces"},
            "pause_between_segments_ms": {"type": "integer", "title": "Pause Between Segments (ms)", "minimum": 0, "maximum": 3000},
            "save_individual_segments": {"type": "boolean", "title": "Also Save Individual Segments"},
            "generate_subtitles": {"type": "boolean", "title": "Generate Subtitles"},
            "boundary_mode": {"type": "string", "title": "Timestamp Mode", "enum": ["word", "sentence"]},
            "subtitle_format": {"type": "string", "title": "Subtitle Format", "enum": ["srt", "vtt", "json"]},
            "include_timestamps": {"type": "boolean", "title": "Expose Timings to Next Nodes"},
            "output_format": {"type": "string", "title": "Output Format", "enum": ["mp3", "wav", "flac"]},
            "sample_rate": {"type": "integer", "title": "Sample Rate", "enum": [24000, 44100, 48000]},
            "channels": {"type": "string", "title": "Channels", "enum": ["mono", "stereo"]},
            "normalize_volume": {"type": "boolean", "title": "Normalize Volume"},
            "trim_silence": {"type": "boolean", "title": "Trim Silence", "description": "May shift subtitle timings; avoid when frame-accurate alignment is needed"},
            "output_filename": {"type": "string", "title": "Output Filename"},
            "connect_timeout": {"type": "integer", "title": "Connect Timeout (seconds)", "minimum": 3, "maximum": 120, "group": "Advanced"},
            "receive_timeout": {"type": "integer", "title": "Receive Timeout (seconds)", "minimum": 10, "maximum": 240, "group": "Advanced"},
            "retry_on_fail": {"type": "boolean", "title": "Retry Failed Segments", "group": "Advanced"},
            "retry_limit_tts": {"type": "integer", "title": "Retries per Segment", "minimum": 0, "maximum": 5, "group": "Advanced"},
            "retry_delay_seconds": {"type": "integer", "title": "Retry Delay (seconds)", "minimum": 0, "maximum": 30, "group": "Advanced"},
            "cache_generated_audio": {"type": "boolean", "title": "Reuse Generated Audio in This Run", "group": "Advanced"},
            "directed_concurrency": {"type": "integer", "title": "Directed Segment Concurrency", "minimum": 1, "maximum": 8, "group": "Advanced"},
            "wait_for_connection": {"type": "boolean", "title": "Wait for Network Recovery", "group": "Advanced"},
            "validate_provider_capabilities": {"type": "boolean", "title": "Validate Provider Capabilities", "group": "Advanced"},
            "fit_to_target_duration": {"type": "boolean", "title": "Fit Directed Audio to Target Duration", "group": "Advanced"},
            "max_target_speedup": {"type": "number", "title": "Maximum Target Speedup (x)", "minimum": 1, "maximum": 4, "group": "Advanced"},
            "maximum_pause_duration_ms": {"type": "integer", "title": "Maximum Pause Duration (ms)", "minimum": 0, "maximum": 30000, "group": "Advanced"},
            "synchronization_mode": {
                "type": "string", "title": "Synchronization Mode",
                "options": [
                    {"value": "strict_timeline", "label": "Strict Timeline"},
                    {"value": "adaptive_fit", "label": "Adaptive Fit"},
                    {"value": "natural_narration", "label": "Natural Narration"},
                    {"value": "audio_first", "label": "Audio First"},
                ],
                "description": "Strict prevents overlap; Adaptive uses bounded fitting; Natural reports drift; Audio First explicitly delegates duration changes to video timing.",
            },
            "reduce_optional_pauses": {"type": "boolean", "title": "Reduce Optional Pauses Before Tempo Changes", "group": "Synchronization"},
            "allow_rate_regeneration": {"type": "boolean", "title": "Allow One Bounded Rate Regeneration", "group": "Synchronization"},
            "maximum_rate_adjustment_percent": {"type": "integer", "title": "Maximum Regeneration Rate Adjustment (%)", "minimum": 0, "maximum": 30, "group": "Synchronization"},
            "maximum_tempo_adjustment": {"type": "number", "title": "Maximum FFmpeg Tempo Adjustment (x)", "minimum": 1, "maximum": 2, "group": "Synchronization"},
            "merge_directed_audio": {"type": "boolean", "title": "Create Timeline-Aligned Merged Narration", "group": "Audio Processing"},
            "normalize_merged_audio": {"type": "boolean", "title": "Normalize Merged Narration Loudness", "group": "Audio Processing"},
            "target_loudness_lufs": {"type": "number", "title": "Target Loudness (LUFS)", "minimum": -24, "maximum": -10, "group": "Audio Processing"},
            "true_peak_db": {"type": "number", "title": "Maximum True Peak (dBTP)", "minimum": -3, "maximum": -0.1, "group": "Audio Processing"},
            "click_fade_ms": {"type": "integer", "title": "Click Prevention Fade (ms)", "minimum": 0, "maximum": 50, "group": "Audio Processing"},
            "subtle_crossfades": {"type": "boolean", "title": "Subtle Crossfades in Natural Modes", "group": "Audio Processing"},
            "crossfade_duration_ms": {"type": "integer", "title": "Crossfade Duration (ms)", "minimum": 0, "maximum": 100, "group": "Audio Processing"},
            "fail_on_timing_conflict": {"type": "boolean", "title": "Fail on Unresolved Timing Conflict", "group": "Synchronization"},
        },
        "audio.edge_tts_clips": {
            "input_path": {"type": "string", "title": "Input Data", "widget": "upstream", "accepts": ["json"]},
            "voice_mode": {"type": "string", "title": "Voice Selection", "enum": ["selected", "auto"]},
            "language": {"type": "string", "title": "Auto Voice Language", "enum": ["ar", "fr", "en", "es", "de", "pt", "it", "tr", "hi", "ja", "zh"]},
            "country": {"type": "string", "title": "Auto Voice Country", "description": "Country code MA/FR/US or ANY"},
            "gender": {"type": "string", "title": "Auto Voice Gender", "enum": ["all", "Male", "Female"]},
            "voice": {"type": "string", "title": "Voice", "options": [
                {"value": value, "label": label} for value, label in VOICE_CHOICES
            ]},
            "custom_voice": {"type": "string", "title": "Custom Voice ID"},
            "voice_profile": {"type": "string", "title": "Voice Profile", "enum": list(VOICE_PROFILES)},
            "rate": {"type": "integer", "title": "Speed (%)", "minimum": -100, "maximum": 100},
            "pitch": {"type": "integer", "title": "Pitch (Hz)", "minimum": -100, "maximum": 100},
            "volume": {"type": "integer", "title": "Volume (%)", "minimum": 0, "maximum": 200},
            "normalize_text": {"type": "boolean", "title": "Remove Extra Spaces"},
            "max_chars_per_clip": {"type": "integer", "title": "Max Characters per Clip", "minimum": 1, "maximum": 5000},
            "clip_limit": {"type": "integer", "title": "Maximum Clips per Run", "minimum": 1, "maximum": 200},
            "fit_to_clip": {"type": "boolean", "title": "Fit Speech to Clip (no truncation)"},
            "max_speedup": {"type": "number", "title": "Maximum Audio Speedup (x)", "minimum": 1, "maximum": 4},
            "include_timestamps": {"type": "boolean", "title": "Include Speech Timestamps"},
            "boundary_mode": {"type": "string", "title": "Timestamp Mode", "enum": ["word", "sentence"]},
            "allow_partial": {"type": "boolean", "title": "Continue if Some Clips Fail"},
            "cache_generated_audio": {"type": "boolean", "title": "Resume Already Generated Clips"},
            "connect_timeout": {"type": "integer", "title": "Connect Timeout", "minimum": 3, "maximum": 120, "group": "Advanced"},
            "receive_timeout": {"type": "integer", "title": "Receive Timeout", "minimum": 10, "maximum": 240, "group": "Advanced"},
            "retry_on_fail": {"type": "boolean", "title": "Retry Failed Clips", "group": "Advanced"},
            "retry_limit_tts": {"type": "integer", "title": "Retries per Clip", "minimum": 0, "maximum": 5, "group": "Advanced"},
            "retry_delay_seconds": {"type": "integer", "title": "Retry Delay", "minimum": 0, "maximum": 30, "group": "Advanced"},
        },
    }

    def execute_operation(
        self, operation: str, node: dict[str, Any], outputs: dict[str, Any],
        source: Path | None, workdir: Path,
    ) -> dict[str, Any]:
        if operation == "audio.edge_tts_clips":
            return _clip_voiceovers(node, outputs, workdir)
        if operation != "audio.edge_tts":
            raise ValueError(f"Unknown Edge TTS operation: {operation}")
        cfg = node.get("settings") or {}
        voice_control_mode = _choice(
            cfg, "voice_control_mode", {"manual", "dynamic", "hybrid"}, "manual"
        )
        if voice_control_mode != "manual":
            return _execute_directed_tts(node, outputs, workdir, voice_control_mode)
        callback = node.get("_progress_callback")

        def report(stage: str, message: str, progress: float | None = None, **values: Any) -> None:
            if callable(callback):
                payload: dict[str, Any] = {"stage": stage, "message": message, **values}
                if progress is not None:
                    payload["progress"] = max(0, min(100, round(progress, 2)))
                callback(payload)

        preview = _flag(cfg.get("preview_only"), False)
        batch = _flag(cfg.get("batch_mode"), False) and not preview
        input_mode = _choice(cfg, "input_mode", {"auto", "manual", "upstream"}, "auto")
        field = str(cfg.get("input_field") or "auto").strip()
        manual = str(cfg.get("text") or "").strip()
        if preview:
            texts = [str(cfg.get("preview_text") or "").strip() or manual[:250]]
            if not texts[0]:
                raise ValueError("Preview Phrase is empty")
            texts = [texts[0][:250]]
        elif batch:
            texts = _batch_lines(cfg.get("batch_texts") or "")
            if not texts and input_mode != "manual":
                texts = _upstream_values(outputs, field, want_batch=True)
        elif input_mode == "manual":
            texts = [manual] if manual else []
        elif input_mode == "upstream":
            texts = _upstream_values(outputs, field, want_batch=False)
        else:
            texts = [manual] if manual else _upstream_values(outputs, field, want_batch=False)
        texts = [_normal_text(t, _flag(cfg.get("normalize_text"), True)) for t in texts]
        if not texts or any(not t for t in texts):
            raise ValueError("Enter text or connect a previous Node with text output")
        if len(texts) > (MAX_BATCH_ITEMS if batch else 1):
            raise ValueError(f"Batch Mode supports up to {MAX_BATCH_ITEMS} texts")

        maximum_raw = str(cfg.get("max_characters") or "40000").strip()
        if maximum_raw not in {"5000", "10000", "40000", "100000", "unlimited"}:
            raise ValueError("Maximum Characters must be 5k, 10k, 40k, 100k, or unlimited")
        maximum = MAX_MANAGED_CHARACTERS if maximum_raw == "unlimited" else int(maximum_raw)
        if any(len(t) > maximum for t in texts):
            raise ValueError(f"Text exceeds the configured {maximum:,}-character limit")
        if sum(map(len, texts)) > MAX_MANAGED_CHARACTERS:
            raise ValueError("Total Batch Text exceeds the 200,000-character safety limit")
        voice = _resolve_voice(cfg)
        profile = _choice(cfg, "voice_profile", set(VOICE_PROFILES), "custom")
        if VOICE_PROFILES[profile] is None:
            rate = _integer(cfg.get("rate", 0), "Speed", -100, 100)
            pitch = _integer(cfg.get("pitch", 0), "Pitch", -100, 100)
            volume = _integer(cfg.get("volume", 100), "Volume", 0, 200)
        else:
            rate, pitch, volume = VOICE_PROFILES[profile]

        split_enabled = _flag(cfg.get("split_long_text"), True)
        split_by = _choice(cfg, "split_by", {"sentence", "paragraph", "characters"}, "sentence")
        chunk_size = _integer(cfg.get("chunk_size", 2000), "Chunk Size", 200, 3000)
        pause_ms = _integer(cfg.get("pause_between_segments_ms", 0), "Pause", 0, 3000)
        save_parts = _flag(cfg.get("save_individual_segments"), False)
        subtitles = _flag(cfg.get("generate_subtitles"), True)
        timestamps = _flag(cfg.get("include_timestamps"), True)
        boundary = _choice(cfg, "boundary_mode", {"word", "sentence"}, "word")
        sub_format = _choice(cfg, "subtitle_format", {"srt", "vtt", "json"}, "srt")
        fmt = _choice(cfg, "output_format", {"mp3", "wav", "flac"}, "mp3")
        sample_rate = _integer(cfg.get("sample_rate", 24000), "Sample Rate", 8000, 48000)
        if sample_rate not in {24000, 44100, 48000}:
            raise ValueError("Sample Rate must be 24000, 44100 or 48000 Hz")
        channels = _choice(cfg, "channels", {"mono", "stereo"}, "mono")
        normalize = _flag(cfg.get("normalize_volume"), False)
        trim = _flag(cfg.get("trim_silence"), False)
        connect_timeout = _integer(cfg.get("connect_timeout", 10), "Connect Timeout", 3, 120)
        receive_timeout = _integer(cfg.get("receive_timeout", 60), "Receive Timeout", 10, 240)
        retry = _flag(cfg.get("retry_on_fail"), True)
        retries = _integer(cfg.get("retry_limit_tts", 2), "Retries", 0, 5) if retry else 0
        retry_delay = _integer(cfg.get("retry_delay_seconds", 2), "Retry Delay", 0, 30)
        use_cache = _flag(cfg.get("cache_generated_audio"), True)

        directory = run_media_dir(workdir) / "audio"
        directory.mkdir(parents=True, exist_ok=True)
        node_id = _safe_name(node.get("id"), "edge_tts", 48)
        basename = _safe_name(cfg.get("output_filename"), "speech", 52)
        if preview:
            basename += "_preview"
        path_parts = str(workdir).replace("\\", "/")
        match = re.search(r"/([0-9]+)/([0-9]+)/runs/([0-9]+)$", path_parts)
        url_root = (
            f"/api/v1/workflows/{match.group(2)}/runs/{match.group(3)}/audio/{node_id}"
            if match else None
        )

        parts_by_batch = [_split_text(text, chunk_size, split_by, split_enabled) for text in texts]
        tasks = [(batch_i, segment_i)
                 for batch_i, parts in enumerate(parts_by_batch)
                 for segment_i in range(len(parts))]
        tracker = LiveItemTracker("edge_tts_segments", [
            {"id": f"batch_{batch_i+1}_segment_{segment_i+1}",
             "label": f"Text {batch_i+1} · Segment {segment_i+1}"}
            for batch_i, segment_i in tasks
        ])
        tracker.emit(callback, stage="segments_ready", message=f"{len(tasks)} speech segments prepared", force=True)
        segment_offset = 0
        all_audio: list[dict[str, Any]] = []
        jobs: list[dict[str, Any]] = []
        track_index = 0
        for batch_index, text in enumerate(texts):
            parts = parts_by_batch[batch_index]
            if len(parts) > MAX_PARTS:
                raise ValueError("Too many text segments")
            track = track_index
            stem = f"{node_id}_{basename}_b{batch_index:02d}"
            target = directory / f"{stem}.{fmt}"
            captions_path = directory / f"{stem}.{sub_format}" if subtitles else None
            sidecar = directory / f"{stem}.edge-tts.json"
            signature = hashlib.sha256(json.dumps({
                "v": 3, "text": text, "parts": parts, "voice": voice, "rate": rate,
                "pitch": pitch, "volume": volume, "pause_ms": pause_ms,
                "format": fmt, "sample_rate": sample_rate, "channels": channels,
                "normalize": normalize, "trim": trim,
                "timestamps": timestamps, "boundary": boundary,
                "subtitles": subtitles, "subtitle_format": sub_format,
                "save_parts": save_parts,
            }, ensure_ascii=False, sort_keys=True).encode("utf8")).hexdigest()

            cached: dict[str, Any] | None = None
            if use_cache and target.is_file() and target.stat().st_size and sidecar.is_file():
                try:
                    data = json.loads(sidecar.read_text(encoding="utf8"))
                    result = data.get("result")
                    if data.get("signature") == signature and isinstance(result, dict):
                        entries = result.get("audio_files") or []
                        if all(isinstance(e, dict) and isinstance(e.get("path"), str) and Path(e["path"]).is_file() for e in entries):
                            if not subtitles or (captions_path and captions_path.is_file()):
                                cached = result
                except (ValueError, OSError, TypeError):
                    cached = None

            report("preparing", f"Preparing voiceover {batch_index + 1}/{len(texts)}", batch_index * 100 / len(texts),
                   batch_item=batch_index + 1, batch_total=len(texts), total_segments=len(parts))
            if cached is None:
                with tempfile.TemporaryDirectory(prefix=f".edge_tts_{node_id}_", dir=directory) as tempname:
                    tempdir = Path(tempname)
                    created: list[Path] = []
                    timings: list[dict[str, Any]] = []
                    segment_info: list[dict[str, Any]] = []
                    elapsed = 0.0
                    for segment_index, part_text in enumerate(parts):
                        task_index = segment_offset + segment_index
                        tracker.set(task_index, "running")
                        tracker.emit(callback, stage="synthesizing",
                                     message=f"Text {batch_index+1} segment {segment_index+1} running",
                                     force=task_index < 3)
                        source_mp3 = tempdir / f"part_{segment_index:03d}.mp3"
                        for attempt in range(retries + 1):
                            try:
                                report("synthesizing", f"Generating segment {segment_index + 1}/{len(parts)}",
                                       (batch_index + 0.8 * segment_index / len(parts)) * 100 / len(texts),
                                       batch_item=batch_index + 1, segment_index=segment_index + 1,
                                       total_segments=len(parts), attempt=attempt + 1)
                                new_timings = _async_run(lambda: _generate(
                                    part_text, source_mp3, voice=voice, rate=rate, pitch=pitch,
                                    volume=volume, boundary="WordBoundary" if boundary == "word" else "SentenceBoundary",
                                    connect_timeout=connect_timeout, receive_timeout=receive_timeout,
                                ))
                                break
                            except Exception:
                                source_mp3.unlink(missing_ok=True)
                                if attempt == retries:
                                    tracker.set(task_index, "failed", "Speech generation failed after retries")
                                    tracker.emit(callback, stage="synthesizing", message="Speech generation failed", force=True)
                                    raise
                                if retry_delay:
                                    time.sleep(retry_delay * (attempt + 1))
                        tracker.set(task_index, "completed")
                        tracker.emit(callback, stage="synthesizing",
                                     message=f"Speech segment {segment_index+1}/{len(parts)} ready",
                                     force=task_index < 3)
                        created.append(source_mp3)
                        seconds = _duration(source_mp3)
                        if seconds is None:
                            # edge-tts currently produces ~48 kbit/s CBR MP3.
                            seconds = source_mp3.stat().st_size / 6000.0
                        segment_info.append({
                            "index": segment_index, "text": part_text,
                            "start": round(elapsed, 4), "end": round(elapsed + seconds, 4),
                        })
                        for item in new_timings:
                            timings.append({"text": item["text"],
                                            "start": round(elapsed + item["start"], 4),
                                            "end": round(elapsed + item["end"], 4)})
                        elapsed += seconds
                        if segment_index < len(parts) - 1:
                            elapsed += pause_ms / 1000.0

                    report("processing", "Merging speech segments and applying output format",
                           (batch_index + 0.85) * 100 / len(texts), batch_item=batch_index + 1)
                    intermediate = tempdir / "assembled.mp3"
                    if len(created) == 1:
                        shutil.copyfile(created[0], intermediate)
                    else:
                        listing = tempdir / "concat.txt"
                        if pause_ms:
                            silence = tempdir / "silence.mp3"
                            _ffmpeg(["-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                                     "-t", str(pause_ms / 1000), "-c:a", "libmp3lame",
                                     "-ar", "24000", "-ac", "1", "-b:a", "48k", str(silence)], timeout=60)
                        lines = []
                        for idx, item in enumerate(created):
                            lines.append(f"file '{item.name}'")
                            if pause_ms and idx < len(created) - 1:
                                lines.append("file 'silence.mp3'")
                        listing.write_text("\n".join(lines) + "\n", encoding="utf-8")
                        _ffmpeg(["-f", "concat", "-safe", "1", "-i", str(listing),
                                 "-c:a", "libmp3lame", "-ar", "24000", "-ac", "1",
                                 "-b:a", "48k", str(intermediate)], timeout=1800, cwd=tempdir)

                    requires_processing = (
                        fmt != "mp3" or sample_rate != 24000 or channels != "mono"
                        or normalize or trim
                    )
                    produced = intermediate
                    if requires_processing:
                        filters: list[str] = []
                        if trim:
                            # Edge TTS metadata refers to PRE-TRIM positions.
                            filters.append("silenceremove=start_periods=1:start_duration=0.05:"
                                           "start_threshold=-50dB:stop_periods=1:stop_duration=0.15:"
                                           "stop_threshold=-50dB")
                        if normalize:
                            filters.append("loudnorm=I=-16:TP=-1.5:LRA=11")
                        produced = tempdir / f"processed.{fmt}"
                        ffargs = ["-i", str(intermediate), "-ar", str(sample_rate),
                                  "-ac", "1" if channels == "mono" else "2"]
                        if filters:
                            ffargs += ["-af", ",".join(filters)]
                        _ffmpeg([*ffargs, "-c:a", {"mp3": "libmp3lame", "wav": "pcm_s16le", "flac": "flac"}[fmt], str(produced)])
                    if not produced.is_file() or produced.stat().st_size == 0:
                        raise RuntimeError("Final audio is empty")
                    # Atomic replace only after the entire audio job has succeeded.
                    with tempfile.NamedTemporaryFile(dir=directory, prefix=".edge_out_", suffix=f".{fmt}", delete=False) as handle:
                        temp_target = Path(handle.name)
                    try:
                        shutil.copyfile(produced, temp_target)
                        temp_target.replace(target)
                    finally:
                        temp_target.unlink(missing_ok=True)
                    # Keep optional source MP3 parts as separate accessible tracks.
                    track_files = [target]
                    if save_parts:
                        for index, item in enumerate(created, start=1):
                            part_target = directory / f"{stem}_segment_{index:03d}.mp3"
                            shutil.copyfile(item, part_target)
                            track_files.append(part_target)
                    if len(track_files) + track_index > 256:
                        raise ValueError("Too many audio output tracks; disable Save Individual Segments")
                    current_audio: list[dict[str, Any]] = []
                    for item in track_files:
                        entry: dict[str, Any] = {
                            "path": str(item.resolve()), "filename": item.name,
                            "track": track_index, "format": item.suffix.lstrip("."),
                            "duration": _duration(item), "voice": voice,
                            "size_bytes": item.stat().st_size,
                        }
                        if url_root:
                            entry["url"] = f"{url_root}/{track_index}"
                        current_audio.append(entry)
                        track_index += 1
                    captions = _captions(timings, boundary) if subtitles or timestamps else []
                    words = [
                        {"id": index + 1, **item}
                        for index, item in enumerate(timings)
                    ] if boundary == "word" and timestamps else []
                    if captions_path is not None:
                        captions_path.write_text(_subtitle_content(captions, sub_format), encoding="utf8")
                    cached = {
                        "status": "completed", "provider": "edge-tts", "text": text,
                        "voice": voice, "preview": preview, "character_count": len(text),
                        "chunk_count": len(parts), "chunks": segment_info,
                        "duration": _duration(target), "format": fmt,
                        "audio": str(target.resolve()), "audio_path": str(target.resolve()),
                        "audio_file": current_audio[0], "audio_files": current_audio,
                        "words": words, "segments": captions if timestamps else [],
                        "word_count": len(words), "subtitle_format": sub_format if subtitles else None,
                        "subtitles_path": str(captions_path.resolve()) if captions_path else None,
                        "timestamps_alignment": "pre_trim" if trim else "approximate",
                        "note": "Trimming silence can shift timestamps" if trim else None,
                    }
                    sidecar.write_text(json.dumps({"signature": signature, "result": cached}, ensure_ascii=False), encoding="utf8")
            else:
                for task_index in range(segment_offset, segment_offset + len(parts)):
                    tracker.set(task_index, "completed")
                tracker.emit(callback, stage="cache_hit", message="Reused cached speech segments", force=batch_index == 0)
                # Re-map cached per-item tracks to the NEW batch track indices.
                remapped: list[dict[str, Any]] = []
                for old in cached.get("audio_files", []):
                    entry = dict(old, track=track_index)
                    if url_root:
                        entry["url"] = f"{url_root}/{track_index}"
                    remapped.append(entry)
                    track_index += 1
                cached = dict(cached, audio_files=remapped, audio_file=remapped[0])
                report("cache_hit", "Using existing generated speech", (batch_index + 1) * 100 / len(texts))
            segment_offset += len(parts)
            all_audio.extend(cached["audio_files"])
            jobs.append({**cached, "batch_index": batch_index})
            report("batch_item_completed", f"Voiceover {batch_index + 1}/{len(texts)} completed",
                   (batch_index + 1) * 100 / len(texts), batch_item=batch_index + 1, batch_total=len(texts))

        if not all_audio:
            raise RuntimeError("Edge TTS did not generate audio")
        first = jobs[0]
        result = dict(first)
        result["audio_file"] = all_audio[0]
        result["audio_files"] = all_audio
        result["batch_mode"] = batch
        result["batch_count"] = len(jobs)
        if batch:
            result["batch_items"] = jobs
        tracker.emit(callback, stage="segments_complete", message="Speech segments completed", force=True)
        report("completed", "Audio ready; open the workflow audio preview to listen", 100)
        return result

# Relative speed (%), pitch (Hz) and target sentence break (ms). Keep the
# narrator's identity and volume stable even when the scene changes.
_SCENE_DELIVERY = {
    "neutral": (0, 0, 280),
    "calm": (-2, -1, 340),
    "sadness": (-4, -2, 420),
    "suspense": (-2, -2, 440),
    "action": (4, 1, 180),
    "surprise": (2, 2, 320),
    "relief": (-1, 1, 310),
}


def _humanized_speech(
    text: str, emotion: str, rate: int, pitch: int, chunk_size: int,
) -> list[dict[str, Any]]:
    """Direct sentence rhythm without rewriting words, punctuation or tashkeel."""
    speed_delta, pitch_delta, pause = _SCENE_DELIVERY[emotion]
    sentences = [
        part for part in re.split(r"(?<=[.!?؟…])\s+|\n+", text) if part
    ]
    parts = []
    for index, sentence in enumerate(sentences):
        speed, tone, gap = rate + speed_delta, pitch + pitch_delta, pause
        if sentence.endswith(("؟", "?")):
            tone += 2
            gap += 60
        elif sentence.endswith("!"):
            speed += 1
            tone += 1
        elif sentence.endswith(("…", "...")):
            speed -= 2
            gap += 100
        elif index and index == len(sentences) - 1:
            # Settle at the end of a thought.
            speed -= 1
            tone -= 1
        elif index:
            speed += 1

        chunks = _split_text(sentence, chunk_size, "sentence", True)
        for chunk_index, chunk in enumerate(chunks):
            parts.append({
                "text": chunk,
                "rate": _clamp_int(speed, -99, 100)[0],
                "pitch": _clamp_int(tone, -100, 100)[0],
                "pause_after_ms": gap if chunk_index == len(chunks) - 1 else 120,
            })
        if len(parts) > MAX_PARTS:
            raise ValueError(f"Humanization supports up to {MAX_PARTS} speech segments per group")
    return parts


def _join_humanized_speech(paths: list[Path], parts: list[dict[str, Any]], target: Path) -> None:
    # Edge adds its own silence to both ends of each request. Only trim the
    # outside edges, retaining 60 ms on each side and all internal pauses.
    trim = (
        "silenceremove=start_periods=1:start_threshold=-60dB:"
        "start_silence=0.060:detection=peak:window=0.005"
    )
    filters, inputs = [], []
    for idx, (path, part) in enumerate(zip(paths, parts, strict=True)):
        inputs.extend(["-i", path.name])
        prosody = word_filter(part["words"], target.parent, idx) if "words" in part else ""
        kept_ms = 120 if idx + 1 < len(paths) else 60
        pad_ms = max(0, part["pause_after_ms"] - kept_ms)
        filters.append(
            f"[{idx}:a]{prosody}{trim},areverse,{trim},areverse,asetpts=PTS-STARTPTS,"
            f"apad=pad_dur={pad_ms / 1000:.3f}[s{idx}]"
        )
    labels = "".join(f"[s{i}]" for i in range(len(paths)))
    filters.append(f"{labels}concat=n={len(paths)}:v=0:a=1[voice]")
    # A script keeps long groups within the Windows command line limit.
    graph = target.parent / "speech.ffgraph"
    graph.write_text(";\n".join(filters), encoding="utf-8")
    output = ["-map", "[voice]", "-c:a", "libmp3lame", "-b:a", "192k", target.name]
    try:
        _ffmpeg([*inputs, "-/filter_complex", graph.name, *output], cwd=target.parent)
    except RuntimeError as exc:
        if "rubberband" in str(exc).lower() and "no such filter" in str(exc).lower():
            raise RuntimeError(
                "Word humanization needs FFmpeg with the rubberband filter. "
                "Use Sentence mode with this FFmpeg build."
            ) from exc
        if "Unrecognized option '/filter_complex'" not in str(exc):
            raise
        _ffmpeg([*inputs, "-filter_complex_script", graph.name, *output], cwd=target.parent)


def _cliptora_group_tts(node, outputs, workdir):
    import hashlib
    import json
    import math
    import os
    import re
    import shutil
    import tempfile
    import time
    from pathlib import Path

    from app.workflows.engine.InputResolver import resolve_input_path
    from app.workflows.nodes.video.VideoRemix import _manifest

    cfg = node.get("settings") or {}
    manifest = _manifest(outputs, str(cfg.get("input_path") or ""))
    groups = manifest["groups"]

    if not 1 <= len(groups) <= min(200, int(cfg.get("group_limit", 100))):
        raise ValueError("Invalid number of narration groups")

    humanization = _flag(cfg.get("humanization"))
    per_word = humanization and _choice(
        cfg, "humanization_level", {"sentence", "word"}, "sentence"
    ) == "word"
    narrations = None

    if cfg.get("narrations_path"):
        raw = resolve_input_path(
            outputs, str(cfg["narrations_path"])
        )
        # Accept CLIPTORA Universal Items as narration input.
        if isinstance(raw, list) and raw and all(
            isinstance(item, dict) and item.get("__cliptora_item") is True
            for item in raw
        ):
            normalized = []

            for item in raw:
                data = item.get("data") or {}
                payload = data.get("json") or {}

                entries = payload.get("narration")

                if not isinstance(entries, list):
                    entries = data.get("narration")

                if not isinstance(entries, list):
                    raise ValueError(
                        f"Item {item.get('id')} has no narration array"
                    )

                for entry in entries:
                    if not isinstance(entry, dict):
                        raise ValueError("Invalid narration entry")

                    text = entry.get("text")

                    if not isinstance(text, str) or not text.strip():
                        raise ValueError(
                            f"Item {item.get('id')} has empty narration"
                        )

                    normalized.append({
                        "group_id": entry.get("group_id")
                            or data.get("group_id"),
                        "start": entry.get("start"),
                        "end": entry.get("end"),
                        "item_id": item.get("id"),
                        "text": text.strip(),
                        "emotion": entry.get("emotion"),
                        "emphasis": entry.get("emphasis"),
                    })

            raw = normalized
        if not isinstance(raw, list):
            raise ValueError(
                "AI narrations must be a list of {group_id, text}"
            )

        narrations = {}
        positional = all(
            isinstance(item, dict)
            and not item.get("group_id")
            for item in raw
        )

        if positional and len(raw) != len(groups):
            raise ValueError(
                "Ordered AI narrations must match the video group count"
            )

        for index, item in enumerate(raw):
            if not isinstance(item, dict) or not isinstance(
                item.get("text"), str
            ):
                raise ValueError("Invalid narration item")

            gid = str(
                groups[index].get("group_id")
                if positional
                else item.get("group_id") or ""
            )
            if gid in narrations:
                raise ValueError("Repeated group_id in AI narration")
            narrations[gid] = item

        expected = {
            str(group.get("group_id")) for group in groups
        }
        if set(narrations) != expected:
            raise ValueError(
                "AI narration groups do not match the video groups"
            )

    voice = _resolve_voice(cfg)
    profile = str(cfg.get("voice_profile") or "natural")

    if profile not in VOICE_PROFILES:
        raise ValueError("Unknown voice profile")

    if VOICE_PROFILES[profile] is not None:
        rate, pitch, volume = VOICE_PROFILES[profile]
    else:
        rate = int(cfg.get("rate", 0))
        pitch = int(cfg.get("pitch", 0))
        volume = int(cfg.get("volume", 100))

    max_speedup = float(cfg.get("max_speedup", 1.5))
    if not math.isfinite(max_speedup) or not 1 <= max_speedup <= 4:
        raise ValueError("max_speedup must be between 1 and 4")

    chunk_size = int(cfg.get("chunk_size", 2000))
    if not 200 <= chunk_size <= 3000:
        raise ValueError("chunk_size must be between 200 and 3000")

    retries = (
        int(cfg.get("retry_limit_tts", 2))
        if cfg.get("retry_on_fail", True)
        else 0
    )
    if not 0 <= retries <= 5:
        raise ValueError("retry_limit_tts must be between 0 and 5")

    delay = max(
        0, min(30, int(cfg.get("retry_delay_seconds", 2)))
    )
    wait_for_connection = _flag(
        cfg.get("wait_for_connection"),
        True,
    )
    connect_timeout = int(cfg.get("connect_timeout", 10))
    receive_timeout = int(cfg.get("receive_timeout", 60))

    boundary = (
        "WordBoundary"
        if per_word or cfg.get("boundary_mode", "word") == "word"
        else "SentenceBoundary"
    )

    cache_enabled = bool(
        cfg.get("cache_generated_audio", True)
    )
    audio_first = bool(cfg.get("audio_first", True))
    fit = False if audio_first else bool(cfg.get("fit_to_group", True))
    progress = node.get("_progress_callback")
    cancelled = node.get("_cancelled_callback")
    tracker = LiveItemTracker("edge_tts_groups", [
        {"id": str(group.get("group_id") or f"group_{i+1}"),
         "label": f"Group {i+1}: {str(group.get('group_id') or '')[:40]}"}
        for i, group in enumerate(groups)
    ])
    tracker.emit(progress, stage="groups_ready", message=f"{len(groups)} narration groups prepared", force=True)

    workspace = Path(workdir).resolve()
    project_id = workspace.parent.parent.name
    run_id = workspace.name

    if not project_id.isdecimal() or not run_id.isdecimal():
        raise ValueError(
            "Expected a CLIPTORA workflow run folder"
        )

    directory = (
        run_media_dir(workspace) / "audio" / "voiceovers"
    ).resolve()
    directory.mkdir(parents=True, exist_ok=True)

    files = []
    voiceovers = []
    total_chars = 0

    for index, group in enumerate(groups, start=1):
        if callable(cancelled) and cancelled():
            raise RuntimeError("Group TTS cancelled")
        tracker.set(index - 1, "running")
        tracker.emit(progress, stage="group_narration", message=f"Group {index}/{len(groups)} running", force=index <= 3)

        gid = str(group.get("group_id") or "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,120}", gid):
            raise ValueError("Unsafe group_id")

        narration = narrations[gid] if narrations is not None else {}
        text = narration.get("text", str(
            group.get("narration_text") or group.get("selected_text") or ""
        ))

        text = _normal_text(
            text,
            bool(cfg.get("normalize_text", True)),
        )

        if not text:
            raise ValueError(f"Group {gid} has no narration")

        max_chars = int(
            cfg.get("max_chars_per_group", 20000)
        )
        if len(text) > max_chars:
            raise ValueError(
                f"Group {gid} narration is too long"
            )

        total_chars += len(text)
        if total_chars > 200000:
            raise ValueError(
                "Too many narration characters"
            )

        group_seconds = sum(
            float(clip["source_end"])
            - float(clip["source_start"])
            for clip in group["clips"]
        )

        if group_seconds <= 0:
            raise ValueError(
                f"Group {gid} has no video duration"
            )

        destination = directory / f"{gid}.mp3"
        meta_file = directory / f"{gid}.group.json"

        delivery = {}
        if humanization:
            emotion = str(narration.get("emotion") or group.get("emotion") or "").strip().lower()
            if emotion not in _SCENE_DELIVERY:
                emotion = "neutral"
            parts = _humanized_speech(text, emotion, rate, pitch, chunk_size)
            delivery["humanization"] = {
                "emotion": emotion,
                "segments": [
                    {
                        "characters": len(part["text"]),
                        "rate": part["rate"],
                        "pitch": part["pitch"],
                        "pause_after_ms": part["pause_after_ms"],
                    }
                    for part in parts
                ],
            }
            if per_word:
                emphasis = emphasis_keys(narration.get("emphasis") or group.get("emphasis"))
                delivery["humanization"].update(level="word", emphasis=emphasis)

        signature = hashlib.sha256(
            json.dumps(
                {
                    "text": text,
                    "duration": None if audio_first else round(group_seconds, 4),
                    "audio_first": audio_first,
                    "voice": voice,
                    "rate": rate,
                    "pitch": pitch,
                    "volume": volume,
                    "max_speedup": max_speedup,
                    "fit": fit,
                    "boundary": boundary,
                    **delivery,
                },
                sort_keys=True,
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()

        reusable = False

        if (
            cache_enabled
            and destination.is_file()
            and meta_file.is_file()
        ):
            try:
                metadata = json.loads(
                    meta_file.read_text(encoding="utf-8")
                )
                length = _duration(destination)
                reusable = (
                    metadata.get("signature") == signature
                    and length is not None
                    and (
                        audio_first
                        or length <= group_seconds + 0.12
                    )
                )
                if reusable and per_word:
                    cached_words = metadata.get("word_delivery")
                    reusable = (
                        isinstance(cached_words, list) and len(cached_words) == len(parts)
                        and all(isinstance(words, list) and words for words in cached_words)
                    )
                    if reusable:
                        for part, words in zip(parts, cached_words):
                            part["words"] = words
            except (ValueError, OSError):
                reusable = False

        if reusable:
            length = _duration(destination)
            status = "reused"

        else:
            if callable(progress):
                progress({
                    "stage": "synthesizing",
                    "message": f"Narrating {gid}",
                    "progress": round(
                        100 * (index - 1) / len(groups), 1
                    ),
                })

            if not humanization:
                parts = [
                    {"text": part, "rate": rate, "pitch": pitch}
                    for part in _split_text(text, chunk_size, "sentence", True)
                ]

            with tempfile.TemporaryDirectory(
                prefix="edge-group-",
                dir=directory,
            ) as tmp:
                temporary = Path(tmp)
                mp3_parts = []

                for part_index, part in enumerate(parts):
                    mp3 = (
                        temporary
                        / f"part_{part_index:04d}.mp3"
                    )

                    def connection_wait(
                        attempt: int,
                        pause: float,
                        error: BaseException,
                    ) -> None:
                        tracker.emit(
                            progress,
                            stage="waiting_connection",
                            message=(
                                f"Connection unavailable for {gid}; "
                                f"retrying in {int(pause)}s"
                            ),
                            force=True,
                            connection_attempt=attempt,
                            retry_in_seconds=pause,
                            error_type=type(error).__name__,
                        )

                    timings = _generate_with_connection_recovery(
                        lambda: _async_run(
                            lambda: _generate(
                                part["text"],
                                mp3,
                                voice=voice,
                                rate=part["rate"],
                                pitch=part["pitch"],
                                volume=volume,
                                boundary=boundary,
                                connect_timeout=connect_timeout,
                                receive_timeout=receive_timeout,
                            )
                        ),
                        retries=retries,
                        retry_delay=delay,
                        wait_for_connection=wait_for_connection,
                        cancelled=cancelled,
                        on_connection_wait=connection_wait,
                    )
                    if per_word:
                        part["words"] = word_delivery(timings, part["text"], emphasis)

                    mp3_parts.append(mp3)

                joined = temporary / "joined.mp3"

                if humanization:
                    _join_humanized_speech(mp3_parts, parts, joined)
                elif len(mp3_parts) == 1:
                    shutil.copyfile(
                        mp3_parts[0], joined
                    )
                else:
                    concat_list = temporary / "files.txt"
                    concat_list.write_text(
                        "\n".join(
                            f"file '{part.name}'"
                            for part in mp3_parts
                        ),
                        encoding="utf-8",
                    )

                    _ffmpeg(
                        [
                            "-f", "concat",
                            "-safe", "1",
                            "-i", str(concat_list),
                            "-codec:a", "libmp3lame",
                            "-b:a", "192k",
                            str(joined),
                        ],
                        cwd=temporary,
                    )

                original_seconds = _duration(joined)

                if original_seconds is None:
                    raise ValueError(
                        f"Unreadable voiceover for {gid}"
                    )

                candidate = joined

                if (
                    not audio_first
                    and original_seconds > group_seconds + 0.12
                ):
                    required_speed = (
                        original_seconds / group_seconds
                    )

                    if (
                        not fit
                        or required_speed > max_speedup
                    ):
                        raise ValueError(
                            f"Narration {gid}: "
                            f"{original_seconds:.2f}s "
                            f"exceeds group "
                            f"{group_seconds:.2f}s; "
                            "shorten the AI script or "
                            "increase group duration"
                        )

                    candidate = (
                        temporary / "fitted.mp3"
                    )
                    speed = min(
                        max_speedup,
                        required_speed * 1.01,
                    )

                    _ffmpeg([
                        "-i", str(joined),
                        "-af", f"atempo={speed:.8f}",
                        "-codec:a", "libmp3lame",
                        "-b:a", "192k",
                        str(candidate),
                    ])

                length = _duration(candidate)

                if length is None or (
                    not audio_first
                    and length > group_seconds + 0.12
                ):
                    raise ValueError(
                        f"Narration {gid} still "
                        "exceeds its group"
                    )

                staged = (
                    directory
                    / f".{gid}.{os.getpid()}.mp3"
                )

                try:
                    shutil.copyfile(
                        candidate, staged
                    )
                    os.replace(
                        staged, destination
                    )
                finally:
                    staged.unlink(missing_ok=True)

            meta_file.write_text(
                json.dumps({
                    "signature": signature,
                    "duration": length,
                    **({"word_delivery": [p["words"] for p in parts]} if per_word else {}),
                }),
                encoding="utf-8",
            )
            status = "generated"

        if per_word:
            for segment, part in zip(delivery["humanization"]["segments"], parts):
                segment["words"] = part["words"]

        final_path = destination.resolve()
        file_id = hashlib.sha256(
            str(final_path).encode("utf-8")
        ).hexdigest()[:24]

        url = (
            f"/api/v1/workflows/{project_id}"
            f"/runs/{run_id}/audios/{file_id}"
        )

        voiceover = {
            "group_id": gid,
            "path": str(final_path),
            "filename": destination.name,
            "url": url,
            "duration": round(length, 4),
            "measured_duration": round(length, 4),
            "mime_type": "audio/mpeg",
            "timeline_duration": round(
                length if audio_first else group_seconds, 4
            ),
            "text": text,
            "status": status,
            **delivery,
        }

        group["narration_text"] = text
        group["voiceover"] = voiceover

        voiceovers.append(voiceover)
        files.append({
            "group_id": gid,
            "path": str(final_path),
            "filename": destination.name,
            "url": url,
            "duration": round(length, 4),
            "measured_duration": round(length, 4),
            "format": "mp3",
            "mime_type": "audio/mpeg",
            "track": len(files),
        })

        tracker.set(index - 1, "completed")
        tracker.emit(progress, stage="group_narration",
                     message=f"Narration {index}/{len(groups)} ready", force=index <= 3)

    tracker.emit(progress, stage="groups_complete", message="Narration groups completed", force=True)
    return {
        "status": "completed",
        "provider": "edge-tts",
        "voice": voice,
        "clip_manifest": manifest,
        "voiceovers": voiceovers,
        "audio_files": files,
        "audio_file": files[0] if files else None,
    }


EdgeTTSNode.operations["audio.edge_tts_groups"] = {
    "icon": "lucide:audio-lines",
    "label": "Per-Group Continuous Voice-over (Edge TTS)",
    "input_types": ["json"],
    "output_types": ["audio", "json"],
    "settings": {
        "input_path": "",
        "narrations_path": "",
        "voice_mode": "selected",
        "voice": "ar-BH-AliNeural",
        "voice_profile": "natural",
        "humanization": False,
        "humanization_level": "sentence",
        "rate": 0,
        "pitch": 0,
        "volume": 100,
        "normalize_text": True,
        "chunk_size": 2000,
        "group_limit": 100,
        "max_chars_per_group": 20000,
        "audio_first": True,
        "fit_to_group": False,
        "max_speedup": 1.5,
        "cache_generated_audio": True,
        "boundary_mode": "word",
        "retry_on_fail": True,
        "retry_limit_tts": 2,
        "retry_delay_seconds": 2,
        "wait_for_connection": True,
        "connect_timeout": 10,
        "receive_timeout": 60,
    },
}

EdgeTTSNode.parameter_fields["audio.edge_tts_groups"] = {
    "input_path": {
        "type": "string",
        "title": "Clip Manifest",
        "widget": "upstream",
        "accepts": ["json"],
    },
    "narrations_path": {
        "type": "string",
        "title": "AI Narrations",
        "widget": "upstream",
        "accepts": ["json"],
    },
    "voice": {
        "type": "string",
        "title": "Voice",
        "options": [
            {"value": name, "label": title}
            for name, title in VOICE_CHOICES
        ],
    },
    "voice_profile": {
        "type": "string",
        "title": "Voice Profile",
        "enum": list(VOICE_PROFILES),
    },
    "humanization": {
        "type": "boolean",
        "title": "Humanization",
        "description": "Vary speed, pitch and pauses by scene. Optional narration emotion: "
                       + ", ".join(_SCENE_DELIVERY) + ".",
    },
    "humanization_level": {
        "type": "string",
        "title": "Humanization Level",
        "options": [
            {"value": "sentence", "label": "Sentence"},
            {"value": "word", "label": "Word by word"},
        ],
        "description": "With Humanization on, Word by word adjusts pitch and tempo using Edge word timings. "
                       "Optional emphasis accepts up to two focus words per group.",
    },
    "audio_first": {
        "type": "boolean",
        "title": "Audio-First (Keep Natural Voice Duration)",
    },
    "max_speedup": {
        "type": "number",
        "title": "Maximum Voice Speedup",
        "minimum": 1,
        "maximum": 4,
    },
    "chunk_size": {
        "type": "integer",
        "title": "Characters per Chunk",
        "minimum": 200,
        "maximum": 3000,
    },
    "group_limit": {
        "type": "integer",
        "title": "Maximum Groups",
        "minimum": 1,
        "maximum": 200,
    },
    "max_chars_per_group": {
        "type": "integer",
        "title": "Max Text per Group",
        "minimum": 100,
        "maximum": 40000,
    },
    "fit_to_group": {
        "type": "boolean",
        "title": "Fit Audio to Group",
    },
    "cache_generated_audio": {
        "type": "boolean",
        "title": "Reuse Cached Audio",
    },
    "rate": {
        "type": "integer",
        "title": "Speed (%)",
        "minimum": -100,
        "maximum": 100,
    },
    "pitch": {
        "type": "integer",
        "title": "Pitch (Hz)",
        "minimum": -100,
        "maximum": 100,
    },
    "volume": {
        "type": "integer",
        "title": "Volume (%)",
        "minimum": 0,
        "maximum": 200,
    },
    "retry_on_fail": {
        "type": "boolean",
        "title": "Retry Failed Audio",
    },
    "retry_limit_tts": {
        "type": "integer",
        "title": "Retries",
        "minimum": 0,
        "maximum": 5,
    },
    "wait_for_connection": {
        "type": "boolean",
        "title": "Wait for Connection and Resume",
    },
}

_original_edge_tts_execute = EdgeTTSNode.execute_operation


def _cliptora_edge_dispatch(
    self, operation, node, outputs, source, workdir
):
    if operation == "audio.edge_tts_groups":
        return _cliptora_group_tts(
            node, outputs, workdir
        )

    return _original_edge_tts_execute(
        self, operation, node, outputs, source, workdir
    )


EdgeTTSNode.execute_operation = _cliptora_edge_dispatch
