"""Idempotently integrate the cinematic narration chain into workflow 7.

The pure ``prepare_nodes`` function is intentionally testable.  The command
uses WorkflowService for validation, versioning, and history snapshots.
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.Database import SessionLocal
from app.models import User, WorkflowDefinition
from app.services.WorkflowService import DefinitionBody, WorkflowService


TRANSLATION_SYSTEM = """You are CLIPTORA's cinematic narration translator. Translate narration into natural Modern Standard Arabic while preserving suspense, emotional meaning, rhythm, character names, facts, chronology, segment identifiers, and exact timestamps. Never add, omit, explain, summarize, or embellish an event. If the narration text is already Arabic, copy it exactly without rewriting it. Return strictly valid JSON with the same object shape and field names as the input; modify narration text fields only."""

TRANSLATION_PROMPT = """Translate only non-Arabic narration text into fluent, spoken Arabic. Prefer natural cinematic phrasing over word-for-word translation, but preserve every factual claim and the original storytelling intensity. Preserve IDs, start/end values, punctuation intent, array order, and all non-text metadata. Existing Arabic narration is the source of truth and must remain byte-for-byte unchanged. Return the complete input object as JSON and nothing else."""


def _ui() -> dict[str, dict]:
    return {
        "__cliptora_ui_source_handles": {},
        "__cliptora_ui_edge_labels": {},
        "__cliptora_ui_target_handles": {},
    }


def _node(nodes: list[dict[str, Any]], node_id: str) -> dict[str, Any]:
    found = next((node for node in nodes if node.get("id") == node_id), None)
    if found is None:
        raise ValueError(f"Workflow is missing required node: {node_id}")
    return found


def prepare_nodes(source_nodes: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str]]:
    nodes = copy.deepcopy(source_nodes)
    required = {
        "qwen_arabic", "arabic_tashkeel", "edge_tts_groups",
        "split_clips", "preview_montage", "render_remix",
    }
    missing = required - {str(node.get("id") or "") for node in nodes}
    if missing:
        raise ValueError("Workflow is missing required nodes: " + ", ".join(sorted(missing)))

    changed: list[str] = []
    recap = _node(nodes, "qwen_arabic")
    recap_settings = dict(recap.get("settings") or {})
    recap_settings.update({
        "storytelling_style": "cinematic", "excitement_level": 85,
        "suspense_level": 90, "emotional_intensity": 70,
        "narrative_pacing": "dynamic", "strong_opening_hook": True,
        "audience_retention": True, "strict_facts": True,
        "preserve_timing": True, "avoid_repetition": True,
        "cross_chunk_continuity": True, "spoiler_control": True,
        "custom_instructions": recap_settings.get("custom_instructions", ""),
        "few_shot_examples": recap_settings.get("few_shot_examples", []),
        "duration_aware_narration": True,
    })
    recap["settings"] = recap_settings
    changed.append("qwen_arabic")

    translation = next((node for node in nodes if node.get("id") == "ai_translation"), None)
    if translation is None:
        translation = {
            "id": "ai_translation", "type": "ai.gemini",
            "depends_on": ["qwen_arabic"],
            "settings": {
                "action": "message_model", "credential_id": 1,
                "model": "gemini-3.5-flash-lite",
                "input_path": "qwen_arabic.items",
                "system_prompt": TRANSLATION_SYSTEM,
                "prompt": TRANSLATION_PROMPT,
                "output_mode": "json", "output_content_as_json": True,
                "simplify_output": True, "temperature": 0.1,
                "max_output_tokens": 2048,
                "execution_mode": "for_each",
                "execution_input_path": "qwen_arabic.items",
                "execution_input_shape": "item", "execution_batch_size": 1,
                "execution_parallelism": 1, "execution_max_items": 500,
                "execution_flatten": False, "execution_error_policy": "stop",
                "execution_empty_policy": "stop", **_ui(),
            },
            "when": "always", "retry_limit": 2, "cache": True,
            "position": {"x": 4170.0, "y": -210.0},
        }
        insert_at = nodes.index(recap) + 1
        nodes.insert(insert_at, translation)
    else:
        translation["depends_on"] = ["qwen_arabic"]
        translation["settings"] = {
            **(translation.get("settings") or {}),
            "credential_id": 1, "model": "gemini-3.5-flash-lite",
            "input_path": "qwen_arabic.items", "system_prompt": TRANSLATION_SYSTEM,
            "prompt": TRANSLATION_PROMPT, "output_mode": "json",
            "output_content_as_json": True, "simplify_output": True,
            "execution_mode": "for_each", "execution_input_path": "qwen_arabic.items",
            "execution_input_shape": "item", "execution_parallelism": 1,
        }
    changed.append("ai_translation")

    tashkeel = _node(nodes, "arabic_tashkeel")
    tashkeel["depends_on"] = ["ai_translation"]
    tashkeel["settings"] = {
        **(tashkeel.get("settings") or {}), "input_path": "ai_translation",
    }
    changed.append("arabic_tashkeel")

    director = next((node for node in nodes if node.get("id") == "ai_voice_director"), None)
    if director is None:
        director = {
            "id": "ai_voice_director", "type": "ai.voice_director",
            "depends_on": ["arabic_tashkeel"],
            "settings": {
                "direction_mode": "automatic", "narration_style": "cinematic",
                "provider": "gemini", "credential_id": 1,
                "model": "gemini-3.5-flash-lite", "input_path": "arabic_tashkeel",
                "target_language": "ar", "target_tts_provider": "edge-tts",
                "emotional_intensity": 80, "max_rate_variation": 30,
                "max_pitch_variation": 10, "max_volume_variation": 18,
                "max_pause_duration_ms": 2500, "dynamic_rate": True,
                "dynamic_pitch": True, "dynamic_volume": True,
                "intelligent_pauses": True, "automatic_emotion_detection": True,
                "smooth_transitions": True, "preserve_segment_timing": True,
                "analysis_batch_size": 24, "fallback_preset_id": "neutral",
                "enforce_provider_capabilities": True, **_ui(),
            },
            "when": "always", "retry_limit": 2, "cache": True,
            "position": {"x": 4420.0, "y": 20.0},
        }
        nodes.insert(nodes.index(tashkeel) + 1, director)
    else:
        director["depends_on"] = ["arabic_tashkeel"]
        director["settings"] = {
            **(director.get("settings") or {}), "direction_mode": "automatic",
            "provider": "gemini", "credential_id": 1,
            "model": "gemini-3.5-flash-lite", "input_path": "arabic_tashkeel",
            "target_language": "ar", "target_tts_provider": "edge-tts",
        }
    changed.append("ai_voice_director")

    edge = _node(nodes, "edge_tts_groups")
    old_edge = dict(edge.get("settings") or {})
    edge["type"] = "audio.edge_tts"
    edge["depends_on"] = ["ai_voice_director", "split_clips"]
    edge["settings"] = {
        **_ui(), "voice_control_mode": "dynamic",
        "directed_input_path": "ai_voice_director.directed_narration",
        "voice_mode": "selected", "voice": old_edge.get("voice") or "ar-BH-AliNeural",
        "voice_profile": "natural", "rate": 0, "pitch": 0, "volume": 100,
        "synchronization_mode": "audio_first", "merge_directed_audio": True,
        "normalize_merged_audio": True, "target_lufs": -16,
        "true_peak_db": -1.5, "directed_concurrency": 3,
        "retry_limit_tts": 2, "cache_generated_audio": True,
        "enforce_provider_capabilities": True,
    }
    edge["retry_limit"] = max(2, int(edge.get("retry_limit") or 0))
    edge["cache"] = True
    changed.append("edge_tts_groups")

    preview = _node(nodes, "preview_montage")
    preview["settings"] = {
        **(preview.get("settings") or {}), "audio_first": True,
        "require_group_voiceovers": True, "require_clip_voiceovers": False,
        "target_fps": 30, "minimum_visual_seconds": 0.35,
        "context_window_seconds": 12, "max_context_clip_seconds": 3,
        "max_freeze_seconds": 0.6, "smart_seed": 42,
    }
    changed.append("preview_montage")

    render = _node(nodes, "render_remix")
    render["settings"] = {
        **(render.get("settings") or {}), "require_group_voiceovers": True,
        "require_clip_voiceovers": False, "validate_audio_sync": True,
        "target_fps": 30,
    }
    changed.append("render_remix")
    return nodes, changed


def upgrade(workflow_id: int, project_id: int | None = None) -> dict[str, Any]:
    with SessionLocal() as db:
        row = db.get(WorkflowDefinition, workflow_id)
        if row is None or (project_id is not None and row.project_id != project_id):
            raise SystemExit(f"Workflow #{workflow_id} was not found in the requested project")
        user = db.get(User, row.user_id)
        if user is None:
            raise SystemExit(f"Owner for workflow #{workflow_id} was not found")
        nodes, changed = prepare_nodes(json.loads(row.nodes_json))
        updated = WorkflowService().update_definition(
            project_id=row.project_id, definition_id=row.id,
            body=DefinitionBody(name=row.name, nodes=nodes), db=db, user=user,
        )
        return {
            "id": updated["id"], "version": updated["version"],
            "nodes": len(updated["nodes"]), "changed_nodes": changed,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("workflow_id", type=int)
    parser.add_argument("--project-id", type=int)
    args = parser.parse_args()
    print(json.dumps(upgrade(args.workflow_id, args.project_id), ensure_ascii=False))
