from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.workflows.nodes.audio import EdgeTTS


ARABIC = "وَفَجْأَةً، يَسْمَعُ صَوْتًا قَوِيًّا!"


def _rows(second_text: str = "يَرْكُضُ بِكُلِّ قُوَّتِهِ.") -> list[dict]:
    return [
        {
            "segment_id": "scene_A", "text": ARABIC, "original_text": ARABIC,
            "start": 2.0, "end": 5.0, "target_duration": 3.0,
            "emotion": "shock", "intensity": 90, "rate_percent": 12,
            "pitch_hz": 6, "volume_percent": 8,
            "pause_before_ms": 100, "pause_after_ms": 350,
        },
        {
            "segment_id": "scene_B", "text": second_text, "original_text": second_text,
            "start": 5.0, "end": 8.0, "emotion": "action",
            "rate": "+20%", "pitch_directive": "+5Hz",
            "volume_directive": "+10%", "pause_before_ms": 250,
            "pause_after_ms": 100,
        },
    ]


def test_existing_node_defaults_to_manual_and_bahrain_arabic_voice():
    settings = EdgeTTS.EdgeTTSNode.operations["audio.edge_tts"]["settings"]
    assert settings["voice_control_mode"] == "manual"
    assert settings["voice"] == "ar-BH-AliNeural"
    assert "audio.edge_tts_dynamic" not in EdgeTTS.EdgeTTSNode.operations


def test_directed_input_preserves_text_diacritics_ids_and_timestamps():
    rows, envelope = EdgeTTS._directed_input(
        {"director": {"target_tts_provider": "edge-tts", "directed_narration": _rows()}}, ""
    )
    assert rows[0]["text"] == ARABIC
    assert rows[0]["original_text"] == ARABIC
    assert rows[0]["segment_id"] == "scene_A"
    assert rows[0]["start"] == 2.0
    assert envelope["target_tts_provider"] == "edge-tts"


def test_directed_input_rejects_rewritten_text_and_duplicate_ids():
    rewritten = _rows()
    rewritten[0]["text"] = "نص مختلف"
    with pytest.raises(ValueError, match="changed the original text"):
        EdgeTTS._directed_input({"director": {"directed_narration": rewritten}}, "")
    duplicated = _rows()
    duplicated[1]["segment_id"] = "scene_A"
    with pytest.raises(ValueError, match="Duplicate"):
        EdgeTTS._directed_input({"director": {"directed_narration": duplicated}}, "")


def test_dynamic_and_hybrid_parameters_use_supported_edge_controls_only():
    cfg = {"maximum_pause_duration_ms": 5000}
    row = _rows()[0]
    dynamic = EdgeTTS._directed_parameters(row, cfg, "dynamic", "ar-BH-AliNeural", -4, -2, 95)
    hybrid = EdgeTTS._directed_parameters(row, cfg, "hybrid", "ar-BH-AliNeural", -4, -2, 95)
    assert (dynamic["rate"], dynamic["pitch"], dynamic["volume"]) == (12, 6, 108)
    assert (hybrid["rate"], hybrid["pitch"], hybrid["volume"]) == (8, 4, 103)
    assert dynamic["pause_before_ms"] == 100
    assert "emotion" not in dynamic


def test_fingerprint_covers_every_synthesis_relevant_control():
    cfg = {
        "fit_to_target_duration": True, "max_target_speedup": 2.0,
        "connect_timeout": 10, "receive_timeout": 60,
    }
    row = _rows()[0]
    params = EdgeTTS._directed_parameters(
        row, {**cfg, "maximum_pause_duration_ms": 5000}, "dynamic",
        "ar-BH-AliNeural", 0, 0, 100,
    )
    base = EdgeTTS._directed_fingerprint(row, params, cfg)
    for key, value in {
        "voice": "ar-SA-HamedNeural", "rate": 13, "pitch": 7, "volume": 109,
        "pause_before_ms": 101, "pause_after_ms": 351, "target_duration": 3.1,
    }.items():
        changed = dict(params, **{key: value})
        assert EdgeTTS._directed_fingerprint(row, changed, cfg) != base
    assert EdgeTTS._directed_fingerprint(dict(row, text=row["text"] + "!"), params, cfg) != base


def test_provider_capability_validation_rejects_wrong_target(tmp_path: Path):
    node = {
        "id": "edge", "settings": {
            "voice_control_mode": "dynamic", "voice": "ar-BH-AliNeural",
            "validate_provider_capabilities": True,
        },
    }
    with pytest.raises(ValueError, match="select Edge-TTS"):
        EdgeTTS._execute_directed_tts(
            node,
            {"director": {"target_tts_provider": "elevenlabs", "directed_narration": _rows()}},
            tmp_path,
            "dynamic",
        )


def test_per_segment_cache_reuses_only_unchanged_audio(monkeypatch, tmp_path: Path):
    calls: list[str] = []

    async def fake_generate(text: str, path: Path, **kwargs):
        calls.append(text)
        path.write_bytes(("audio:" + text).encode("utf-8"))
        return []

    def fake_process(raw: Path, target: Path, *, plan, **kwargs):
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(raw, target)
        return {
            **plan, "final_processed_duration": 1.25,
            "generated_speech_duration": 1.0,
        }

    monkeypatch.setattr(EdgeTTS, "run_media_dir", lambda workdir: Path(workdir) / "media")
    monkeypatch.setattr(EdgeTTS, "_generate", fake_generate)
    monkeypatch.setattr(EdgeTTS, "_process_directed_mp3", fake_process)
    monkeypatch.setattr(EdgeTTS, "_duration", lambda path: 1.25 if Path(path).is_file() else None)
    monkeypatch.setattr(EdgeTTS, "_edge_engine_version", lambda: "test")

    settings = {
        "voice_control_mode": "dynamic", "voice": "ar-BH-AliNeural",
        "directed_concurrency": 2, "retry_delay_seconds": 0,
        "cache_generated_audio": True, "validate_provider_capabilities": True,
        "merge_directed_audio": False,
    }
    node = {"id": "edge", "settings": settings}
    first_workdir = tmp_path / "1" / "5" / "runs" / "1"
    second_workdir = tmp_path / "1" / "5" / "runs" / "2"
    first_workdir.mkdir(parents=True)
    second_workdir.mkdir(parents=True)
    source = {"target_tts_provider": "edge-tts", "directed_narration": _rows()}

    first = EdgeTTS.EdgeTTSNode().execute_operation(
        "audio.edge_tts", node, {"director": source}, None, first_workdir
    )
    changed_source = {
        "target_tts_provider": "edge-tts",
        "directed_narration": _rows("نَصٌّ جَدِيدٌ لِلْمَشْهَدِ الثَّانِي."),
    }
    second = EdgeTTS.EdgeTTSNode().execute_operation(
        "audio.edge_tts", node, {"director": changed_source}, None, second_workdir
    )

    assert len(calls) == 3
    assert first["cache_stats"] == {"generated": 2, "reused": 0}
    assert second["cache_stats"] == {"generated": 1, "reused": 1}
    assert second["directed_narration"][0]["synthesis_status"] == "reused"
    assert second["directed_narration"][1]["synthesis_status"] == "generated"
    assert second["directed_narration"][0]["text"] == ARABIC
    assert second["audio_files"][0]["segment_id"] == "scene_A"
    assert second["provider_capabilities"]["emotion_native"] is False
    assert second["directed_narration"][0]["pause_after_ms"] == 350
    assert second["directed_narration"][1]["pause_before_ms"] == 0
    first_timing = second["timing_report"]["segments"][0]
    assert first_timing["original_target_duration"] == 3.0
    assert first_timing["generated_speech_duration"] == 1.0
    assert first_timing["final_processed_duration"] == 1.25
    assert first_timing["available_timeline_space"] == 3.0
    assert second["timing_report"]["requested_pause_ms"] > second["timing_report"]["applied_pause_ms"]


def test_cancellation_stops_directed_generation(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(EdgeTTS, "run_media_dir", lambda workdir: Path(workdir) / "media")
    node = {
        "id": "edge", "settings": {
            "voice_control_mode": "dynamic", "voice": "ar-BH-AliNeural",
            "cache_generated_audio": False,
        },
        "_cancelled_callback": lambda: True,
    }
    with pytest.raises(RuntimeError, match="cancelled"):
        EdgeTTS._execute_directed_tts(
            node, {"director": {"directed_narration": _rows()}}, tmp_path, "dynamic"
        )


def test_audio_first_attaches_group_voiceovers_for_video_remix(monkeypatch, tmp_path: Path):
    async def fake_generate(text: str, path: Path, **kwargs):
        path.write_bytes(("audio:" + text).encode("utf-8"))
        return []

    def fake_process(raw: Path, target: Path, *, plan, **kwargs):
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(raw, target)
        return {**plan, "final_processed_duration": 2.5, "generated_speech_duration": 2.5}

    monkeypatch.setattr(EdgeTTS, "run_media_dir", lambda workdir: Path(workdir) / "media")
    monkeypatch.setattr(EdgeTTS, "_generate", fake_generate)
    monkeypatch.setattr(EdgeTTS, "_process_directed_mp3", fake_process)
    monkeypatch.setattr(EdgeTTS, "_duration", lambda path: 2.5 if Path(path).is_file() else None)
    workdir = tmp_path / "1" / "5" / "runs" / "1"
    workdir.mkdir(parents=True)
    manifest = {
        "version": 1,
        "groups": [
            {
                "group_id": group_id,
                "clips": [{
                    "instance_id": f"clip_{index}", "source_start": index * 3.0,
                    "source_end": index * 3.0 + 3.0, "selected_text": row["text"],
                }],
            }
            for index, (group_id, row) in enumerate(zip(("scene_A", "scene_B"), _rows()))
        ],
    }
    result = EdgeTTS._execute_directed_tts(
        {
            "id": "edge", "settings": {
                "voice": "ar-BH-AliNeural", "synchronization_mode": "audio_first",
                "cache_generated_audio": False, "merge_directed_audio": False,
            },
        },
        {
            "director": {"target_tts_provider": "edge-tts", "directed_narration": _rows()},
            "clips": {"clip_manifest": manifest},
        },
        workdir,
        "dynamic",
    )
    assert result["audio_first_sync"]["enabled"] is True
    assert result["audio_first_sync"]["compatible_downstream"] is True
    assert result["clip_manifest"]["groups"][0]["voiceover"]["group_id"] == "scene_A"
    assert Path(result["clip_manifest"]["groups"][0]["voiceover"]["path"]).parent.name == "voiceovers"
