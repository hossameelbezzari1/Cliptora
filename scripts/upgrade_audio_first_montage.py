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
from app.workflows.nodes.ai.Qwen import (
    CINEMATIC_ARABIC_PROMPT,
    CINEMATIC_ARABIC_SYSTEM,
)


HIGHLIGHTS_SYSTEM = """You are a cinematic movie-recap story editor. Analyze only the supplied timestamped transcript. Preserve chronology and absolute source timestamps. Never invent events, dialogue, motives, identities, or timestamps. Select complete, meaningful story beats rather than arbitrary fragments. Favor scenes with a verified change: a decision, danger, discovery, emotional consequence, reversal, reveal, or necessary transition. Return strictly valid compact JSON containing highlights. Each highlight must keep the existing start, end, summary, and reason fields."""

HIGHLIGHTS_PROMPT = """Analyze this timestamped transcript batch and select up to three recap-worthy highlights supported by the text. Preserve absolute source timestamps and chronological order. In summary, state the concrete event and its verified consequence or change; include no interpretation that the transcript does not support. In reason, identify the narrative function using precise language such as action, mystery, drama, reveal, reversal, or transition. Give later narration enough factual evidence to adapt its intensity without inventing details. Return only: {\"highlights\":[{\"start\":0.0,\"end\":10.0,\"summary\":\"Concrete factual story beat\",\"reason\":\"Narrative function and verified importance\"}]}. If none qualify, return {\"highlights\":[]}."""

QWEN_SYSTEM = CINEMATIC_ARABIC_SYSTEM
QWEN_PROMPT = CINEMATIC_ARABIC_PROMPT


def upgrade(workflow_id: int, *, prompts_only: bool = False) -> dict:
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

            if node_id == "qwen_highlights":
                settings.update({
                    "system_prompt": HIGHLIGHTS_SYSTEM,
                    "prompt": HIGHLIGHTS_PROMPT,
                    "temperature": 0.2,
                })
                changed.append(node_id)

            elif node_id == "qwen_arabic":
                settings.update({
                    "system_prompt": QWEN_SYSTEM,
                    "prompt": QWEN_PROMPT,
                    "duration_aware_narration": True,
                    "temperature": 0.2,
                    "max_output_tokens": max(1024, int(settings.get("max_output_tokens") or 0)),
                })
                changed.append(node_id)

            elif not prompts_only and (node_id == "edge_tts_groups" or kind == "audio.edge_tts_groups"):
                settings.update({
                    "voice_mode": "selected",
                    "voice": "ar-BH-AliNeural",
                    "voice_profile": "natural",
                    "audio_first": True,
                    "fit_to_group": False,
                    "cache_generated_audio": True,
                })
                changed.append(node_id)

            elif not prompts_only and node_id == "duplicate_clips":
                settings.update({"min_duplicates": 0, "max_duplicates": 0})
                changed.append(node_id)

            elif not prompts_only and (node_id == "preview_montage" or kind == "video.remix_preview"):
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

            elif not prompts_only and (node_id == "render_remix" or kind == "video.remix_render"):
                settings.update({
                    "require_group_voiceovers": True,
                    "validate_audio_sync": True,
                    "target_fps": 30,
                })
                changed.append(node_id)

            node["settings"] = settings

        required = ({"qwen_highlights", "qwen_arabic"} if prompts_only else {
            "qwen_arabic", "edge_tts_groups", "preview_montage", "render_remix",
        })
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
            "mode": "prompts_only" if prompts_only else "audio_first",
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("workflow_id", type=int)
    parser.add_argument("--prompts-only", action="store_true")
    args = parser.parse_args()
    print(json.dumps(upgrade(args.workflow_id, prompts_only=args.prompts_only), ensure_ascii=False))
