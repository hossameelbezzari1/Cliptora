"""Dynamic per-instance narration, TTS, timing validation and resumable merge."""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any

from app.workflows.utils.AudioTiming import sync_report, validate_manifest_audio, voiceover_report
from app.workflows.utils.Credentials import bind_for_node
from app.workflows.engine.ItemExecution import ITEM_MARKER, LiveItemTracker
from app.workflows.engine.Node import Node
from app.workflows.nodes.audio.EdgeTTS import _clip_voiceovers
from app.workflows.nodes.video.VideoRemix import _manifest


def _number(value: Any, label: str, low: float, high: float) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{label} must be a number") from exc
    if not math.isfinite(parsed) or not low <= parsed <= high:
        raise ValueError(f"{label} must be between {low} and {high}")
    return parsed


def _integer(value: Any, label: str, low: int, high: int) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{label} must be an integer")
    try:
        parsed = int(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{label} must be an integer") from exc
    if not low <= parsed <= high:
        raise ValueError(f"{label} must be between {low} and {high}")
    return parsed


def _evidence(group: dict[str, Any], clip: dict[str, Any]) -> str:
    for value in (clip.get("selected_text"), clip.get("text"), clip.get("narration")):
        if isinstance(value, str) and value.strip():
            return value.strip()
    words = clip.get("timed_words")
    if isinstance(words, list):
        text = " ".join(str(item.get("text") or item.get("word") or "").strip()
                        for item in words if isinstance(item, dict)).strip()
        if text:
            return text
    return str(group.get("selected_text") or "").strip()


def _clean_json_text(value: Any) -> str:
    if isinstance(value, dict):
        for key in ("text", "narration", "script"):
            if isinstance(value.get(key), str) and value[key].strip():
                return value[key].strip()
    if isinstance(value, str):
        text = value.strip()
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
        try:
            parsed = json.loads(text)
            return _clean_json_text(parsed)
        except (json.JSONDecodeError, TypeError):
            return text
    raise ValueError("Gemini returned no narration text")


def _narration_prompt(*, instance_id: str, group_id: str, evidence: str,
                      clip_seconds: float, target_seconds: float,
                      previous: str | None, timing: dict[str, Any] | None) -> str:
    # Arabic Edge voices average roughly 2-2.5 spoken words/second. A concrete
    # budget is substantially more reliable than asking the model for a duration.
    maximum_words = max(2, int(target_seconds * 2.15))
    minimum_words = max(1, min(maximum_words, int(clip_seconds * 1.2)))
    correction = ""
    if timing and previous:
        adjustment = str(timing["adjustment"])
        directive = (
            "Shorten it aggressively and remove secondary details."
            if adjustment == "shorten_narration"
            else "Expand it with one useful detail already present in the evidence."
        )
        correction = (
            "\nA previous narration was synthesized. Rewrite it while preserving facts. "
            f"Previous text: {previous}\nMeasured audio: {timing['audio_seconds']} seconds. "
            f"Required adjustment: {adjustment}. {directive}"
        )
    return f"""Create one independent Arabic film-recap voiceover for exactly one clip instance.
Return JSON only: {{"text":"fully diacritized Arabic narration"}}.
Do not mention IDs, clip labels, timestamps, or editing. Do not invent facts absent from evidence.
Use Moroccan-friendly Modern Standard Arabic and add full Arabic tashkeel for Edge TTS.
The narration should naturally last about {target_seconds:.2f} seconds and never exceed {clip_seconds:.2f} seconds.
Use strictly between {minimum_words} and {maximum_words} spoken words. Count words before returning JSON.
Instance: {instance_id}
Group: {group_id}
Evidence: {evidence}{correction}"""


def _gemini_script(node: dict[str, Any], payload: dict[str, Any], prompt: str,
                   source: Path | None, workdir: Path) -> str:
    from app.workflows.engine.Registry import executor

    cfg = node.get("settings") or {}
    gemini = {
        "id": f"{node['id'][:24]}_gemini_{payload['instance_id'][:16]}",
        "type": "ai.gemini", "depends_on": [], "when": "always", "retry_limit": 0,
        "cache": False,
        "settings": {
            "action": "message_model", "provider": "gemini",
            "credential_id": cfg.get("credential_id"),
            "model": cfg.get("model") or "gemini-3.5-flash-lite",
            "prompt": prompt, "system_prompt": str(cfg.get("system_prompt") or ""),
            "output_mode": "json", "output_content_as_json": True,
            "simplify_output": True, "temperature": float(cfg.get("temperature", 0.2)),
            "max_output_tokens": _integer(cfg.get("max_output_tokens", 512), "Max Output Tokens", 64, 4096),
            "timeout_seconds": _integer(cfg.get("timeout_seconds", 120), "Timeout", 15, 300),
            "request_delay_seconds": 0,
        },
    }
    with bind_for_node(gemini):
        result = executor("ai.gemini")(gemini, {}, source, workdir)
    return _clean_json_text(result.get("json") or result.get("text"))


def _one_clip_manifest(group: dict[str, Any], clip: dict[str, Any], text: str) -> dict[str, Any]:
    current = copy.deepcopy(clip)
    current["selected_text"] = text
    current.pop("voiceover", None)
    current.pop("voiceover_error", None)
    return {"version": 1, "groups": [{
        "group_id": str(group.get("group_id") or "group"),
        "label": str(group.get("label") or group.get("group_id") or "Group"),
        "clips": [current],
    }]}


def _synthesize(node: dict[str, Any], group: dict[str, Any], clip: dict[str, Any],
                text: str, workdir: Path) -> dict[str, Any]:
    cfg = node.get("settings") or {}
    manifest = _one_clip_manifest(group, clip, text)
    tts_node = {
        "id": f"{node['id'][:24]}_tts", "type": "audio.edge_tts_clips",
        "depends_on": ["instance"], "settings": {
            "input_path": "instance.clip_manifest",
            "voice_mode": cfg.get("voice_mode", "selected"),
            "language": cfg.get("language", "ar"), "country": cfg.get("country", "MA"),
            "gender": cfg.get("gender", "all"), "voice": cfg.get("voice", "ar-MA-JamalNeural"),
            "custom_voice": cfg.get("custom_voice", ""),
            "voice_profile": cfg.get("voice_profile", "natural"),
            "rate": cfg.get("rate", 0), "pitch": cfg.get("pitch", 0),
            "volume": cfg.get("volume", 100), "normalize_text": True,
            "max_chars_per_clip": cfg.get("max_chars_per_clip", 5000), "clip_limit": 1,
            "fit_to_clip": True, "max_speedup": cfg.get("max_speedup", 1.5),
            "include_timestamps": True, "boundary_mode": "word",
            "allow_partial": False, "cache_generated_audio": True,
            "connect_timeout": cfg.get("connect_timeout", 10),
            "receive_timeout": cfg.get("receive_timeout", 60),
            "retry_on_fail": True, "retry_limit_tts": cfg.get("retry_limit_tts", 2),
            "retry_delay_seconds": cfg.get("retry_delay_seconds", 2),
        },
        "_cancelled_callback": node.get("_cancelled_callback"),
    }
    result = _clip_voiceovers(tts_node, {"instance": {"clip_manifest": manifest}}, workdir)
    return result["clip_manifest"]["groups"][0]["clips"][0]


def _fingerprint(node: dict[str, Any], group: dict[str, Any], clip: dict[str, Any]) -> str:
    cfg = {key: value for key, value in (node.get("settings") or {}).items()
           if not str(key).startswith("__cliptora_")}
    payload = {"version": 2, "settings": cfg, "group_id": group.get("group_id"),
               "clip": {key: value for key, value in clip.items() if key not in {"voiceover", "audio_sync"}}}
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def _atomic_json(path: Path, value: dict[str, Any]) -> None:
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True), encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def _restore_checkpoint(path: Path, fingerprint: str, *, minimum: float,
                        maximum: float, target: float) -> dict[str, Any] | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        clip = payload.get("clip")
        if payload.get("fingerprint") != fingerprint or not isinstance(clip, dict):
            return None
        report = voiceover_report(clip, minimum_coverage=minimum,
                                  maximum_coverage=maximum, target_coverage=target)
        if not report["valid"]:
            return None
        clip["audio_sync"] = report
        clip["voiceover_status"] = "reused"
        return clip
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return None


class ClipInstancesNode(Node):
    family = "clip_instances"
    group = "Video Remix"
    icon = "lucide:git-fork"

    operations = {
        "video.clip_instances": {
            "label": "Extract Clip Instances", "icon": "lucide:git-fork",
            "input_types": ["json"], "output_types": ["json"],
            "settings": {"input_path": ""},
        },
        "video.clip_voiceover_sync": {
            "label": "Adaptive Per-Clip Voice-over", "icon": "lucide:audio-waveform",
            "input_types": ["json"], "output_types": ["json", "audio"],
            "credentials": ["gemini"],
            "settings": {
                "input_path": "", "provider": "gemini", "credential_id": None,
                "model": "gemini-3.5-flash-lite", "system_prompt": "",
                "temperature": 0.2, "max_output_tokens": 512, "timeout_seconds": 120,
                "request_delay_seconds": 6, "max_adjustments": 2,
                "minimum_coverage": 0.70, "target_coverage": 0.88,
                "maximum_coverage": 1.08, "allow_partial": False,
                "voice_mode": "selected", "language": "ar", "country": "MA",
                "gender": "all", "voice": "ar-MA-JamalNeural", "custom_voice": "",
                "voice_profile": "natural", "rate": 0, "pitch": 0, "volume": 100,
                "max_chars_per_clip": 5000, "max_speedup": 1.5,
                "connect_timeout": 10, "receive_timeout": 60,
                "retry_limit_tts": 2, "retry_delay_seconds": 2,
            },
        },
        "video.clip_audio_validate": {
            "label": "Validate Clip Audio Coverage", "icon": "lucide:badge-check",
            "input_types": ["json"], "output_types": ["json"],
            "settings": {"input_path": "", "minimum_coverage": 0.70,
                         "target_coverage": 0.88, "maximum_coverage": 1.08},
        },
    }

    parameter_fields = {
        name: {
            "input_path": {"type": "string", "widget": "upstream", "accepts": ["json"],
                           "title": "Clip Manifest"},
        } for name in operations
    }
    parameter_fields["video.clip_voiceover_sync"].update({
        "credential_id": {"type": "integer", "widget": "credential", "provider": "gemini",
                          "title": "Gemini Credential"},
        "model": {"type": "string", "widget": "model", "title": "Gemini Model"},
        "request_delay_seconds": {"type": "number", "title": "Delay Between Gemini Calls",
                                  "minimum": 0, "maximum": 300, "group": "Retry & Timing"},
        "max_adjustments": {"type": "integer", "title": "Narration Timing Retries",
                            "minimum": 0, "maximum": 5, "group": "Retry & Timing"},
        "minimum_coverage": {"type": "number", "title": "Minimum Audio Coverage",
                             "minimum": 0.1, "maximum": 1, "group": "Retry & Timing"},
        "target_coverage": {"type": "number", "title": "Target Audio Coverage",
                            "minimum": 0.1, "maximum": 1.2, "group": "Retry & Timing"},
        "maximum_coverage": {"type": "number", "title": "Maximum Audio Coverage",
                             "minimum": 0.5, "maximum": 1.5, "group": "Retry & Timing"},
        "allow_partial": {"type": "boolean", "title": "Allow Partial Result",
                          "group": "Retry & Timing"},
    })

    def execute_operation(self, operation: str, node: dict[str, Any], outputs: dict[str, Any],
                          source: Path | None, workdir: Path) -> dict[str, Any]:
        cfg = node.get("settings") or {}
        manifest = _manifest(outputs, str(cfg.get("input_path") or ""))
        if operation == "video.clip_instances":
            items = [{ITEM_MARKER: True, "id": str(clip["instance_id"]),
                      "label": str(clip.get("label") or clip["instance_id"]),
                      "parent_id": str(group.get("group_id") or ""), "index": index,
                      "status": "completed", "data": {"group_id": group.get("group_id"), **copy.deepcopy(clip)}}
                     for index, (group, clip) in enumerate(
                         (pair for group in manifest["groups"] for pair in
                          ((group, clip) for clip in group["clips"]))) ]
            return {"status": "completed", "clip_manifest": manifest, "items": items,
                    "failed_items": [], "item_execution": {"mode": "clip_instances",
                    "input_elements": len(items), "executions": len(items),
                    "completed": len(items), "failed": 0}}
        minimum = _number(cfg.get("minimum_coverage", 0.70), "Minimum Coverage", 0.1, 1.0)
        target = _number(cfg.get("target_coverage", 0.88), "Target Coverage", minimum, 1.2)
        maximum = _number(cfg.get("maximum_coverage", 1.08), "Maximum Coverage", target, 1.5)
        if operation == "video.clip_audio_validate":
            report = validate_manifest_audio(manifest, minimum_coverage=minimum,
                                             maximum_coverage=maximum, target_coverage=target)
            if not report["valid"]:
                failed = [item["instance_id"] for item in report["items"] if not item.get("valid")]
                raise ValueError(f"Audio coverage validation failed for {len(failed)} clip(s): " + ", ".join(failed[:8]))
            return {"status": "completed", "clip_manifest": manifest, "audio_sync": report}
        return self._sync(node, manifest, source, workdir, minimum, target, maximum)

    @staticmethod
    def _sync(node: dict[str, Any], manifest: dict[str, Any], source: Path | None,
              workdir: Path, minimum: float, target: float, maximum: float) -> dict[str, Any]:
        cfg = node.get("settings") or {}
        if not cfg.get("credential_id"):
            raise ValueError("Select a Gemini credential for per-clip narration")
        pairs = [(group, clip) for group in manifest["groups"] for clip in group["clips"]]
        if not pairs:
            raise ValueError("Clip manifest has no instances")
        adjustments = _integer(cfg.get("max_adjustments", 2), "Narration Timing Retries", 0, 5)
        delay = _number(cfg.get("request_delay_seconds", 6), "Gemini Delay", 0, 300)
        allow_partial = bool(cfg.get("allow_partial", False))
        cancelled = node.get("_cancelled_callback")
        callback = node.get("_progress_callback")
        tracker = LiveItemTracker("clip_voiceover_sync", [
            {"id": str(clip.get("instance_id")),
             "label": f"{str(group.get('group_id') or 'Group')} · {str(clip.get('label') or clip.get('instance_id'))}"}
            for group, clip in pairs
        ])
        def emit(stage: str, message: str, force: bool = False) -> None:
            tracker.emit(callback if callable(callback) else None, stage=stage,
                         message=message, force=force)
        emit("instances_ready", f"{len(pairs)} clip instances queued", True)
        checkpoints = Path(workdir).resolve() / f".{node['id']}.instances"
        checkpoints.mkdir(parents=True, exist_ok=True)
        completed: list[dict[str, Any]] = []
        failed: list[dict[str, Any]] = []
        last_request = 0.0
        for index, (group, clip) in enumerate(pairs):
            if callable(cancelled) and cancelled():
                raise RuntimeError("Per-clip voiceover sync cancelled")
            ident = str(clip.get("instance_id") or "")
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,120}", ident):
                raise ValueError("Clip instance IDs must be safe and unique")
            fingerprint = _fingerprint(node, group, clip)
            checkpoint = checkpoints / f"{ident}.json"
            restored = _restore_checkpoint(checkpoint, fingerprint, minimum=minimum,
                                           maximum=maximum, target=target)
            if restored is not None:
                clip.update(restored)
                tracker.set(index, "completed")
                completed.append({ITEM_MARKER: True, "id": ident,
                                  "label": str(clip.get("label") or ident),
                                  "parent_id": str(group.get("group_id") or ""), "index": index,
                                  "status": "completed", "data": {"cached": True,
                                  "audio_sync": clip["audio_sync"]}})
                emit("resuming", f"Reused completed instance {index + 1}/{len(pairs)}", index < 4)
                continue
            tracker.set(index, "running")
            emit("narrating", f"Generating narration {index + 1}/{len(pairs)}", index < 4)
            evidence = _evidence(group, clip)
            if not evidence:
                error = "No transcript evidence is available for this clip instance"
                tracker.set(index, "failed", error)
                failed.append({"id": ident, "index": index, "error": error})
                if not allow_partial:
                    raise ValueError(f"Clip {ident}: {error}")
                continue
            previous: str | None = None
            timing: dict[str, Any] | None = None
            problem: Exception | None = None
            for attempt in range(adjustments + 1):
                if callable(cancelled) and cancelled():
                    raise RuntimeError("Per-clip voiceover sync cancelled")
                remaining = delay - (time.monotonic() - last_request)
                if remaining > 0:
                    emit("provider_delay", f"Waiting {remaining:.1f}s before the next Gemini call")
                    end = time.monotonic() + remaining
                    while time.monotonic() < end:
                        if callable(cancelled) and cancelled():
                            raise RuntimeError("Per-clip voiceover sync cancelled")
                        time.sleep(min(0.25, max(0, end - time.monotonic())))
                seconds = float(clip["source_end"]) - float(clip["source_start"])
                prompt = _narration_prompt(
                    instance_id=ident, group_id=str(group.get("group_id") or ""),
                    evidence=evidence, clip_seconds=seconds,
                    target_seconds=seconds * target, previous=previous, timing=timing,
                )
                try:
                    previous = _gemini_script(node, {"instance_id": ident}, prompt, source, workdir)
                    emit("synthesizing", f"Synthesizing {ident} (attempt {attempt + 1}/{adjustments + 1})", True)
                    rendered = _synthesize(node, group, clip, previous, workdir)
                    timing = voiceover_report(rendered, minimum_coverage=minimum,
                                              maximum_coverage=maximum, target_coverage=target)
                    if timing["valid"]:
                        clip.update(rendered)
                        clip["narration_text"] = previous
                        clip["audio_sync"] = {**timing, "attempts": attempt + 1}
                        clip["voiceover_status"] = "ready"
                        _atomic_json(checkpoint, {"fingerprint": fingerprint, "clip": clip})
                        problem = None
                        break
                    problem = ValueError(
                        f"Audio coverage {timing['coverage_ratio']:.2f} requires {timing['adjustment']}"
                    )
                    emit("adjusting_narration", f"Adjusting narration for {ident}: {timing['adjustment']}", True)
                except Exception as exc:
                    problem = exc
                    # Edge TTS deliberately raises before returning a manifest when
                    # the required speed-up is unsafe. Preserve its measurement so
                    # the next Gemini attempt receives an explicit shortening order.
                    duration_match = re.search(
                        r"Speech\s+([0-9]+(?:\.[0-9]+)?)s\s+exceeds\s+clip\s+([0-9]+(?:\.[0-9]+)?)s",
                        str(exc), flags=re.I,
                    )
                    if previous and duration_match:
                        timing = {
                            "audio_seconds": float(duration_match.group(1)),
                            "clip_seconds": float(duration_match.group(2)),
                            "adjustment": "shorten_narration",
                        }
                    if attempt >= adjustments:
                        break
                    emit("retrying_instance", f"Retrying {ident}: {str(exc)[:120]}", True)
                finally:
                    # Throttle every provider attempt, including HTTP 503 and network failures.
                    # This prevents adjustment retries from immediately creating another burst.
                    last_request = time.monotonic()
            if problem is not None:
                error = f"{type(problem).__name__}: {problem}"[:400]
                clip["voiceover_status"] = "failed"
                clip["voiceover_error"] = error
                tracker.set(index, "failed", error)
                failed.append({"id": ident, "index": index, "error": error})
                emit("instance_failed", f"Voiceover failed for {ident}", True)
                if not allow_partial:
                    raise RuntimeError(
                        f"Per-clip narration failed for {ident}. Completed instances are checkpointed: {error}"
                    ) from problem
                continue
            tracker.set(index, "completed")
            completed.append({ITEM_MARKER: True, "id": ident,
                              "label": str(clip.get("label") or ident),
                              "parent_id": str(group.get("group_id") or ""), "index": index,
                              "status": "completed", "data": {"cached": False,
                              "audio_sync": clip["audio_sync"]}})
            emit("instance_completed", f"Voiceover ready {index + 1}/{len(pairs)}", index < 4)
        report = validate_manifest_audio(manifest, minimum_coverage=minimum,
                                         maximum_coverage=maximum, target_coverage=target)
        emit("completed", f"{len(completed)} voiceovers ready; {len(failed)} failed", True)
        return {
            "status": "partial" if failed else "completed", "clip_manifest": manifest,
            "items": completed, "failed_items": failed, "audio_sync": report,
            "voiceovers": [clip["voiceover"] for _, clip in pairs
                           if isinstance(clip.get("voiceover"), dict)],
            "item_execution": {"mode": "clip_voiceover_sync", "input_elements": len(pairs),
                               "executions": len(pairs), "completed": len(completed),
                               "failed": len(failed), "output_items": len(completed)},
        }
