from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.workflows.engine.Registry import discovered
from app.workflows.engine.Engine import is_transient_service_error, run_graph
from app.workflows.nodes.ai.VoiceDirector import (
    EMOTIONS,
    ProviderAdapter,
    BUILT_IN_PRESETS,
    VoiceDirectionValidationError,
    VoiceDirectorNode,
    _apply_segment_overrides,
    _automatic_directions,
    _normalize_segments,
    _resolve_presets,
    _safe_ranges,
    _tts_capability_profile,
    _tts_parameters,
)


ARABIC = "إِنَّ الوَقْتَ يَنْفَدُ، وَلَا مَجَالَ لِلتَّرَدُّدِ!"


def node(settings: dict | None = None, **private) -> dict:
    defaults = VoiceDirectorNode.operations["ai.voice_director"]["settings"]
    return {
        "id": "voice_director",
        "type": "ai.voice_director",
        "depends_on": ["narration"],
        "cache": True,
        "retry_limit": 2,
        "settings": {**defaults, **(settings or {})},
        **private,
    }


def timed_input() -> dict:
    return {
        "narration": [
            {
                "segment_id": "scene_A",
                "start": 2.25,
                "end": 8.75,
                "text": ARABIC,
                "scene_context": "The family is in danger.",
            },
            {
                "id": "scene_B",
                "start": 8.75,
                "end": 14.0,
                "text": "يَكْتَشِفُ الحَقِيقَةَ أَخِيرًا.",
            },
        ]
    }


def strict_direction(segment_id: str, text: str, **overrides) -> dict:
    return {
        "segment_id": segment_id,
        "text": text,
        "preset_id": "neutral",
        "emotion": "neutral",
        "intensity": 50,
        "rate": "+0%",
        "pitch": "+0Hz",
        "volume": "+0%",
        "pause_before_ms": 0,
        "pause_after_ms": 250,
        "emphasis_metadata": {"words": [], "level": "none"},
        "delivery_instructions": "Natural cinematic delivery.",
        **overrides,
    }


def execute(config: dict, outputs: dict, tmp_path: Path, **private):
    return VoiceDirectorNode().execute_operation(
        "ai.voice_director",
        node(config, **private),
        outputs,
        None,
        tmp_path,
    )


def test_manual_direction_preserves_text_diacritics_ids_and_timestamps(tmp_path: Path):
    events: list[dict] = []
    result = execute(
        {
            "direction_mode": "manual",
            "input_path": "narration.narration",
            "manual_emotion": "urgency",
            "manual_emotional_intensity": 88,
            "manual_speaking_rate": 1.18,
            "manual_pitch": 2,
            "manual_volume": 94,
            "manual_pause_before": 0.2,
            "manual_pause_after": 0.45,
            "manual_emphasis_metadata": {"words": ["الوَقْتَ"], "level": "strong"},
            "manual_delivery_instructions": "Short, forceful delivery.",
            "custom_direction_instructions": "Keep the performance cinematic.",
            "target_language": "ar",
            "target_tts_provider": "edge-tts",
        },
        {"narration": timed_input()},
        tmp_path,
        _progress_callback=events.append,
    )
    first = result["directed_narration"][0]
    assert first["segment_id"] == "scene_A"
    assert first["text"] == ARABIC
    assert first["original_text"] == ARABIC
    assert first["start"] == 2.25
    assert first["end"] == 8.75
    assert first["target_duration"] == 6.5
    assert first["emotion"] == "urgency"
    assert first["speaking_rate"] == 1.18
    assert first["delivery_instructions"] == (
        "Short, forceful delivery.\nKeep the performance cinematic."
    )
    assert result["generates_audio"] is False
    assert result["provider"] == "manual"
    assert result["target_tts_provider"] == "edge-tts"
    assert [event["stage"] for event in events] == ["reading", "analyzing", "finalizing"]
    assert not list(tmp_path.iterdir())


def test_single_text_is_supported_without_rewriting(tmp_path: Path):
    result = execute(
        {"direction_mode": "manual", "input_path": "source.text"},
        {"source": {"text": ARABIC}},
        tmp_path,
    )
    assert result["segment_count"] == 1
    assert result["directed_narration"][0]["text"] == ARABIC
    assert result["directed_narration"][0]["start"] is None
    assert result["directed_narration"][0]["target_duration"] is None


def test_item_execution_wrapper_prefers_structured_narration_over_raw_ai_text():
    wrapped = {
        "items": [{
            "id": "chunk_9",
            "data": {
                "text": '{"narration":[{"text":"raw json"}]}',
                "narration": [{"start": 4, "end": 9, "text": ARABIC}],
            },
        }]
    }
    segments = _normalize_segments(wrapped)
    assert segments == [{
        "segment_id": "chunk_9",
        "text": ARABIC,
        "start": 4,
        "end": 9,
        "target_duration": 5.0,
        "scene_context": None,
        "scene_metadata": None,
        "emotion": None,
        "emotional_intensity": None,
        "speaking_rate": None,
        "pitch": None,
        "volume": None,
        "pause_before": None,
        "pause_after": None,
        "emphasis_metadata": None,
        "delivery_instructions": None,
    }]


def test_automatic_mode_uses_provider_metadata_but_ignores_rewritten_text(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
):
    captured: dict = {}

    def fake_process(self, chunk, memory):
        captured["provider"] = self.options.provider
        captured["model"] = self.options.model
        captured["system_prompt"] = self.options.system_prompt
        captured["payload"] = json.loads(chunk["text"])
        return {
            "directions": [
                {
                    "segment_id": "scene_A",
                    "text": "THIS REWRITE MUST BE IGNORED",
                    "preset_id": "cinematic",
                    "emotion": "tension",
                    "intensity": 91,
                    "rate": "+12%",
                    "pitch": "-1Hz",
                    "volume": "-10%",
                    "pause_before_ms": 100,
                    "pause_after_ms": 350,
                    "emphasis_metadata": {"words": ["الوَقْتَ"], "level": "strong"},
                    "delivery_instructions": "Build pressure progressively.",
                },
                {
                    "segment_id": "scene_B",
                    "text": "ANOTHER REWRITE MUST BE IGNORED",
                    "preset_id": "shock",
                    "emotion": "shock",
                    "intensity": 80,
                    "rate": "-5%",
                    "pitch": "+0Hz",
                    "volume": "-12%",
                    "pause_before_ms": 200,
                    "pause_after_ms": 400,
                    "emphasis_metadata": {"words": [], "level": "none"},
                    "delivery_instructions": "Let the reveal land.",
                },
            ]
        }

    monkeypatch.setattr(ProviderAdapter, "process", fake_process)
    result = execute(
        {
            "direction_mode": "automatic",
            "input_path": "narration.narration",
            "provider": "openai",
            "credential_id": 7,
            "model": "gpt-4.1-mini",
            "target_language": "ar",
            "target_tts_provider": "elevenlabs",
            "custom_direction_instructions": "Prefer restrained intensity.",
            "custom_system_prompt": "Keep delivery restrained and precise.",
            "custom_few_shot_examples": [{"emotion": "mystery", "rate": "-5%"}],
            "narration_style": "thriller",
            "dynamic_pitch": False,
            "preserve_segment_timing": True,
            "scene_context_path": "context.scene",
            "scene_metadata_path": "context.metadata",
            "previous_narration_context_path": "context.previous",
        },
        {
            "narration": timed_input(),
            "context": {
                "scene": "A dangerous confrontation.",
                "metadata": {"genre": "thriller"},
                "previous": {"emotion": "suspense"},
            },
        },
        tmp_path,
    )
    assert captured["provider"] == "openai"
    assert captured["model"] == "gpt-4.1-mini"
    assert "Keep delivery restrained and precise." in captured["system_prompt"]
    assert captured["payload"]["segments"][0]["text"] == ARABIC
    assert captured["payload"]["scene_context"] == "A dangerous confrontation."
    assert captured["payload"]["scene_metadata"] == {"genre": "thriller"}
    assert captured["payload"]["previous_narration_context"] == {"emotion": "suspense"}
    assert captured["payload"]["narration_style"] == "thriller"
    assert captured["payload"]["few_shot_examples"] == [{"emotion": "mystery", "rate": "-5%"}]
    assert captured["payload"]["dynamic_controls"]["pitch"] is False
    assert captured["payload"]["dynamic_controls"]["preserve_segment_timing"] is True
    assert {preset["id"] for preset in captured["payload"]["enabled_presets"]} >= {
        "neutral", "cinematic", "opening_hook", "action",
    }
    assert result["directed_narration"][0]["text"] == ARABIC
    assert result["directed_narration"][0]["preset_id"] == "cinematic"
    assert result["directed_narration"][0]["emotion"] == "tension"
    assert result["directed_narration"][1]["segment_id"] == "scene_B"
    assert set(result["directed_narration"][0]["tts_parameters"]) == {"rate"}
    assert result["directed_narration"][0]["unsupported_tts_controls"] == [
        "emphasis", "pause", "pitch", "volume",
    ]
    assert result["provider"] == "openai"


def test_input_segment_manual_metadata_can_override_global_defaults(tmp_path: Path):
    source = timed_input()
    source["narration"][0].update({
        "emotion": "calm",
        "emotional_intensity": 20,
        "speaking_rate": 0.8,
        "delivery_instructions": "Speak softly.",
    })
    result = execute(
        {
            "direction_mode": "manual",
            "input_path": "narration.narration",
            "manual_emotion": "action",
        },
        {"narration": source},
        tmp_path,
    )
    first = result["directed_narration"][0]
    assert first["emotion"] == "calm"
    assert first["emotional_intensity"] == 20
    assert first["speaking_rate"] == 0.8
    assert first["delivery_instructions"] == "Speak softly."


def test_invalid_ai_response_uses_safe_fallback_and_duplicate_input_ids_are_rejected(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
):
    duplicate = timed_input()
    duplicate["narration"][1]["id"] = "scene_A"
    with pytest.raises(ValueError, match="Duplicate narration segment ID"):
        _normalize_segments(duplicate)

    monkeypatch.setattr(ProviderAdapter, "process", lambda *_: {"directions": []})
    result = execute(
        {
            "direction_mode": "automatic",
            "input_path": "narration.narration",
            "provider": "gemini",
            "credential_id": 3,
            "model": "gemini-2.5-flash",
        },
        {"narration": timed_input()},
        tmp_path,
    )
    assert result["fallback_segment_count"] == 2
    assert result["validation_warnings"]
    assert all(item["fallback_used"] for item in result["directed_narration"])


def test_cancellation_stops_before_provider_call(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
):
    called = False

    def fake_process(*_):
        nonlocal called
        called = True
        return {}

    monkeypatch.setattr(ProviderAdapter, "process", fake_process)
    with pytest.raises(RuntimeError, match="cancelled"):
        execute(
            {
                "direction_mode": "automatic",
                "input_path": "narration.narration",
            },
            {"narration": timed_input()},
            tmp_path,
            _cancelled_callback=lambda: True,
        )
    assert called is False


def test_transient_provider_error_remains_retryable_by_workflow_engine(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
):
    def fail_transiently(*_):
        raise RuntimeError("HTTP 503 temporarily unavailable")

    monkeypatch.setattr(ProviderAdapter, "process", fail_transiently)
    with pytest.raises(RuntimeError) as captured:
        execute(
            {
                "direction_mode": "automatic",
                "input_path": "narration.narration",
                "provider": "gemini",
                "credential_id": 3,
                "model": "gemini-2.5-flash",
            },
            {"narration": timed_input()},
            tmp_path,
        )
    assert is_transient_service_error(captured.value) is True


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (lambda rows: rows[0].update(segment_id="unknown"), "invalid or duplicate"),
        (lambda rows: rows[1].update(segment_id="scene_A"), "invalid or duplicate"),
        (lambda rows: rows[0].update(emotion="melodrama"), "unsupported emotion"),
        (lambda rows: rows[0].update(preset_id="disabled_or_unknown"), "invalid or disabled preset"),
        (lambda rows: rows[0].update(rate="fast"), "rate is malformed"),
        (lambda rows: rows[0].pop("volume"), "missing required field: volume"),
    ],
)
def test_strict_ai_output_validation_rejects_invalid_metadata(mutation, message):
    segments = _normalize_segments(timed_input())
    rows = [strict_direction(item["segment_id"], item["text"]) for item in segments]
    mutation(rows)
    ranges = _safe_ranges({})
    with pytest.raises(VoiceDirectionValidationError, match=message):
        _automatic_directions(
            {"directions": rows}, segments, ranges,
            _resolve_presets({}, ranges), "auto", {},
        )


def test_ai_parameters_are_clamped_to_configured_safe_ranges():
    segments = _normalize_segments({"narration": timed_input()["narration"][:1]})
    row = strict_direction(
        "scene_A", ARABIC, intensity=999, rate="+999%", pitch="-999Hz",
        volume="+999%", pause_before_ms=99999, pause_after_ms=99999,
    )
    ranges = _safe_ranges({})
    direction = _automatic_directions(
        {"directions": [row]}, segments, ranges,
        _resolve_presets({}, ranges), "auto", {
            "max_preset_rate_adjustment": 30,
            "max_preset_pitch_adjustment": 20,
            "max_preset_volume_adjustment": 30,
            "emotional_intensity": 100,
        },
    )["scene_A"]
    assert direction["emotional_intensity"] == 100
    assert direction["rate"] == "+30%"
    assert direction["pitch_directive"] == "-12Hz"
    assert direction["volume_directive"] == "+20%"
    assert direction["pause_before_ms"] == 3000
    assert direction["pause_after_ms"] == 450


def test_built_in_voice_presets_match_initial_experimental_values():
    values = {
        item["id"]: (item["rate"], item["pitch"], item["volume"], item["pause_after_ms"])
        for item in BUILT_IN_PRESETS
    }
    assert values["neutral"] == (0, 0, 0, 200)
    assert values["cinematic"] == (5, -2, 3, 250)
    assert values["opening_hook"] == (12, 4, 8, 350)
    assert values["action"] == (20, 5, 10, 100)
    assert values["horror"] == (-8, -10, 0, 700)
    assert values["resolution"] == (-5, -3, 0, 500)


def test_custom_presets_provider_overrides_and_intensity_interpolation():
    ranges = _safe_ranges({})
    presets = _resolve_presets({"voice_presets": [
        {
            "id": "whispered_reveal", "name": "Whispered Reveal",
            "emotion": "mystery", "rate": -12, "pitch": -9,
            "volume": -6, "pause_after_ms": 800, "enabled": True,
            "provider_overrides": {
                "edge-tts": {"rate": -10, "pitch": -8, "volume": -4, "pause_after_ms": 650}
            },
        },
        {"id": "neutral", "enabled": False},
    ]}, ranges)
    assert presets["neutral"]["enabled"] is True
    segments = _normalize_segments({"narration": [{"segment_id": "one", "text": "A secret appears."}]})
    row = strict_direction(
        "one", "A secret appears.", preset_id="whispered_reveal",
        emotion="mystery", intensity=50, rate="-10%", pitch="-8Hz",
        volume="-4%", pause_after_ms=650,
    )
    direction = _automatic_directions(
        {"directions": [row]}, segments, ranges, presets, "edge-tts",
        {"emotional_intensity": 100},
    )["one"]
    assert direction["preset_id"] == "whispered_reveal"
    assert direction["rate"] == "-5%"
    assert direction["pitch_directive"] == "-4Hz"
    assert direction["volume_directive"] == "-2%"
    assert direction["pause_after_ms"] == 425


def test_duplicate_preset_ids_are_rejected():
    with pytest.raises(ValueError, match="Duplicate voice preset ID"):
        _resolve_presets({"voice_presets": [
            {"id": "custom", "name": "One"},
            {"id": "custom", "name": "Two"},
        ]}, _safe_ranges({}))


def test_intensity_dynamic_controls_segment_overrides_and_capability_toggle():
    ranges = _safe_ranges({})
    presets = _resolve_presets({}, ranges)
    segments = _normalize_segments({"narration": [{"segment_id": "one", "text": "Run now!"}]})
    row = strict_direction(
        "one", "Run now!", preset_id="action", emotion="action", intensity=100,
        rate="+35%", pitch="+12Hz", volume="+20%",
        pause_before_ms=900, pause_after_ms=900,
    )
    settings = {
        "emotional_intensity": 50,
        "dynamic_rate": False, "dynamic_pitch": False, "dynamic_volume": False,
        "intelligent_pauses": False,
    }
    direction = _automatic_directions(
        {"directions": [row]}, segments, ranges, presets, "elevenlabs", settings,
    )["one"]
    assert direction["emotional_intensity"] == 50
    assert direction["rate"] == "+10%"
    assert direction["pitch_directive"] == "+2.5Hz"
    assert direction["volume_directive"] == "+5%"
    assert direction["pause_before_ms"] == 0
    assert direction["pause_after_ms"] == 150

    overridden = _apply_segment_overrides(
        {"one": direction}, segments,
        {"segment_direction_overrides": {"one": {
            "emotion": "urgency", "intensity": 77, "rate_percent": 9,
            "pitch": 2, "volume_adjustment": 4,
            "pause_before_ms": 50, "pause_after_ms": 120,
        }}}, ranges, presets,
    )["one"]
    assert overridden["validation_status"] == "overridden"
    assert overridden["emotion"] == "urgency"
    assert overridden["rate"] == "+9%"

    profile = _tts_capability_profile("elevenlabs")
    enforced, unsupported = _tts_parameters(overridden, profile, True)
    unfiltered, no_unsupported = _tts_parameters(overridden, profile, False)
    assert set(enforced) == {"rate"}
    assert "pitch" in unsupported
    assert set(unfiltered) == {
        "rate", "pitch", "volume", "pause_before_ms",
        "pause_after_ms", "emphasis_metadata",
    }
    assert no_unsupported == []


def test_disabled_presets_are_excluded_and_neutral_remains_reliable(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
):
    captured: dict = {}

    def invalid_response(self, chunk, memory):
        captured.update(json.loads(chunk["text"]))
        return {"directions": []}

    monkeypatch.setattr(ProviderAdapter, "process", invalid_response)
    disabled = [{"id": item["id"], "enabled": False} for item in BUILT_IN_PRESETS]
    result = execute(
        {
            "direction_mode": "automatic", "input_path": "narration.narration",
            "credential_id": 1, "model": "gemini-2.5-flash",
            "voice_presets": disabled,
        },
        {"narration": timed_input()},
        tmp_path,
    )
    assert [preset["id"] for preset in captured["enabled_presets"]] == ["neutral"]
    assert result["fallback_segment_count"] == 2
    assert all(item["preset_id"] == "neutral" for item in result["directed_narration"])


def test_large_input_is_batched_with_context_and_order_preserved(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
):
    calls: list[dict] = []

    def fake_process(self, chunk, memory):
        payload = json.loads(chunk["text"])
        calls.append(payload)
        return {
            "directions": [
                strict_direction(segment["segment_id"], segment["text"])
                for segment in payload["segments"]
            ]
        }

    monkeypatch.setattr(ProviderAdapter, "process", fake_process)
    narration = {
        "narration": [
            {"segment_id": f"segment_{index}", "text": f"Scene {index}."}
            for index in range(5)
        ]
    }
    result = execute(
        {
            "direction_mode": "automatic", "input_path": "source.narration",
            "credential_id": 1, "model": "gemini-2.5-flash", "analysis_batch_size": 2,
        },
        {"source": narration},
        tmp_path,
    )
    assert len(calls) == 3
    assert calls[0]["previous_direction"] is None
    assert calls[1]["previous_direction"]["emotion"] == "neutral"
    assert result["analysis_batches"] == 3
    assert result["segment_ids"] == [f"segment_{index}" for index in range(5)]


def test_hybrid_mode_executes_ai_and_applies_user_segment_override(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
):
    captured: dict = {}

    def fake_process(self, chunk, memory):
        payload = json.loads(chunk["text"])
        captured.update(payload)
        return {"directions": [
            strict_direction(item["segment_id"], item["text"])
            for item in payload["segments"]
        ]}

    monkeypatch.setattr(ProviderAdapter, "process", fake_process)
    result = execute(
        {
            "direction_mode": "hybrid", "input_path": "narration.narration",
            "credential_id": 1, "model": "gemini-2.5-flash",
            "segment_direction_overrides": {
                "scene_A": {"emotion": "dramatic", "intensity": 72}
            },
        },
        {"narration": timed_input()},
        tmp_path,
    )
    assert captured["direction_mode"] == "hybrid"
    assert result["mode"] == "hybrid"
    assert result["directed_narration"][0]["emotion"] == "dramatic"
    assert result["directed_narration"][0]["validation_status"] == "overridden"


def test_transition_smoothing_limits_abrupt_voice_parameter_changes(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
):
    def fake_process(self, chunk, memory):
        payload = json.loads(chunk["text"])
        first, second = payload["segments"]
        return {"directions": [
            strict_direction(first["segment_id"], first["text"], intensity=10, rate="-30%", pitch="-12Hz", volume="-20%"),
            strict_direction(second["segment_id"], second["text"], preset_id="climax", emotion="climax", intensity=100, rate="+35%", pitch="+12Hz", volume="+20%"),
        ]}

    monkeypatch.setattr(ProviderAdapter, "process", fake_process)
    result = execute(
        {
            "direction_mode": "automatic", "input_path": "narration.narration",
            "credential_id": 1, "model": "gemini-2.5-flash",
            "max_intensity_step": 20, "max_rate_step": 10,
            "max_pitch_step": 4, "max_volume_step": 5,
        },
        {"narration": timed_input()},
        tmp_path,
    )
    first, second = result["directed_narration"]
    assert second["emotional_intensity"] - first["emotional_intensity"] == 20
    assert second["rate_percent"] - first["rate_percent"] == 10
    assert second["pitch"] - first["pitch"] == 4
    assert second["volume_adjustment"] - first["volume_adjustment"] == 5


def test_registry_exposes_independent_non_audio_node():
    definition = discovered()["ai.voice_director"]
    metadata = definition.metadata()
    assert metadata["label"] == "AI Voice Director"
    assert metadata["group"] == "AI / Audio"
    assert metadata["input_types"] == ["text", "json"]
    assert metadata["output_types"] == ["json"]
    assert metadata["credentials"] == ["gemini", "openai"]
    assert metadata["settings"]["execution_mode"] == "once"
    assert metadata["settings"]["direction_mode"] == "automatic"
    assert set(EMOTIONS) == {
        "neutral", "calm", "curious", "mystery", "suspense", "fear",
        "horror", "shock", "surprise", "excitement", "action", "urgency",
        "anger", "sadness", "emotional", "dramatic", "relief", "hope",
        "happiness", "tension", "betrayal", "climax", "resolution",
    }


def test_engine_fingerprint_cache_reuses_manual_direction(tmp_path: Path):
    nodes = [
        {
            "id": "form",
            "type": "core.form_trigger",
            "depends_on": [],
            "when": "always",
            "retry_limit": 0,
            "cache": True,
            "settings": {
                "form_title": "Narration",
                "enabled": True,
                "test_mode": True,
                "fields": [{
                    "name": "narration", "label": "Narration",
                    "type": "textarea", "required": True, "default": "",
                }],
                "test_values": {"narration": ARABIC},
            },
        },
        {
            **node({
                "direction_mode": "manual",
                "input_path": "form.data.narration",
                "manual_emotion": "dramatic",
                "manual_preset_id": "custom_cache_preset",
                "voice_presets": [{
                    "id": "custom_cache_preset", "name": "Cache Preset",
                    "emotion": "dramatic", "rate": 4, "pitch": -1,
                    "volume": 2, "pause_after_ms": 300,
                }],
            }),
            "id": "director",
            "depends_on": ["form"],
        },
    ]
    workspace = tmp_path / "cache_run"
    first = run_graph(nodes, None, workspace, lambda *_: None)
    second = run_graph(nodes, None, workspace, lambda *_: None)
    assert first["status"] == "completed"
    assert second["status"] == "completed"
    assert second["nodes"]["director"]["cached"] is True
    artifact = json.loads((workspace / "director.json").read_text(encoding="utf-8"))
    assert artifact["directed_narration"][0]["text"] == ARABIC
    assert artifact["directed_narration"][0]["preset_id"] == "custom_cache_preset"
