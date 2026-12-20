from __future__ import annotations

from pathlib import Path
from unittest.mock import ANY, patch

import pytest

import app.workflows.utils.AudioTiming as timing
import app.workflows.nodes.video.ClipInstances as clips
from app.workflows.utils.Credentials import bind_for_node, execution_owner
from app.workflows.nodes.video.ClipInstances import ClipInstancesNode


def manifest():
    return {
        "version": 1,
        "groups": [{
            "group_id": "group_a",
            "label": "Group A",
            "clips": [
                {"clip_id": "a", "instance_id": "A1", "label": "A1",
                 "source_start": 0.0, "source_end": 2.0,
                 "selected_text": "first source sentence", "transforms": {}},
                {"clip_id": "b", "instance_id": "A2", "label": "A2",
                 "source_start": 2.0, "source_end": 4.0,
                 "selected_text": "second source sentence", "transforms": {}},
            ],
        }],
    }


def node():
    return {
        "id": "voice_sync", "type": "video.clip_voiceover_sync", "depends_on": ["merge"],
        "settings": {
            "input_path": "merge.clip_manifest", "credential_id": 1,
            "model": "gemini-3.5-flash-lite", "request_delay_seconds": 0,
            "max_adjustments": 1, "minimum_coverage": 0.7,
            "target_coverage": 0.88, "maximum_coverage": 1.08,
            "voice": "ar-MA-JamalNeural", "allow_partial": False,
        },
    }


def workspace(tmp_path: Path) -> Path:
    result = tmp_path / "1" / "2" / "runs" / "3"
    result.mkdir(parents=True)
    return result


def test_sync_rewrites_short_audio_and_checkpoints_success(monkeypatch, tmp_path):
    workdir = workspace(tmp_path)
    generated: dict[str, int] = {}
    durations: dict[str, float] = {}
    prompts: list[str] = []

    def fake_gemini(_node, payload, prompt, _source, _workdir):
        prompts.append(prompt)
        return f"نَصٌّ مُشَكَّلٌ {payload['instance_id']} {len(prompts)}"

    def fake_tts(_node, group, clip, text, target_workdir):
        ident = clip["instance_id"]
        generated[ident] = generated.get(ident, 0) + 1
        duration = 0.5 if ident == "A2" and generated[ident] == 1 else 1.65
        folder = target_workdir / "media" / "audio" / "voiceovers"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{ident}.mp3"
        path.write_bytes((ident * 80).encode())
        durations[str(path.resolve())] = duration
        result = dict(clip)
        result["selected_text"] = text
        result["voiceover"] = {"instance_id": ident, "path": str(path.resolve()),
                               "duration": duration, "filename": path.name}
        return result

    monkeypatch.setattr(clips, "_gemini_script", fake_gemini)
    monkeypatch.setattr(clips, "_synthesize", fake_tts)
    monkeypatch.setattr(timing, "audio_duration", lambda path: durations[str(path.resolve())])

    result = ClipInstancesNode().execute_operation(
        "video.clip_voiceover_sync", node(), {"merge": {"clip_manifest": manifest()}},
        None, workdir,
    )

    assert result["status"] == "completed"
    assert result["audio_sync"]["valid"] is True
    assert generated == {"A1": 1, "A2": 2}
    assert result["item_execution"]["completed"] == 2
    assert all(clip["voiceover_status"] == "ready"
               for group in result["clip_manifest"]["groups"] for clip in group["clips"])
    assert any("expand_narration" in prompt for prompt in prompts)

    monkeypatch.setattr(clips, "_gemini_script", lambda *_: pytest.fail("Gemini reran a checkpoint"))
    monkeypatch.setattr(clips, "_synthesize", lambda *_: pytest.fail("TTS reran a checkpoint"))
    resumed = ClipInstancesNode().execute_operation(
        "video.clip_voiceover_sync", node(), {"merge": {"clip_manifest": manifest()}},
        None, workdir,
    )
    assert resumed["status"] == "completed"
    assert all(item["data"]["cached"] for item in resumed["items"])


def test_audio_timing_reports_short_ready_and_long():
    assert timing.sync_report(2.0, 0.5)["adjustment"] == "expand_narration"
    assert timing.sync_report(2.0, 1.7)["valid"] is True
    assert timing.sync_report(2.0, 2.3)["adjustment"] == "shorten_narration"


def test_retry_prompt_has_word_budget_and_timing_correction():
    prompt = clips._narration_prompt(
        instance_id="A1", group_id="group_a", evidence="evidence",
        clip_seconds=2.08, target_seconds=1.83, previous="long narration",
        timing={"audio_seconds": 3.74, "adjustment": "shorten_narration"},
    )
    assert "between 2 and 3 spoken words" in prompt
    assert "Shorten it aggressively" in prompt
    assert "Measured audio: 3.74 seconds" in prompt


def test_extract_instances_preserves_manifest_order():
    result = ClipInstancesNode().execute_operation(
        "video.clip_instances", {"id": "extract", "settings": {"input_path": "merge.clip_manifest"}},
        {"merge": {"clip_manifest": manifest()}}, None, Path("."),
    )
    assert [item["id"] for item in result["items"]] == ["A1", "A2"]
    assert [item["index"] for item in result["items"]] == [0, 1]


def test_per_clip_voiceover_node_binds_as_gemini():
    credential_node = {
        "type": "video.clip_voiceover_sync",
        "settings": {"credential_id": 7},
    }
    with patch("app.workflows.utils.Credentials.CredentialService.resolve",
               return_value={"api_key": "test"}) as resolve:
        with execution_owner(1):
            with bind_for_node(credential_node):
                pass
    resolve.assert_called_once_with(ANY, 1, 7, "gemini")
