"""Audio duration and clip-coverage validation for CLIPTORA workflows."""
from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path
from typing import Any


def audio_duration(path: Path) -> float:
    """Return decoded media duration using FFprobe or raise a useful error."""
    candidate = Path(path).expanduser().resolve()
    if candidate.is_symlink() or not candidate.is_file() or candidate.stat().st_size <= 0:
        raise ValueError("Audio file is missing or empty")
    try:
        completed = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "json", str(candidate)],
            capture_output=True, text=True, timeout=30, check=True,
        )
        value = float((json.loads(completed.stdout).get("format") or {}).get("duration"))
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError,
            TypeError, ValueError) as exc:
        raise ValueError("Audio file failed FFprobe duration validation") from exc
    if not math.isfinite(value) or value <= 0:
        raise ValueError("Audio duration must be a positive finite number")
    return value


def clip_duration(clip: dict[str, Any]) -> float:
    try:
        start = float(clip["source_start"])
        end = float(clip["source_end"])
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Clip requires numeric source_start and source_end") from exc
    duration = end - start
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Clip duration must be positive and finite")
    return duration


def sync_report(clip_seconds: float, audio_seconds: float, *,
                minimum_coverage: float = 0.70,
                maximum_coverage: float = 1.08,
                target_coverage: float = 0.88) -> dict[str, Any]:
    """Describe whether narration covers its clip without overflowing it."""
    values = (clip_seconds, audio_seconds, minimum_coverage,
              maximum_coverage, target_coverage)
    if any(not math.isfinite(float(value)) for value in values):
        raise ValueError("Audio timing values must be finite")
    if clip_seconds <= 0 or audio_seconds <= 0:
        raise ValueError("Clip and audio durations must be positive")
    if not 0 < minimum_coverage <= target_coverage <= maximum_coverage:
        raise ValueError("Coverage must satisfy 0 < minimum <= target <= maximum")
    coverage = audio_seconds / clip_seconds
    status = "ready"
    adjustment = "none"
    if coverage < minimum_coverage:
        status, adjustment = "too_short", "expand_narration"
    elif coverage > maximum_coverage:
        status, adjustment = "too_long", "shorten_narration"
    return {
        "status": status,
        "valid": status == "ready",
        "adjustment": adjustment,
        "clip_seconds": round(clip_seconds, 4),
        "audio_seconds": round(audio_seconds, 4),
        "coverage_ratio": round(coverage, 4),
        "minimum_coverage": round(minimum_coverage, 4),
        "maximum_coverage": round(maximum_coverage, 4),
        "target_coverage": round(target_coverage, 4),
        "target_audio_seconds": round(clip_seconds * target_coverage, 4),
    }


def voiceover_report(clip: dict[str, Any], *,
                     minimum_coverage: float = 0.70,
                     maximum_coverage: float = 1.08,
                     target_coverage: float = 0.88) -> dict[str, Any]:
    voice = clip.get("voiceover")
    if not isinstance(voice, dict):
        raise ValueError("Clip has no voiceover")
    raw = voice.get("path")
    if not isinstance(raw, str) or not raw:
        raise ValueError("Voiceover has no audio path")
    measured = audio_duration(Path(raw))
    declared = voice.get("duration")
    if declared is not None and abs(float(declared) - measured) > 0.15:
        raise ValueError("Voiceover duration metadata does not match the MP3")
    return sync_report(
        clip_duration(clip), measured,
        minimum_coverage=minimum_coverage,
        maximum_coverage=maximum_coverage,
        target_coverage=target_coverage,
    )


def validate_manifest_audio(manifest: dict[str, Any], *,
                            minimum_coverage: float = 0.70,
                            maximum_coverage: float = 1.08,
                            target_coverage: float = 0.88) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    for group in manifest.get("groups") or []:
        for clip in group.get("clips") or []:
            ident = str(clip.get("instance_id") or "")
            try:
                report = voiceover_report(
                    clip,
                    minimum_coverage=minimum_coverage,
                    maximum_coverage=maximum_coverage,
                    target_coverage=target_coverage,
                )
            except (ValueError, OSError, TypeError) as exc:
                report = {"status": "invalid", "valid": False, "adjustment": "regenerate",
                          "error": str(exc)[:240]}
            items.append({"instance_id": ident, "group_id": str(group.get("group_id") or ""), **report})
    valid = sum(bool(item.get("valid")) for item in items)
    return {
        "status": "completed" if valid == len(items) else "incomplete",
        "valid": valid == len(items) and bool(items),
        "total": len(items), "ready": valid, "failed": len(items) - valid,
        "items": items,
    }
