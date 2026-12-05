from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))

from app.workflows.nodes.video.VideoRemix import _render_chunk, _render_chunk_key


def _clip(index: int) -> dict:
    start = 100.0 + index * 7.0
    return {
        'instance_id': f'clip-{index}',
        'group_id': 'group-1',
        'source_start': start,
        'source_end': start + 2.0,
        'duration': 2.0,
        'timeline_start': index * 2.0,
        'transforms': {'zoom': 1.1},
        'freeze_frame': False,
        'selected_text': '',
        'voiceover_status': None,
        'voiceover': None,
    }


def test_render_chunk_uses_direct_seek_inputs_and_bounded_graph(tmp_path: Path):
    source = tmp_path / 'long-source.mp4'
    source.write_bytes(b'source')
    target = tmp_path / 'chunk.mp4'
    clips = [_clip(index) for index in range(12)]
    commands: list[tuple[str, ...]] = []

    def fake_progress(*args, **kwargs):
        commands.append(args)
        Path(args[-1]).write_bytes(b'mp4')

    with patch(
        'app.workflows.nodes.video.VideoRemix.media.tool_progress',
        side_effect=fake_progress,
    ):
        _render_chunk(
            source,
            clips,
            target,
            width=1280,
            height=720,
            audio=True,
        )

    assert target.read_bytes() == b'mp4'
    assert len(commands) == 1
    command = commands[0]
    assert command.count('-ss') == len(clips)
    assert command.count('-i') == len(clips)
    assert command.count(str(source)) == len(clips)
    assert ('-preset', 'veryfast') == command[
        command.index('-preset'):command.index('-preset') + 2
    ]


def test_render_chunk_cache_key_tracks_source_and_plan(tmp_path: Path):
    source = tmp_path / 'source.mp4'
    source.write_bytes(b'first')
    clips = [_clip(0)]
    first = _render_chunk_key(
        source, clips, width=1280, height=720, audio=True
    )
    assert first == _render_chunk_key(
        source, clips, width=1280, height=720, audio=True
    )

    changed = [dict(clips[0], duration=2.5)]
    assert first != _render_chunk_key(
        source, changed, width=1280, height=720, audio=True
    )
    source.write_bytes(b'source changed')
    assert first != _render_chunk_key(
        source, clips, width=1280, height=720, audio=True
    )
