"""Upgrade an existing remix workflow from group narration to per-clip sync."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.Database import SessionLocal
from app.models import User, WorkflowDefinition
from app.services.WorkflowService import DefinitionBody, WorkflowService


REMOVED = {"ai_narration_groups", "ai_diacritize_groups", "audio_edge_tts"}


def upgrade(workflow_id: int) -> None:
    with SessionLocal() as db:
        row = db.get(WorkflowDefinition, workflow_id)
        if row is None:
            raise SystemExit(f"Workflow #{workflow_id} was not found")
        user = db.get(User, row.user_id)
        if user is None:
            raise SystemExit(f"Owner for workflow #{workflow_id} was not found")
        nodes = json.loads(row.nodes_json)
        if any(node.get("id") == "clip_voiceover_sync" for node in nodes):
            print(f"Workflow #{workflow_id} already uses per-clip voiceover sync")
            return

        kept = [node for node in nodes if node.get("id") not in REMOVED]
        merge_index = next(
            (index for index, node in enumerate(kept) if node.get("id") == "video_remix_merge"),
            None,
        )
        if merge_index is None:
            raise SystemExit("Workflow has no video_remix_merge node")

        previous_gemini = next(
            (node for node in nodes if node.get("id") == "ai_narration_groups"),
            next((node for node in nodes if node.get("type") == "ai.gemini"), {}),
        )
        previous_settings = previous_gemini.get("settings") or {}

        sync = {
            "id": "clip_voiceover_sync",
            "type": "video.clip_voiceover_sync",
            "depends_on": ["video_remix_merge"],
            "settings": {
                "input_path": "video_remix_merge.clip_manifest",
                "provider": "gemini", "credential_id": previous_settings.get("credential_id"),
                "model": previous_settings.get("model") or "gemini-3.5-flash-lite",
                "system_prompt": previous_settings.get("system_prompt") or "",
                "temperature": 0.2, "max_output_tokens": 512,
                "timeout_seconds": 120, "request_delay_seconds": 6,
                "max_adjustments": 4, "minimum_coverage": 0.70,
                "target_coverage": 0.88, "maximum_coverage": 1.08,
                "allow_partial": False,
                "voice_mode": "selected", "language": "ar", "country": "MA",
                "gender": "all", "voice": "ar-MA-JamalNeural",
                "custom_voice": "", "voice_profile": "natural",
                "rate": 0, "pitch": 0, "volume": 100,
                "max_chars_per_clip": 5000, "max_speedup": 1.5,
                "connect_timeout": 10, "receive_timeout": 60,
                "retry_limit_tts": 2, "retry_delay_seconds": 2,
                "__cliptora_ui_source_handles": {},
                "__cliptora_ui_edge_labels": {},
                "__cliptora_ui_target_handles": {},
            },
            "when": "always", "retry_limit": 5, "cache": True,
            "position": {"x": 3920.0, "y": 90.0},
        }
        kept.insert(merge_index + 1, sync)

        preview = next((node for node in kept if node.get("id") == "video_remix_preview"), None)
        render = next((node for node in kept if node.get("id") == "video_remix_render"), None)
        if preview is None or render is None:
            raise SystemExit("Workflow requires video_remix_preview and video_remix_render")
        preview["depends_on"] = ["clip_voiceover_sync"]
        preview["settings"].update({
            "input_path": "clip_voiceover_sync.clip_manifest",
            "include_audio": False, "original_audio_volume": 0,
            "require_clip_voiceovers": True,
        })
        preview["position"] = {"x": 4310.0, "y": 90.0}
        render["depends_on"] = ["video_remix_preview"]
        render["settings"].update({
            "input_path": "video_remix_preview.clip_manifest",
            "include_audio": False, "original_audio_volume": 0,
            "require_group_voiceovers": False,
            "require_clip_voiceovers": True,
        })
        render["position"] = {"x": 4680.0, "y": 90.0}

        updated = WorkflowService().update_definition(
            project_id=row.project_id,
            definition_id=row.id,
            body=DefinitionBody(
                name=row.name.replace("Group Narration", "Per-Clip Narration"),
                nodes=kept,
            ),
            db=db,
            user=user,
        )
        print(json.dumps({"id": updated["id"], "name": updated["name"],
                          "version": updated["version"], "nodes": len(updated["nodes"])},
                         ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("workflow_id", type=int)
    args = parser.parse_args()
    upgrade(args.workflow_id)
