from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.workflows.nodes.audio.Audio import AudioNode
from app.workflows.nodes.video.VideoRemix import _include_original_audio


def _manifest(*, voiceover: bool = True) -> dict:
    group = {
        "group_id": "group-1",
        "clips": [{
            "instance_id": "clip-1",
            "source_start": 0.0,
            "source_end": 2.0,
        }],
    }
    if voiceover:
        group["voiceover"] = {
            "path": "voiceovers/group-1.mp3",
            "duration": 2.0,
        }
    return {"version": 1, "groups": [group]}


def test_remove_original_audio_preserves_voiceover_and_sets_policy():
    source = {
        "clip_manifest": _manifest(),
        "voiceovers": [{"group_id": "group-1"}],
    }
    result = AudioNode().execute_operation(
        "audio.remove_original",
        {
            "id": "mute_original",
            "settings": {"require_voiceover": True},
        },
        {"edge_tts": source},
        None,
        Path("."),
    )

    assert result["original_audio_removed"] is True
    assert result["voiceovers_preserved"] == 1
    assert result["voiceovers"] == source["voiceovers"]
    assert result["clip_manifest"]["groups"][0]["voiceover"]
    assert result["clip_manifest"]["audio_policy"] == {
        "include_original_audio": False,
        "mode": "voiceover_only",
        "source_node_id": "mute_original",
    }


def test_remove_original_audio_refuses_accidental_silent_video():
    with pytest.raises(ValueError, match="No Edge TTS voice-over"):
        AudioNode().execute_operation(
            "audio.remove_original",
            {"id": "mute", "settings": {"require_voiceover": True}},
            {"clips": {"clip_manifest": _manifest(voiceover=False)}},
            None,
            Path("."),
        )


def test_audio_policy_overrides_render_include_audio_checkbox():
    manifest = _manifest()
    assert _include_original_audio(manifest, {"include_audio": True}) is True
    manifest["audio_policy"] = {"include_original_audio": False}
    assert _include_original_audio(manifest, {"include_audio": True}) is False
