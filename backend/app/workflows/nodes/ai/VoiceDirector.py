"""Provider-independent cinematic voice-direction metadata for narration."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

from app.services.context.ProviderAdapter import (
    ProviderAdapter,
    ProviderAdapterOptions,
)
from app.workflows.engine.InputResolver import resolve_input_path
from app.workflows.engine.Node import Node


EMOTIONS = (
    "neutral", "calm", "curious", "mystery", "suspense", "fear",
    "horror", "shock", "surprise", "excitement", "action", "urgency",
    "anger", "sadness", "emotional", "dramatic", "relief", "hope",
    "happiness", "tension", "betrayal", "climax", "resolution",
)

SYSTEM_PROMPT = """You are a professional cinematic voice director specializing in movie recap narration.

Your mission is to determine how a professional voice actor should deliver each narration segment.

Do not rewrite, translate, summarize, or modify the original narration.

Analyze the narrative context and determine the appropriate emotion, emotional intensity, speaking rate, pitch, volume, pauses, emphasis, and delivery rhythm.

Make action scenes energetic, mystery scenes intriguing, suspense scenes tense, emotional scenes expressive, and normal storytelling natural.

Avoid constant excitement, excessive pitch variation, unnatural speed, unnecessary pauses, and artificial emotions.

Respect the original segment identifiers, timestamps, target duration, and Arabic diacritics.

When context is insufficient, prefer neutral cinematic delivery.

Return strictly valid structured JSON.

Hard constraints:
- Never rewrite, paraphrase, translate, correct, shorten, or expand narration.
- Never remove or alter Arabic diacritics.
- Never invent segment IDs or timestamps.
- Never generate audio, SSML, phonemes, or provider-specific commands.
- Return exactly one direction for every supplied segment ID. Keep the exact original text in the text field; it is verified separately and never trusted as output narration.
- Use only these emotions: neutral, calm, curious, mystery, suspense, fear, horror, shock, surprise, excitement, action, urgency, anger, sadness, emotional, dramatic, relief, hope, happiness, tension, betrayal, climax, resolution.

Return valid JSON only in this shape:
{"directions":[{"segment_id":"exact supplied ID","text":"exact original text","preset_id":"neutral","emotion":"neutral","intensity":50,"rate":"+0%","pitch":"+0Hz","volume":"+0%","pause_before_ms":0,"pause_after_ms":200,"emphasis_metadata":{"words":[],"level":"none"},"delivery_instructions":"Concise performance direction."}]}

Choose preset_id only from enabled_presets. Use its effective provider values as the starting point, then make restrained scene-specific adjustments within safe_ranges. rate, pitch, and volume must use the exact signed string units shown. Pauses are integer milliseconds. Base every choice only on the supplied narration and scene context. Respect the supplied safe ranges and target TTS capability profile."""


class VoiceDirectionValidationError(ValueError):
    """The provider responded, but its direction metadata is unsafe."""


BUILT_IN_PRESETS: tuple[dict[str, Any], ...] = (
    {"id": "neutral", "name": "Neutral", "emotion": "neutral", "rate": 0, "pitch": 0, "volume": 0, "pause_after_ms": 200},
    {"id": "cinematic", "name": "Cinematic", "emotion": "dramatic", "rate": 5, "pitch": -2, "volume": 3, "pause_after_ms": 250},
    {"id": "opening_hook", "name": "Opening Hook", "emotion": "excitement", "rate": 12, "pitch": 4, "volume": 8, "pause_after_ms": 350},
    {"id": "mystery", "name": "Mystery", "emotion": "mystery", "rate": -8, "pitch": -6, "volume": -3, "pause_after_ms": 450},
    {"id": "suspense", "name": "Suspense", "emotion": "suspense", "rate": -10, "pitch": -8, "volume": 0, "pause_after_ms": 500},
    {"id": "action", "name": "Action", "emotion": "action", "rate": 20, "pitch": 5, "volume": 10, "pause_after_ms": 100},
    {"id": "urgency", "name": "Urgency", "emotion": "urgency", "rate": 18, "pitch": 3, "volume": 8, "pause_after_ms": 100},
    {"id": "surprise", "name": "Surprise", "emotion": "surprise", "rate": 8, "pitch": 7, "volume": 8, "pause_after_ms": 400},
    {"id": "shock", "name": "Shock", "emotion": "shock", "rate": 12, "pitch": 6, "volume": 8, "pause_after_ms": 350},
    {"id": "horror", "name": "Horror", "emotion": "horror", "rate": -8, "pitch": -10, "volume": 0, "pause_after_ms": 700},
    {"id": "sadness", "name": "Sadness", "emotion": "sadness", "rate": -15, "pitch": -5, "volume": -5, "pause_after_ms": 600},
    {"id": "emotional", "name": "Emotional", "emotion": "emotional", "rate": -8, "pitch": -3, "volume": 0, "pause_after_ms": 500},
    {"id": "anger", "name": "Anger", "emotion": "anger", "rate": 8, "pitch": 2, "volume": 8, "pause_after_ms": 200},
    {"id": "betrayal", "name": "Betrayal", "emotion": "betrayal", "rate": -5, "pitch": -5, "volume": 2, "pause_after_ms": 450},
    {"id": "climax", "name": "Climax", "emotion": "climax", "rate": 15, "pitch": 5, "volume": 10, "pause_after_ms": 250},
    {"id": "relief", "name": "Relief", "emotion": "relief", "rate": -5, "pitch": 0, "volume": -2, "pause_after_ms": 400},
    {"id": "resolution", "name": "Resolution", "emotion": "resolution", "rate": -5, "pitch": -3, "volume": 0, "pause_after_ms": 500},
)

_PRESET_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")

_DIRECTION_PATTERN = re.compile(r"^([+-]?\d+(?:\.\d+)?)(%|Hz)$")

_TTS_CAPABILITIES = {
    "edge-tts": {"rate": True, "pitch": True, "volume": True, "pause": False, "emphasis": False},
    "azure": {"rate": True, "pitch": True, "volume": True, "pause": True, "emphasis": True},
    "google": {"rate": True, "pitch": True, "volume": True, "pause": False, "emphasis": False},
    "google-cloud": {"rate": True, "pitch": True, "volume": True, "pause": False, "emphasis": False},
    "amazon-polly": {"rate": True, "pitch": True, "volume": True, "pause": True, "emphasis": True},
    "elevenlabs": {"rate": True, "pitch": False, "volume": False, "pause": False, "emphasis": False},
    "openai": {"rate": True, "pitch": False, "volume": False, "pause": False, "emphasis": False},
}


def _finite_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _bounded_number(value: Any, default: float, minimum: float, maximum: float) -> float:
    number = _finite_number(value)
    if number is None:
        return default
    return round(max(minimum, min(maximum, number)), 3)


def _segment_id(value: dict[str, Any], fallback: str, inherited: str | None) -> str:
    for key in ("segment_id", "id", "instance_id", "group_id", "clip_id"):
        candidate = value.get(key)
        if isinstance(candidate, (str, int)) and str(candidate).strip():
            return str(candidate).strip()[:160]
    return inherited or fallback


def _segment_text(value: dict[str, Any]) -> str | None:
    for key in ("text", "original_text", "narration_text", "script", "voiceover"):
        candidate = value.get(key)
        if isinstance(candidate, str) and candidate.strip():
            return candidate
    return None


def _collect_segments(value: Any, inherited_id: str | None = None) -> list[dict[str, Any]]:
    if isinstance(value, str):
        return [{"segment_id": inherited_id or "segment_0001", "text": value}]
    if isinstance(value, list):
        output: list[dict[str, Any]] = []
        for index, item in enumerate(value):
            fallback = (
                f"{inherited_id}_{index + 1:04d}"
                if inherited_id and len(value) > 1
                else inherited_id or f"segment_{index + 1:04d}"
            )
            if isinstance(item, str):
                output.append({"segment_id": fallback, "text": item})
            else:
                output.extend(_collect_segments(item, fallback))
        return output
    if not isinstance(value, dict):
        return []

    wrapper_id = _segment_id(value, inherited_id or "", inherited_id) or inherited_id
    for key in (
        "data", "directed_narration", "narration", "narrations", "segments",
        "items", "parts", "results", "json",
    ):
        candidate = value.get(key)
        if isinstance(candidate, (dict, list)):
            nested = _collect_segments(candidate, wrapper_id)
            if nested:
                return nested

    text = _segment_text(value)
    if text is not None:
        identifier = _segment_id(value, inherited_id or "segment_0001", inherited_id)
        return [{
            "segment_id": identifier,
            "text": text,
            "start": value.get("start"),
            "end": value.get("end"),
            "target_duration": value.get("target_duration", value.get("duration")),
            "scene_context": value.get("scene_context", value.get("context")),
            "scene_metadata": value.get("scene_metadata", value.get("metadata")),
            "emotion": value.get("emotion"),
            "emotional_intensity": value.get("emotional_intensity"),
            "speaking_rate": value.get("speaking_rate"),
            "pitch": value.get("pitch"),
            "volume": value.get("volume"),
            "pause_before": value.get("pause_before"),
            "pause_after": value.get("pause_after"),
            "emphasis_metadata": value.get("emphasis_metadata", value.get("emphasis")),
            "delivery_instructions": value.get("delivery_instructions"),
        }]

    return []


def _normalize_segments(value: Any) -> list[dict[str, Any]]:
    raw = _collect_segments(value)
    if not raw:
        raise ValueError("Voice Director input contains no narration text")
    if len(raw) > 500:
        raise ValueError("Voice Director supports at most 500 segments per execution")

    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, row in enumerate(raw):
        text = row.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"Narration segment {index + 1} has no text")
        identifier = str(row.get("segment_id") or f"segment_{index + 1:04d}")
        if identifier in seen:
            raise ValueError(f"Duplicate narration segment ID: {identifier}")
        seen.add(identifier)

        start = _finite_number(row.get("start"))
        end = _finite_number(row.get("end"))
        if (start is None) != (end is None):
            raise ValueError(f"Segment {identifier} must provide both start and end")
        if start is not None and (start < 0 or end is None or end <= start):
            raise ValueError(f"Segment {identifier} has invalid timestamps")

        duration = (end - start) if start is not None and end is not None else _finite_number(row.get("target_duration"))
        if duration is not None and duration <= 0:
            raise ValueError(f"Segment {identifier} has invalid target duration")

        result.append({
            **row,
            "segment_id": identifier,
            "text": text,
            "start": row.get("start") if start is not None else None,
            "end": row.get("end") if end is not None else None,
            "target_duration": round(duration, 3) if duration is not None else None,
        })
    return result


def _selected(outputs: dict[str, Any], path: str, label: str) -> Any:
    if path:
        try:
            return resolve_input_path(outputs, path)
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise ValueError(f"{label} path could not be resolved: {path}") from exc
    return None


def _bounded_context(value: Any, limit: int = 12000) -> Any:
    if value is None:
        return None
    try:
        encoded = json.dumps(value, ensure_ascii=False, allow_nan=False, default=str)
    except (TypeError, ValueError):
        return str(value)[:limit]
    if len(encoded) <= limit:
        return value
    return {"truncated": True, "preview": encoded[:limit]}


def _manual_direction(
    settings: dict[str, Any],
    segment: dict[str, Any],
    ranges: dict[str, float],
    presets: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    def chosen(segment_key: str, setting_key: str) -> Any:
        value = segment.get(segment_key)
        return settings.get(setting_key) if value is None else value

    emotion = str(segment.get("emotion") or settings.get("manual_emotion") or "neutral").lower()
    if emotion not in EMOTIONS:
        emotion = "neutral"
    emphasis = segment.get("emphasis_metadata")
    if not isinstance(emphasis, (dict, list)):
        emphasis = settings.get("manual_emphasis_metadata")
    if not isinstance(emphasis, (dict, list)):
        emphasis = {"words": [], "level": "none"}
    delivery_parts = [
        str(segment.get("delivery_instructions") or settings.get("manual_delivery_instructions") or "").strip(),
        str(settings.get("custom_direction_instructions") or "").strip(),
    ]
    delivery = "\n".join(dict.fromkeys(part for part in delivery_parts if part))[:2000]
    preset_id = str(segment.get("preset_id") or settings.get("manual_preset_id") or "neutral").lower()
    preset = presets.get(preset_id)
    if not preset or preset.get("enabled") is False:
        preset_id = "neutral"
        preset = presets["neutral"]
    rate_percent = (
        _bounded_number(chosen("speaking_rate", "manual_speaking_rate"), 1.0, 0.5, 2.0) - 1
    ) * 100
    volume_percent = _bounded_number(
        chosen("volume", "manual_volume"), 100, 0, 200
    ) - 100
    return _direction_from_values(
        preset_id=preset_id,
        preset_name=str(preset["name"]),
        emotion=emotion,
        intensity=int(_bounded_number(
            chosen("emotional_intensity", "manual_emotional_intensity"), 50, 0, 100,
        )),
        rate_percent=max(ranges["rate_min"], min(ranges["rate_max"], rate_percent)),
        pitch_hz=max(ranges["pitch_min"], min(
            ranges["pitch_max"],
            _bounded_number(chosen("pitch", "manual_pitch"), 0, -100, 100),
        )),
        volume_percent=max(ranges["volume_min"], min(ranges["volume_max"], volume_percent)),
        pause_before_ms=int(min(
            ranges["pause_max"],
            _bounded_number(chosen("pause_before", "manual_pause_before"), 0, 0, 10) * 1000,
        )),
        pause_after_ms=int(min(
            ranges["pause_max"],
            _bounded_number(chosen("pause_after", "manual_pause_after"), 0, 0, 10) * 1000,
        )),
        emphasis=emphasis,
        delivery=delivery,
    )


def _safe_ranges(settings: dict[str, Any]) -> dict[str, float]:
    rate_variation = _finite_number(settings.get("max_rate_variation"))
    pitch_variation = _finite_number(settings.get("max_pitch_variation"))
    volume_variation = _finite_number(settings.get("max_volume_variation"))
    pause_duration = _finite_number(settings.get("max_pause_duration_ms"))
    ranges = {
        "rate_min": -_bounded_number(rate_variation, 30, 0, 80) if rate_variation is not None else _bounded_number(settings.get("min_rate_percent"), -30, -80, 0),
        "rate_max": _bounded_number(rate_variation, 35, 0, 100) if rate_variation is not None else _bounded_number(settings.get("max_rate_percent"), 35, 0, 100),
        "pitch_min": -_bounded_number(pitch_variation, 12, 0, 100) if pitch_variation is not None else _bounded_number(settings.get("min_pitch_hz"), -12, -100, 0),
        "pitch_max": _bounded_number(pitch_variation, 12, 0, 100) if pitch_variation is not None else _bounded_number(settings.get("max_pitch_hz"), 12, 0, 100),
        "volume_min": -_bounded_number(volume_variation, 20, 0, 100) if volume_variation is not None else _bounded_number(settings.get("min_volume_percent"), -20, -100, 0),
        "volume_max": _bounded_number(volume_variation, 20, 0, 100) if volume_variation is not None else _bounded_number(settings.get("max_volume_percent"), 20, 0, 100),
        "pause_max": _bounded_number(pause_duration, 3000, 0, 10000) if pause_duration is not None else _bounded_number(settings.get("max_pause_ms"), 3000, 0, 10000),
    }
    for lower, upper, label in (
        ("rate_min", "rate_max", "rate"),
        ("pitch_min", "pitch_max", "pitch"),
        ("volume_min", "volume_max", "volume"),
    ):
        if ranges[lower] >= ranges[upper]:
            raise ValueError(f"Voice Director {label} safe range is invalid")
    return ranges


def _normalize_provider_key(provider: str) -> str:
    normalized = provider.strip().lower().replace("_", "-")
    return {
        "edge": "edge-tts", "microsoft-edge": "edge-tts",
        "azure-tts": "azure", "google-tts": "google-cloud",
        "polly": "amazon-polly", "openai-tts": "openai",
    }.get(normalized, normalized or "auto")


def _resolve_presets(
    settings: dict[str, Any],
    ranges: dict[str, float],
) -> dict[str, dict[str, Any]]:
    presets = {
        item["id"]: {
            **item,
            "built_in": True,
            "enabled": True,
            "provider_overrides": {},
        }
        for item in BUILT_IN_PRESETS
    }
    configured = settings.get("voice_presets", [])
    if configured is None:
        configured = []
    if not isinstance(configured, list):
        raise ValueError("Voice presets must be a JSON array")
    if len(configured) > 100:
        raise ValueError("Voice presets are limited to 100 entries")

    configured_seen: set[str] = set()
    for index, raw in enumerate(configured):
        if not isinstance(raw, dict):
            raise ValueError(f"Voice preset {index + 1} must be an object")
        identifier = str(raw.get("id") or "").strip().lower()
        if not _PRESET_ID_PATTERN.fullmatch(identifier):
            raise ValueError(f"Voice preset {index + 1} has an invalid ID")
        if identifier in configured_seen:
            raise ValueError(f"Duplicate voice preset ID: {identifier}")
        configured_seen.add(identifier)
        base = presets.get(identifier)
        emotion = str(raw.get("emotion") or (base or {}).get("emotion") or "neutral").lower()
        if emotion not in EMOTIONS:
            raise ValueError(f"Voice preset {identifier} has an invalid emotion")
        name = str(raw.get("name") or (base or {}).get("name") or identifier).strip()[:80]
        if not name:
            raise ValueError(f"Voice preset {identifier} requires a name")
        overrides = raw.get("provider_overrides", (base or {}).get("provider_overrides", {}))
        if not isinstance(overrides, dict):
            raise ValueError(f"Voice preset {identifier} provider overrides must be an object")
        clean_overrides: dict[str, dict[str, float | int]] = {}
        for provider, values in list(overrides.items())[:20]:
            if not isinstance(values, dict):
                raise ValueError(f"Voice preset {identifier} has an invalid provider override")
            key = _normalize_provider_key(str(provider))
            clean_overrides[key] = {
                "rate": _bounded_number(values.get("rate"), raw.get("rate", 0), ranges["rate_min"], ranges["rate_max"]),
                "pitch": _bounded_number(values.get("pitch"), raw.get("pitch", 0), ranges["pitch_min"], ranges["pitch_max"]),
                "volume": _bounded_number(values.get("volume"), raw.get("volume", 0), ranges["volume_min"], ranges["volume_max"]),
                "pause_after_ms": int(_bounded_number(values.get("pause_after_ms"), raw.get("pause_after_ms", 200), 0, ranges["pause_max"])),
            }
        presets[identifier] = {
            "id": identifier,
            "name": name,
            "emotion": emotion,
            "rate": _bounded_number(raw.get("rate"), (base or {}).get("rate", 0), ranges["rate_min"], ranges["rate_max"]),
            "pitch": _bounded_number(raw.get("pitch"), (base or {}).get("pitch", 0), ranges["pitch_min"], ranges["pitch_max"]),
            "volume": _bounded_number(raw.get("volume"), (base or {}).get("volume", 0), ranges["volume_min"], ranges["volume_max"]),
            "pause_after_ms": int(_bounded_number(raw.get("pause_after_ms"), (base or {}).get("pause_after_ms", 200), 0, ranges["pause_max"])),
            "enabled": raw.get("enabled", (base or {}).get("enabled", True)) is not False,
            "built_in": base is not None,
            "provider_overrides": clean_overrides,
        }
    presets["neutral"]["enabled"] = True
    return presets


def _effective_preset(preset: dict[str, Any], provider: str) -> dict[str, Any]:
    override = preset.get("provider_overrides", {}).get(_normalize_provider_key(provider), {})
    return {**preset, **override}


def _preset_values(
    preset: dict[str, Any],
    neutral: dict[str, Any],
    provider: str,
    intensity: int,
) -> dict[str, float]:
    selected = _effective_preset(preset, provider)
    baseline = _effective_preset(neutral, provider)
    factor = max(0, min(100, intensity)) / 100
    return {
        key: float(baseline[key]) + (float(selected[key]) - float(baseline[key])) * factor
        for key in ("rate", "pitch", "volume", "pause_after_ms")
    }


def _signed(value: float, unit: str) -> str:
    number = float(round(value, 3))
    text = str(int(number)) if number.is_integer() else str(number).rstrip("0").rstrip(".")
    return f"{number:+g}{unit}" if "." not in text else f"{'+' if number >= 0 else ''}{text}{unit}"


def _direction_from_values(
    *,
    preset_id: str = "neutral",
    preset_name: str = "Neutral",
    emotion: str,
    intensity: int,
    rate_percent: float,
    pitch_hz: float,
    volume_percent: float,
    pause_before_ms: int,
    pause_after_ms: int,
    emphasis: dict | list,
    delivery: str,
    fallback_used: bool = False,
    fallback_reason: str | None = None,
) -> dict[str, Any]:
    result = {
        "preset_id": preset_id,
        "preset_name": preset_name,
        "emotion": emotion,
        "emotional_intensity": intensity,
        "intensity": intensity,
        "speaking_rate": round(1 + rate_percent / 100, 3),
        "rate_percent": round(rate_percent, 3),
        "rate": _signed(rate_percent, "%"),
        "pitch": round(pitch_hz, 3),
        "pitch_directive": _signed(pitch_hz, "Hz"),
        "volume": int(round(max(0, min(200, 100 + volume_percent)))),
        "volume_adjustment": round(volume_percent, 3),
        "volume_directive": _signed(volume_percent, "%"),
        "pause_before": round(pause_before_ms / 1000, 3),
        "pause_after": round(pause_after_ms / 1000, 3),
        "pause_before_ms": pause_before_ms,
        "pause_after_ms": pause_after_ms,
        "emphasis_metadata": emphasis,
        "delivery_instructions": delivery[:2000],
        "fallback_used": fallback_used,
        "validation_status": "fallback" if fallback_used else "valid",
        "validation_messages": [fallback_reason[:500]] if fallback_reason else [],
    }
    if fallback_reason:
        result["fallback_reason"] = fallback_reason[:500]
    return result


def _required(item: dict[str, Any], key: str) -> Any:
    if key not in item or item[key] is None:
        raise VoiceDirectionValidationError(f"AI direction is missing required field: {key}")
    return item[key]


def _parse_directive(
    item: dict[str, Any],
    key: str,
    unit: str,
    minimum: float,
    maximum: float,
) -> float:
    value = _required(item, key)
    if not isinstance(value, str):
        raise VoiceDirectionValidationError(f"AI direction {key} must be a {unit} string")
    match = _DIRECTION_PATTERN.fullmatch(value.strip())
    if not match or match.group(2) != unit:
        raise VoiceDirectionValidationError(f"AI direction {key} is malformed: {value}")
    number = float(match.group(1))
    if not math.isfinite(number):
        raise VoiceDirectionValidationError(f"AI direction {key} is not finite")
    return round(max(minimum, min(maximum, number)), 3)


def _parse_pause(item: dict[str, Any], key: str, maximum: float) -> int:
    value = _required(item, key)
    if type(value) is not int:
        raise VoiceDirectionValidationError(f"AI direction {key} must be integer milliseconds")
    return int(max(0, min(maximum, value)))


def _automatic_directions(
    response: dict[str, Any],
    segments: list[dict[str, Any]],
    ranges: dict[str, float],
    presets: dict[str, dict[str, Any]],
    target_tts_provider: str,
    settings: dict[str, Any],
) -> dict[str, dict[str, Any]]:
    raw = next((
        response.get(key)
        for key in ("directions", "directed_narration", "segments", "items")
        if isinstance(response.get(key), list)
    ), None)
    if not isinstance(raw, list):
        raise VoiceDirectionValidationError("AI Voice Director response has no directions array")
    if len(raw) != len(segments):
        raise VoiceDirectionValidationError("AI Voice Director must return one direction per segment")

    expected = {segment["segment_id"] for segment in segments}
    by_id = {segment["segment_id"]: segment for segment in segments}
    result: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise VoiceDirectionValidationError("AI Voice Director returned an invalid direction")
        identifier_value = _required(item, "segment_id")
        if not isinstance(identifier_value, (str, int)):
            raise VoiceDirectionValidationError("AI Voice Director returned a malformed segment ID")
        identifier = str(identifier_value)
        if identifier not in expected or identifier in result:
            raise VoiceDirectionValidationError(
                f"AI Voice Director returned an invalid or duplicate segment ID: {identifier}"
            )
        if not isinstance(_required(item, "text"), str):
            raise VoiceDirectionValidationError("AI direction text must be a string")
        emotion_value = _required(item, "emotion")
        if not isinstance(emotion_value, str):
            raise VoiceDirectionValidationError("AI direction emotion must be a string")
        emotion = emotion_value.lower().strip()
        if emotion not in EMOTIONS:
            raise VoiceDirectionValidationError(
                f"AI Voice Director returned unsupported emotion: {emotion}"
            )
        intensity = _required(item, "intensity")
        if type(intensity) is not int:
            raise VoiceDirectionValidationError("AI direction intensity must be an integer")
        intensity = int(max(0, min(100, intensity)))
        intensity = int(round(
            intensity * _bounded_number(settings.get("emotional_intensity"), 80, 0, 100) / 100
        ))
        preset_value = _required(item, "preset_id")
        if not isinstance(preset_value, str):
            raise VoiceDirectionValidationError("AI direction preset_id must be a string")
        preset_id = preset_value.strip().lower()
        preset = presets.get(preset_id)
        if not preset or preset.get("enabled") is False:
            raise VoiceDirectionValidationError(
                f"AI Voice Director selected an invalid or disabled preset: {preset_id}"
            )
        if settings.get("automatic_emotion_detection", True) is False:
            emotion = str(preset.get("emotion") or "neutral")
        neutral = presets["neutral"]
        interpolated = _preset_values(
            preset, neutral, target_tts_provider, intensity
        )
        selected = _effective_preset(preset, target_tts_provider)
        factor = intensity / 100
        requested_rate = _parse_directive(item, "rate", "%", ranges["rate_min"], ranges["rate_max"])
        requested_pitch = _parse_directive(item, "pitch", "Hz", ranges["pitch_min"], ranges["pitch_max"])
        requested_volume = _parse_directive(item, "volume", "%", ranges["volume_min"], ranges["volume_max"])
        rate_delta = _bounded_number(
            requested_rate - float(selected["rate"]), 0,
            -_bounded_number(settings.get("max_preset_rate_adjustment"), 8, 0, 30),
            _bounded_number(settings.get("max_preset_rate_adjustment"), 8, 0, 30),
        )
        pitch_delta = _bounded_number(
            requested_pitch - float(selected["pitch"]), 0,
            -_bounded_number(settings.get("max_preset_pitch_adjustment"), 4, 0, 20),
            _bounded_number(settings.get("max_preset_pitch_adjustment"), 4, 0, 20),
        )
        volume_delta = _bounded_number(
            requested_volume - float(selected["volume"]), 0,
            -_bounded_number(settings.get("max_preset_volume_adjustment"), 6, 0, 30),
            _bounded_number(settings.get("max_preset_volume_adjustment"), 6, 0, 30),
        )
        if settings.get("dynamic_rate", True) is False:
            rate_delta = 0
        if settings.get("dynamic_pitch", True) is False:
            pitch_delta = 0
        if settings.get("dynamic_volume", True) is False:
            volume_delta = 0
        rate = max(ranges["rate_min"], min(ranges["rate_max"], interpolated["rate"] + rate_delta * factor))
        pitch = max(ranges["pitch_min"], min(ranges["pitch_max"], interpolated["pitch"] + pitch_delta * factor))
        volume = max(ranges["volume_min"], min(ranges["volume_max"], interpolated["volume"] + volume_delta * factor))
        pause_before = _parse_pause(item, "pause_before_ms", ranges["pause_max"])
        requested_pause_after = _parse_pause(item, "pause_after_ms", ranges["pause_max"])
        pause_adjustment_limit = _bounded_number(
            settings.get("max_preset_pause_adjustment_ms"), 250, 0, 2000
        )
        pause_delta = max(
            -pause_adjustment_limit,
            min(pause_adjustment_limit, requested_pause_after - float(selected["pause_after_ms"])),
        )
        pause_after = int(max(0, min(
            ranges["pause_max"], interpolated["pause_after_ms"] + pause_delta * factor,
        )))
        if settings.get("intelligent_pauses", True) is False:
            pause_before = 0
            pause_after = int(max(0, min(ranges["pause_max"], interpolated["pause_after_ms"])))
        emphasis = item.get("emphasis_metadata", item.get("emphasis"))
        if not isinstance(emphasis, (dict, list)):
            emphasis = {"words": [], "level": "none"}
        elif isinstance(emphasis, dict) and isinstance(emphasis.get("words"), list):
            original = by_id[identifier]["text"]
            emphasis = {
                **emphasis,
                "words": [
                    word for word in emphasis["words"]
                    if isinstance(word, str) and word and word in original
                ][:50],
            }
        result[identifier] = _direction_from_values(
            preset_id=preset_id,
            preset_name=str(preset["name"]),
            emotion=emotion,
            intensity=intensity,
            rate_percent=rate,
            pitch_hz=pitch,
            volume_percent=volume,
            pause_before_ms=pause_before,
            pause_after_ms=pause_after,
            emphasis=emphasis,
            delivery=str(item.get("delivery_instructions") or f"Deliver with {emotion} cinematic control."),
        )
    if set(result) != expected:
        raise VoiceDirectionValidationError("AI Voice Director response omitted a segment")
    return result


def _infer_fallback_emotion(segment: dict[str, Any], context: dict[str, Any]) -> str:
    evidence = " ".join([
        str(segment.get("text") or ""),
        str(segment.get("scene_context") or ""),
        json.dumps(segment.get("scene_metadata"), ensure_ascii=False, default=str),
        json.dumps(context, ensure_ascii=False, default=str),
    ]).lower()
    rules = (
        ("resolution", ("resolution", "النهاية", "أخيرًا", "اخيرا", "تنتهي", "يعود السلام")),
        ("climax", ("climax", "المواجهة الأخيرة", "المواجهه الاخيره", "المعركة الأخيرة")),
        ("betrayal", ("betrayal", "betray", "خيانة", "خان", "وثق به")),
        ("shock", ("explosion", "انفجار", "وفجأة", "فجأة", "الصدمة")),
        ("action", ("chase", "fight", "attack", "يركض", "مطاردة", "يقاتل", "هجوم", "النجاة")),
        ("horror", ("horror", "مرعب", "رعب", "جثة", "دماء")),
        ("fear", ("fear", "خائف", "الخوف", "يرتجف")),
        ("sadness", ("sad", "dies", "death", "حزين", "يموت", "وفاة", "رحيله", "يبكي")),
        ("mystery", ("mystery", "unknown", "secret", "لغز", "مجهول", "سر", "لا يعرف")),
        ("suspense", ("suspense", "danger", "locked", "توتر", "خطر", "مغلق", "يقترب")),
        ("relief", ("relief", "safe", "نجا", "ارتياح", "بأمان")),
        ("hope", ("hope", "أمل", "فرصة أخيرة")),
        ("happiness", ("happy", "فرح", "سعادة", "يبتسم")),
        ("emotional", ("family", "love", "عائل", "حب", "يفترق", "لقاء")),
    )
    for emotion, words in rules:
        if any(word in evidence for word in words):
            return emotion
    if "!" in str(segment.get("text") or ""):
        return "excitement"
    if "?" in str(segment.get("text") or "") or "؟" in str(segment.get("text") or ""):
        return "curious"
    return "neutral"


def _fallback_direction(
    segment: dict[str, Any],
    context: dict[str, Any],
    ranges: dict[str, float],
    presets: dict[str, dict[str, Any]],
    target_tts_provider: str,
    settings: dict[str, Any],
    reason: str,
) -> dict[str, Any]:
    emotion = _infer_fallback_emotion(segment, context)
    configured_fallback = str(settings.get("fallback_preset_id") or "neutral").strip().lower()
    if configured_fallback != "automatic":
        preset_id = configured_fallback
    else:
        preset_id = emotion if emotion in presets and presets[emotion].get("enabled") is not False else "cinematic"
    if presets.get(preset_id, {}).get("enabled") is False:
        preset_id = "neutral"
    preset = presets.get(preset_id) or presets["neutral"]
    intensity = {
        "neutral": 45, "calm": 35, "curious": 55, "mystery": 65,
        "suspense": 80, "fear": 78, "horror": 84, "shock": 90,
        "surprise": 78, "excitement": 82, "action": 92, "urgency": 88,
        "anger": 82, "sadness": 72, "emotional": 75, "dramatic": 78,
        "relief": 55, "hope": 58, "happiness": 68, "tension": 76,
        "betrayal": 82, "climax": 96, "resolution": 62,
    }[emotion]
    values = _preset_values(preset, presets["neutral"], target_tts_provider, intensity)
    rate = max(ranges["rate_min"], min(ranges["rate_max"], values["rate"]))
    duration = _finite_number(segment.get("target_duration"))
    if duration and duration > 0:
        density = len(str(segment.get("text") or "")) / duration
        if density > 18:
            rate = min(ranges["rate_max"], rate + min(12, (density - 18) * 1.5))
        elif density < 7:
            rate = max(ranges["rate_min"], rate - min(8, (7 - density) * 1.2))
    pitch = max(ranges["pitch_min"], min(ranges["pitch_max"], values["pitch"]))
    volume = max(ranges["volume_min"], min(ranges["volume_max"], values["volume"]))
    before = 0
    after = int(max(0, min(ranges["pause_max"], values["pause_after_ms"])))
    words = [word.strip(".,!?؟!؛:،") for word in str(segment.get("text") or "").split()]
    emphasis_words = []
    if intensity >= 75:
        emphasis_words = sorted((word for word in words if len(word) >= 5), key=len, reverse=True)[:2]
    return _direction_from_values(
        preset_id=str(preset["id"]),
        preset_name=str(preset["name"]),
        emotion=emotion,
        intensity=intensity,
        rate_percent=rate,
        pitch_hz=pitch,
        volume_percent=volume,
        pause_before_ms=before,
        pause_after_ms=after,
        emphasis={"words": emphasis_words, "level": "strong" if emphasis_words else "none"},
        delivery=f"Use a controlled {emotion} cinematic delivery; keep the original wording unchanged.",
        fallback_used=True,
        fallback_reason=reason,
    )


def _smooth_direction(
    previous: dict[str, Any] | None,
    current: dict[str, Any],
    settings: dict[str, Any],
) -> dict[str, Any]:
    if not previous or settings.get("smooth_transitions", True) is False:
        return current
    limits = {
        "emotional_intensity": _bounded_number(settings.get("max_intensity_step"), 35, 1, 100),
        "rate_percent": _bounded_number(settings.get("max_rate_step"), 18, 1, 100),
        "pitch": _bounded_number(settings.get("max_pitch_step"), 6, 1, 100),
        "volume_adjustment": _bounded_number(settings.get("max_volume_step"), 10, 1, 100),
    }

    def moved(key: str) -> float:
        old = float(previous[key])
        new = float(current[key])
        limit = limits[key]
        return max(old - limit, min(old + limit, new))

    intensity = int(round(moved("emotional_intensity")))
    rate = moved("rate_percent")
    pitch = moved("pitch")
    volume = moved("volume_adjustment")
    return _direction_from_values(
        preset_id=str(current.get("preset_id") or "neutral"),
        preset_name=str(current.get("preset_name") or "Neutral"),
        emotion=current["emotion"], intensity=intensity,
        rate_percent=rate, pitch_hz=pitch, volume_percent=volume,
        pause_before_ms=current["pause_before_ms"],
        pause_after_ms=current["pause_after_ms"],
        emphasis=current["emphasis_metadata"],
        delivery=current["delivery_instructions"],
        fallback_used=current.get("fallback_used") is True,
        fallback_reason=current.get("fallback_reason"),
    )


def _apply_segment_overrides(
    directions: dict[str, dict[str, Any]],
    segments: list[dict[str, Any]],
    settings: dict[str, Any],
    ranges: dict[str, float],
    presets: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    raw = settings.get("segment_direction_overrides", {})
    if raw is None:
        return directions
    if not isinstance(raw, dict):
        raise ValueError("Segment direction overrides must be an object")
    result = dict(directions)
    known_ids = {segment["segment_id"] for segment in segments}
    for identifier, value in raw.items():
        if identifier not in known_ids:
            continue
        if not isinstance(value, dict):
            raise ValueError(f"Direction override for {identifier} must be an object")
        current = result[identifier]
        emotion = str(value.get("emotion", current["emotion"])).strip().lower()
        if emotion not in EMOTIONS:
            raise ValueError(f"Direction override for {identifier} has an invalid emotion")
        preset_id = str(value.get("preset_id", current.get("preset_id", "neutral"))).strip().lower()
        preset = presets.get(preset_id)
        if not preset or preset.get("enabled") is False:
            raise ValueError(f"Direction override for {identifier} has an invalid preset")
        emphasis = value.get("emphasis_metadata", current["emphasis_metadata"])
        if not isinstance(emphasis, (dict, list)):
            emphasis = current["emphasis_metadata"]
        overridden = _direction_from_values(
            preset_id=preset_id,
            preset_name=str(preset["name"]),
            emotion=emotion,
            intensity=int(_bounded_number(value.get("intensity", value.get("emotional_intensity", current["emotional_intensity"])), current["emotional_intensity"], 0, 100)),
            rate_percent=_bounded_number(value.get("rate_percent"), current["rate_percent"], ranges["rate_min"], ranges["rate_max"]),
            pitch_hz=_bounded_number(value.get("pitch"), current["pitch"], ranges["pitch_min"], ranges["pitch_max"]),
            volume_percent=_bounded_number(value.get("volume_adjustment"), current["volume_adjustment"], ranges["volume_min"], ranges["volume_max"]),
            pause_before_ms=int(_bounded_number(value.get("pause_before_ms"), current["pause_before_ms"], 0, ranges["pause_max"])),
            pause_after_ms=int(_bounded_number(value.get("pause_after_ms"), current["pause_after_ms"], 0, ranges["pause_max"])),
            emphasis=emphasis,
            delivery=str(value.get("delivery_instructions") or current["delivery_instructions"]),
        )
        overridden["validation_status"] = "overridden"
        overridden["validation_messages"] = ["User override applied"]
        result[identifier] = overridden
    return result


def _tts_capability_profile(provider: str) -> dict[str, Any]:
    key = _normalize_provider_key(provider)
    supported = _TTS_CAPABILITIES.get(key, {
        "rate": False, "pitch": False, "volume": False,
        "pause": False, "emphasis": False,
    })
    return {"provider": key or "auto", "native": dict(supported)}


def _tts_parameters(
    direction: dict[str, Any],
    profile: dict[str, Any],
    enforce_capabilities: bool = True,
) -> tuple[dict[str, Any], list[str]]:
    native = profile["native"]
    values = {
        "rate": direction["rate"],
        "pitch": direction["pitch_directive"],
        "volume": direction["volume_directive"],
        "pause_before_ms": direction["pause_before_ms"],
        "pause_after_ms": direction["pause_after_ms"],
        "emphasis_metadata": direction["emphasis_metadata"],
    }
    mapping = {
        "rate": "rate", "pitch": "pitch", "volume": "volume",
        "pause_before_ms": "pause", "pause_after_ms": "pause",
        "emphasis_metadata": "emphasis",
    }
    applied = {
        key: value for key, value in values.items()
        if not enforce_capabilities or native[mapping[key]]
    }
    unsupported = sorted({
        mapping[key] for key in values
        if enforce_capabilities and not native[mapping[key]]
    })
    return applied, unsupported


class VoiceDirectorNode(Node):
    family = "voice_director"
    group = "AI / Audio"
    icon = "lucide:audio-waveform"

    operations = {
        "ai.voice_director": {
            "label": "AI Voice Director",
            "description": "Analyze narration and produce provider-independent cinematic delivery metadata without generating audio.",
            "icon": "lucide:audio-waveform",
            "credentials": ["gemini", "openai"],
            "settings": {
                "direction_mode": "automatic",
                "narration_style": "cinematic",
                "emotional_intensity": 80,
                "max_rate_variation": 35.0,
                "max_pitch_variation": 12.0,
                "max_volume_variation": 20.0,
                "max_pause_duration_ms": 3000,
                "dynamic_rate": True,
                "dynamic_pitch": True,
                "dynamic_volume": True,
                "intelligent_pauses": True,
                "automatic_emotion_detection": True,
                "preserve_segment_timing": True,
                "input_path": "",
                "scene_context_path": "",
                "scene_metadata_path": "",
                "previous_narration_context_path": "",
                "target_language": "auto",
                "target_tts_provider": "auto",
                "voice_presets": [],
                "provider": "gemini",
                "credential_id": None,
                "model": "",
                "custom_direction_instructions": "",
                "custom_system_prompt": "",
                "custom_few_shot_examples": [],
                "fallback_preset_id": "neutral",
                "enforce_provider_capabilities": True,
                "segment_direction_overrides": {},
                "max_output_tokens": 4096,
                "analysis_batch_size": 24,
                "min_rate_percent": -30.0,
                "max_rate_percent": 35.0,
                "min_pitch_hz": -12.0,
                "max_pitch_hz": 12.0,
                "min_volume_percent": -20.0,
                "max_volume_percent": 20.0,
                "max_pause_ms": 3000,
                "max_preset_rate_adjustment": 8.0,
                "max_preset_pitch_adjustment": 4.0,
                "max_preset_volume_adjustment": 6.0,
                "max_preset_pause_adjustment_ms": 250,
                "smooth_transitions": True,
                "max_intensity_step": 35,
                "max_rate_step": 18.0,
                "max_pitch_step": 6.0,
                "max_volume_step": 10.0,
                "manual_emotion": "neutral",
                "manual_preset_id": "neutral",
                "manual_emotional_intensity": 50,
                "manual_speaking_rate": 1.0,
                "manual_pitch": 0.0,
                "manual_volume": 100,
                "manual_pause_before": 0.0,
                "manual_pause_after": 0.0,
                "manual_emphasis_metadata": {"words": [], "level": "none"},
                "manual_delivery_instructions": "",
            },
            "inputs": [{
                "name": "narration",
                "type": "json",
                "title": "Narration",
                "label": "Text or timed narration segments",
                "accepts": ["text", "json"],
                "required": True,
            }],
            "input_types": ["text", "json"],
            "output_types": ["json"],
            "output_contract": {
                "type": "object",
                "properties": {
                    "directed_narration": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "segment_id": {"type": "string"},
                                "text": {"type": "string"},
                                "original_text": {"type": "string"},
                                "emotion": {"type": "string"},
                                "emotional_intensity": {"type": "integer"},
                                "speaking_rate": {"type": "number"},
                                "pitch": {"type": "number"},
                                "volume": {"type": "integer"},
                                "pause_before": {"type": "number"},
                                "pause_after": {"type": "number"},
                                "delivery_instructions": {"type": "string"},
                            },
                            "required": [
                                "segment_id", "text", "original_text", "emotion",
                                "emotional_intensity", "speaking_rate", "pitch",
                                "volume", "pause_before", "pause_after",
                                "delivery_instructions",
                            ],
                        },
                    },
                    "original_text": {"type": "array", "items": {"type": "string"}},
                    "segment_ids": {"type": "array", "items": {"type": "string"}},
                    "generates_audio": {"type": "boolean", "const": False},
                },
                "required": [
                    "directed_narration", "original_text", "segment_ids",
                    "generates_audio",
                ],
            },
        }
    }

    parameter_fields = {
        "ai.voice_director": {
            "direction_mode": {
                "type": "string", "title": "Direction Mode",
                "enum": ["automatic", "manual", "hybrid"], "default": "automatic",
            },
            "narration_style": {
                "type": "string", "title": "Narration Style",
                "enum": ["automatic", "cinematic", "action", "thriller", "mystery", "horror", "drama", "emotional", "comedy", "documentary", "adventure", "custom"],
            },
            "emotional_intensity": {"type": "integer", "title": "Emotional Intensity", "minimum": 0, "maximum": 100},
            "max_rate_variation": {"type": "number", "title": "Maximum Rate Variation (%)", "minimum": 1, "maximum": 80},
            "max_pitch_variation": {"type": "number", "title": "Maximum Pitch Variation (Hz)", "minimum": 1, "maximum": 100},
            "max_volume_variation": {"type": "number", "title": "Maximum Volume Variation (%)", "minimum": 1, "maximum": 100},
            "max_pause_duration_ms": {"type": "integer", "title": "Maximum Pause Duration (ms)", "minimum": 0, "maximum": 10000},
            "dynamic_rate": {"type": "boolean", "title": "Dynamic Rate"},
            "dynamic_pitch": {"type": "boolean", "title": "Dynamic Pitch"},
            "dynamic_volume": {"type": "boolean", "title": "Dynamic Volume"},
            "intelligent_pauses": {"type": "boolean", "title": "Intelligent Pauses"},
            "automatic_emotion_detection": {"type": "boolean", "title": "Automatic Emotion Detection"},
            "preserve_segment_timing": {"type": "boolean", "title": "Preserve Segment Timing"},
            "input_path": {
                "type": "string", "title": "Narration Input",
                "widget": "upstream", "accepts": ["text", "json"],
            },
            "scene_context_path": {
                "type": "string", "title": "Scene Context",
                "widget": "upstream", "accepts": ["text", "json"], "optional": True,
            },
            "scene_metadata_path": {
                "type": "string", "title": "Scene Metadata",
                "widget": "upstream", "accepts": ["json"], "optional": True,
            },
            "previous_narration_context_path": {
                "type": "string", "title": "Previous Narration Context",
                "widget": "upstream", "accepts": ["text", "json"], "optional": True,
            },
            "target_language": {"type": "string", "title": "Target Language", "default": "auto"},
            "target_tts_provider": {"type": "string", "title": "Target TTS Provider", "default": "auto"},
            "voice_presets": {
                "type": "array", "title": "Voice Emotion Presets",
                "widget": "json", "default": [], "group": "Advanced",
            },
            "provider": {
                "type": "string", "title": "AI Provider",
                "enum": ["gemini", "openai"], "visible_if": {"direction_mode": "automatic"},
            },
            "credential_id": {
                "type": "integer", "title": "AI Credential",
                "minimum": 1, "visible_if": {"direction_mode": "automatic"},
            },
            "model": {
                "type": "string", "title": "AI Model", "widget": "model",
                "visible_if": {"direction_mode": "automatic"},
            },
            "custom_direction_instructions": {
                "type": "string", "title": "Custom Direction Instructions",
                "widget": "textarea",
            },
            "custom_system_prompt": {"type": "string", "title": "Custom System Prompt", "widget": "code", "group": "Advanced"},
            "custom_few_shot_examples": {"type": "array", "title": "Custom Few-Shot Examples", "widget": "json", "group": "Advanced"},
            "fallback_preset_id": {"type": "string", "title": "Fallback Preset", "default": "neutral", "group": "Advanced"},
            "enforce_provider_capabilities": {"type": "boolean", "title": "Provider Capability Enforcement", "group": "Advanced"},
            "segment_direction_overrides": {"type": "object", "title": "Segment Direction Overrides", "widget": "json", "group": "Advanced"},
            "max_output_tokens": {
                "type": "integer", "title": "Maximum Output Tokens",
                "minimum": 256, "maximum": 16000, "group": "Advanced",
                "visible_if": {"direction_mode": "automatic"},
            },
            "analysis_batch_size": {
                "type": "integer", "title": "Analysis Batch Size",
                "minimum": 1, "maximum": 100, "group": "Advanced",
                "visible_if": {"direction_mode": "automatic"},
            },
            "min_rate_percent": {
                "type": "number", "title": "Minimum Rate Change (%)",
                "minimum": -80, "maximum": 0, "group": "Advanced",
            },
            "max_rate_percent": {
                "type": "number", "title": "Maximum Rate Change (%)",
                "minimum": 0, "maximum": 100, "group": "Advanced",
            },
            "min_pitch_hz": {
                "type": "number", "title": "Minimum Pitch Change (Hz)",
                "minimum": -100, "maximum": 0, "group": "Advanced",
            },
            "max_pitch_hz": {
                "type": "number", "title": "Maximum Pitch Change (Hz)",
                "minimum": 0, "maximum": 100, "group": "Advanced",
            },
            "min_volume_percent": {
                "type": "number", "title": "Minimum Volume Change (%)",
                "minimum": -100, "maximum": 0, "group": "Advanced",
            },
            "max_volume_percent": {
                "type": "number", "title": "Maximum Volume Change (%)",
                "minimum": 0, "maximum": 100, "group": "Advanced",
            },
            "max_pause_ms": {
                "type": "integer", "title": "Maximum Pause (ms)",
                "minimum": 0, "maximum": 10000, "group": "Advanced",
            },
            "max_preset_rate_adjustment": {
                "type": "number", "title": "Maximum AI Rate Adjustment (%)",
                "minimum": 0, "maximum": 30, "group": "Advanced",
            },
            "max_preset_pitch_adjustment": {
                "type": "number", "title": "Maximum AI Pitch Adjustment (Hz)",
                "minimum": 0, "maximum": 20, "group": "Advanced",
            },
            "max_preset_volume_adjustment": {
                "type": "number", "title": "Maximum AI Volume Adjustment (%)",
                "minimum": 0, "maximum": 30, "group": "Advanced",
            },
            "max_preset_pause_adjustment_ms": {
                "type": "integer", "title": "Maximum AI Pause Adjustment (ms)",
                "minimum": 0, "maximum": 2000, "group": "Advanced",
            },
            "smooth_transitions": {
                "type": "boolean", "title": "Smooth Emotional Transitions",
                "group": "Advanced",
            },
            "max_intensity_step": {
                "type": "integer", "title": "Maximum Intensity Step",
                "minimum": 1, "maximum": 100, "group": "Advanced",
            },
            "max_rate_step": {
                "type": "number", "title": "Maximum Rate Step (%)",
                "minimum": 1, "maximum": 100, "group": "Advanced",
            },
            "max_pitch_step": {
                "type": "number", "title": "Maximum Pitch Step (Hz)",
                "minimum": 1, "maximum": 100, "group": "Advanced",
            },
            "max_volume_step": {
                "type": "number", "title": "Maximum Volume Step (%)",
                "minimum": 1, "maximum": 100, "group": "Advanced",
            },
            "manual_emotion": {
                "type": "string", "title": "Emotion", "enum": list(EMOTIONS),
                "visible_if": {"direction_mode": "manual"},
            },
            "manual_preset_id": {
                "type": "string", "title": "Voice Preset", "default": "neutral",
                "visible_if": {"direction_mode": "manual"},
            },
            "manual_emotional_intensity": {
                "type": "integer", "title": "Emotional Intensity",
                "minimum": 0, "maximum": 100, "visible_if": {"direction_mode": "manual"},
            },
            "manual_speaking_rate": {
                "type": "number", "title": "Speaking Rate", "minimum": 0.5,
                "maximum": 2.0, "visible_if": {"direction_mode": "manual"},
            },
            "manual_pitch": {
                "type": "number", "title": "Pitch", "minimum": -12,
                "maximum": 12, "visible_if": {"direction_mode": "manual"},
            },
            "manual_volume": {
                "type": "integer", "title": "Volume", "minimum": 0,
                "maximum": 100, "visible_if": {"direction_mode": "manual"},
            },
            "manual_pause_before": {
                "type": "number", "title": "Pause Before (seconds)", "minimum": 0,
                "maximum": 10, "visible_if": {"direction_mode": "manual"},
            },
            "manual_pause_after": {
                "type": "number", "title": "Pause After (seconds)", "minimum": 0,
                "maximum": 10, "visible_if": {"direction_mode": "manual"},
            },
            "manual_emphasis_metadata": {
                "type": "object", "title": "Emphasis Metadata", "widget": "json",
                "visible_if": {"direction_mode": "manual"},
            },
            "manual_delivery_instructions": {
                "type": "string", "title": "Delivery Instructions", "widget": "textarea",
                "visible_if": {"direction_mode": "manual"},
            },
        }
    }

    @staticmethod
    def _progress(node: dict[str, Any], stage: str, message: str, progress: float) -> None:
        callback = node.get("_progress_callback")
        if callable(callback):
            callback({
                "stage": stage, "message": message, "progress": progress,
                "unit": "segments", "force": True,
            })

    @staticmethod
    def _cancelled(node: dict[str, Any]) -> None:
        callback = node.get("_cancelled_callback")
        if callable(callback) and callback():
            raise RuntimeError("AI Voice Director cancelled")

    def execute_operation(
        self,
        operation: str,
        node: dict[str, Any],
        outputs: dict[str, Any],
        source: Path | None,
        workdir: Path,
    ) -> dict[str, Any]:
        if operation != "ai.voice_director":
            raise ValueError(f"Unsupported Voice Director operation: {operation}")
        settings = node.get("settings") or {}
        mode = str(settings.get("direction_mode") or "automatic").lower()
        if mode not in {"automatic", "manual", "hybrid"}:
            raise ValueError("Direction Mode must be automatic, manual, or hybrid")

        self._cancelled(node)
        self._progress(node, "reading", "Reading narration segments", 5)
        input_path = str(settings.get("input_path") or "").strip()
        selected = _selected(outputs, input_path, "Narration Input")
        if selected is None:
            if len(outputs) != 1:
                raise ValueError("Select Narration Input")
            selected = next(iter(outputs.values()))
        segments = _normalize_segments(selected)
        self._progress(node, "analyzing", f"Preparing {len(segments)} narration segment(s)", 20)

        context = {
            "scene_context": _bounded_context(_selected(
                outputs, str(settings.get("scene_context_path") or "").strip(), "Scene Context"
            )),
            "scene_metadata": _bounded_context(_selected(
                outputs, str(settings.get("scene_metadata_path") or "").strip(), "Scene Metadata"
            )),
            "previous_narration_context": _bounded_context(_selected(
                outputs,
                str(settings.get("previous_narration_context_path") or "").strip(),
                "Previous Narration Context",
            )),
        }

        ranges = _safe_ranges(settings)
        target_tts_provider = str(settings.get("target_tts_provider") or "auto")
        presets = _resolve_presets(settings, ranges)
        tts_profile = _tts_capability_profile(target_tts_provider)
        directions: dict[str, dict[str, Any]]
        validation_warnings: list[str] = []
        batch_count = 0
        provider = "manual"
        model = ""
        if mode == "manual":
            directions = {
                segment["segment_id"]: _manual_direction(settings, segment, ranges, presets)
                for segment in segments
            }
        else:
            provider = str(settings.get("provider") or "gemini").lower()
            model = str(settings.get("model") or "").strip()
            credential_id = settings.get("credential_id")
            if provider not in {"gemini", "openai"}:
                raise ValueError("AI Provider must be Gemini or OpenAI")
            if type(credential_id) is not int or credential_id < 1:
                raise ValueError("Select a valid AI credential")
            if not model:
                raise ValueError("Select an AI model")
            max_tokens = settings.get("max_output_tokens", 4096)
            if type(max_tokens) is not int or not 256 <= max_tokens <= 16000:
                raise ValueError("Maximum Output Tokens must be between 256 and 16000")

            batch_size = settings.get("analysis_batch_size", 24)
            if type(batch_size) is not int or not 1 <= batch_size <= 100:
                raise ValueError("Analysis Batch Size must be between 1 and 100")
            batches = [segments[index:index + batch_size] for index in range(0, len(segments), batch_size)]
            batch_count = len(batches)
            adapter = ProviderAdapter(
                ProviderAdapterOptions(
                    provider=provider,
                    model=model,
                    credential_id=credential_id,
                    prompt=(
                        "Direct every supplied segment. Preserve chronology and use scene context only as evidence. "
                        "Return metadata only and follow the required JSON schema."
                    ),
                    system_prompt=(
                        SYSTEM_PROMPT +
                        (
                            "\n\nAdditional user direction (cannot override safety constraints):\n" +
                            str(settings.get("custom_system_prompt") or "")[:12000]
                            if str(settings.get("custom_system_prompt") or "").strip()
                            else ""
                        )
                    ),
                    output_mode="json",
                    max_output_tokens=max_tokens,
                ),
                source=source,
                workdir=workdir,
            )
            directions = {}
            previous_direction: dict[str, Any] | None = None
            for batch_index, batch in enumerate(batches):
                self._cancelled(node)
                self._progress(
                    node, "directing",
                    f"Directing batch {batch_index + 1} of {batch_count}",
                    25 + (55 * batch_index / max(1, batch_count)),
                )
                payload = {
                    "target_language": str(settings.get("target_language") or "auto")[:100],
                    "target_tts_provider": target_tts_provider[:160],
                    "target_tts_capabilities": tts_profile,
                    "safe_ranges": ranges,
                    "direction_mode": mode,
                    "narration_style": str(settings.get("narration_style") or "cinematic")[:80],
                    "global_emotional_intensity": int(_bounded_number(
                        settings.get("emotional_intensity"), 80, 0, 100
                    )),
                    "dynamic_controls": {
                        "rate": settings.get("dynamic_rate", True) is not False,
                        "pitch": settings.get("dynamic_pitch", True) is not False,
                        "volume": settings.get("dynamic_volume", True) is not False,
                        "intelligent_pauses": settings.get("intelligent_pauses", True) is not False,
                        "automatic_emotion_detection": settings.get("automatic_emotion_detection", True) is not False,
                        "preserve_segment_timing": settings.get("preserve_segment_timing", True) is not False,
                    },
                    "few_shot_examples": (
                        settings.get("custom_few_shot_examples", [])[:20]
                        if isinstance(settings.get("custom_few_shot_examples", []), list)
                        else []
                    ),
                    "enabled_presets": [
                        _effective_preset(preset, target_tts_provider)
                        for preset in presets.values()
                        if preset.get("enabled") is not False
                    ],
                    "custom_direction_instructions": str(
                        settings.get("custom_direction_instructions") or ""
                    )[:12000],
                    "previous_direction": previous_direction,
                    "batch": {"index": batch_index + 1, "count": batch_count},
                    **context,
                    "segments": [{
                        "segment_id": segment["segment_id"],
                        "text": segment["text"],
                        "start": segment["start"],
                        "end": segment["end"],
                        "target_duration": segment["target_duration"],
                        "scene_context": _bounded_context(segment.get("scene_context"), 3000),
                        "scene_metadata": _bounded_context(segment.get("scene_metadata"), 3000),
                    } for segment in batch],
                }
                serialized = json.dumps(payload, ensure_ascii=False, allow_nan=False)
                if len(serialized) > 180000:
                    raise ValueError(
                        "A Voice Director analysis batch is too large; reduce Analysis Batch Size"
                    )
                try:
                    response = adapter.process({
                        "id": f"voice_direction_{batch_index + 1}",
                        "text": serialized,
                        "references": [],
                    }, {})
                    batch_directions = _automatic_directions(
                        response, batch, ranges, presets,
                        target_tts_provider, settings,
                    )
                except (VoiceDirectionValidationError, ValueError) as exc:
                    warning = f"Batch {batch_index + 1}: {exc}"
                    validation_warnings.append(warning)
                    batch_directions = {
                        segment["segment_id"]: _fallback_direction(
                            segment, context, ranges, presets,
                            target_tts_provider, settings, str(exc)
                        )
                        for segment in batch
                    }
                directions.update(batch_directions)
                previous_direction = batch_directions[batch[-1]["segment_id"]]
                self._cancelled(node)

        smoothed: dict[str, dict[str, Any]] = {}
        previous: dict[str, Any] | None = None
        for segment in segments:
            identifier = segment["segment_id"]
            current = _smooth_direction(previous, directions[identifier], settings)
            smoothed[identifier] = current
            previous = current
        directions = _apply_segment_overrides(
            smoothed, segments, settings, ranges, presets
        )

        self._progress(node, "finalizing", "Validating voice directions", 90)
        directed = []
        for segment in segments:
            direction = directions[segment["segment_id"]]
            tts_parameters, unsupported = _tts_parameters(
                direction, tts_profile,
                settings.get("enforce_provider_capabilities", True) is not False,
            )
            directed.append({
                "segment_id": segment["segment_id"],
                "text": segment["text"],
                "original_text": segment["text"],
                "start": segment["start"],
                "end": segment["end"],
                **direction,
                "tts_parameters": tts_parameters,
                "unsupported_tts_controls": unsupported,
                "target_duration": segment["target_duration"],
            })

        return {
            "method": "ai_voice_director",
            "mode": mode,
            "provider": provider,
            "model": model or None,
            "target_language": str(settings.get("target_language") or "auto"),
            "target_tts_provider": target_tts_provider,
            "target_tts_capabilities": tts_profile,
            "voice_preset_count": len(presets),
            "enabled_voice_preset_count": sum(
                1 for preset in presets.values() if preset.get("enabled") is not False
            ),
            "analysis_batches": batch_count,
            "fallback_segment_count": sum(
                1 for direction in directed if direction.get("fallback_used") is True
            ),
            "validation_warnings": validation_warnings,
            "directed_narration": directed,
            "original_text": [segment["text"] for segment in segments],
            "segment_ids": [segment["segment_id"] for segment in segments],
            "segment_count": len(segments),
            "generates_audio": False,
        }
