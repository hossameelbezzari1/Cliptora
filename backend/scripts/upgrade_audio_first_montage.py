"""Enable Audio-First Smart Montage on an existing remix workflow."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.Database import SessionLocal
from app.models import User, WorkflowDefinition
from app.services.WorkflowService import DefinitionBody, WorkflowService


QWEN_SYSTEM = """You are a professional Arabic documentary narrator. Use only facts present in the supplied video highlight, original transcript, or source fields. Preserve names, chronology, meaning, group identity, and exact start/end timestamps. Never invent facts, repeat ideas, or add filler. Return one valid JSON object only with exactly one narration entry and no Markdown."""

QWEN_PROMPT = """Write a rich, factual Modern Standard Arabic narration for this highlight. Treat end-start as the target speaking duration and aim for roughly 1.7 to 2.2 naturally spoken Arabic words per second. Prefer useful details from the source over a very short summary, but never repeat or invent information merely to fill time. Finish on a complete sentence. Return exactly: {\"narration\":[{\"start\":<exact input start>,\"end\":<exact input end>,\"text\":\"<Arabic narration>\"}]}"""


def upgrade(workflow_id: int) -> dict:
    with SessionLocal() as db:
        row = db.get(WorkflowDefinition, workflow_id)
        if row is None:
            raise SystemExit(f"Workflow #{workflow_id} was not found")
        user = db.get(User, row.user_id)
        if user is None:
            raise SystemExit(f"Owner for workflow #{workflow_id} was not found")

        nodes = json.loads(row.nodes_json)
        changed = []

        for node in nodes:
            node_id = str(node.get("id") or "")
            kind = str(node.get("type") or "")
            settings = dict(node.get("settings") or {})

            if node_id == "qwen_arabic":
                settings.update({
                    "system_prompt": QWEN_SYSTEM,
                    "prompt": QWEN_PROMPT,
                    "duration_aware_narration": True,
                    "temperature": 0.2,
                    "max_output_tokens": max(1024, int(settings.get("max_output_tokens") or 0)),
                })
                changed.append(node_id)

            elif node_id == "edge_tts_groups" or kind == "audio.edge_tts_groups":
                settings.update({
                    "voice_mode": "selected",
                    "voice": "ar-BH-AliNeural",
                    "voice_profile": "natural",
                    "audio_first": True,
                    "fit_to_group": False,
                    "cache_generated_audio": True,
                })
                changed.append(node_id)

            elif node_id == "duplicate_clips":
                settings.update({"min_duplicates": 0, "max_duplicates": 0})
                changed.append(node_id)

            elif node_id == "preview_montage" or kind == "video.remix_preview":
                settings.update({
                    "audio_first": True,
                    "require_group_voiceovers": True,
                    "target_fps": 30,
                    "minimum_visual_seconds": 0.35,
                    "context_window_seconds": 12,
                    "max_context_clip_seconds": 3,
                    "max_freeze_seconds": 0.6,
                    "smart_seed": 42,
                })
                changed.append(node_id)

            elif node_id == "render_remix" or kind == "video.remix_render":
                settings.update({
                    "require_group_voiceovers": True,
                    "validate_audio_sync": True,
                    "target_fps": 30,
                })
                changed.append(node_id)

            node["settings"] = settings

        required = {
            "qwen_arabic", "edge_tts_groups", "preview_montage", "render_remix"
        }
        if not required.issubset(changed):
            raise SystemExit(
                "Workflow is missing required Audio-First nodes: "
                + ", ".join(sorted(required - set(changed)))
            )

        updated = WorkflowService().update_definition(
            project_id=row.project_id,
            definition_id=row.id,
            body=DefinitionBody(name=row.name, nodes=nodes),
            db=db,
            user=user,
        )
        return {
            "id": updated["id"],
            "version": updated["version"],
            "changed_nodes": changed,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("workflow_id", type=int)
    args = parser.parse_args()
    print(json.dumps(upgrade(args.workflow_id), ensure_ascii=False))
