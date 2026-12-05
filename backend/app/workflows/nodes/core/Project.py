"""Standalone CLIPTORA Project node."""
from __future__ import annotations

import json
from contextvars import ContextVar
from pathlib import Path
from typing import Any

from sqlalchemy import or_, select

from app.core.Database import SessionLocal
from app.models import Clip, MediaAsset, Project, Track, WorkflowRun
from app.workflows.engine.Node import Node


_workflow_stack: ContextVar[tuple[int, ...]] = ContextVar(
    "cliptora_project_workflow_stack", default=()
)


def workspace_identity(workdir: Path) -> tuple[int, int]:
    """Return the authenticated owner/project encoded by a workflow workspace."""
    try:
        parts = workdir.resolve().parts
        runs_index = max(index for index, part in enumerate(parts) if part == "runs")
        project_id = int(parts[runs_index - 1])
        owner_id = int(parts[runs_index - 2])
    except (TypeError, ValueError) as exc:
        raise ValueError("Project node requires a project workflow run") from exc
    if owner_id < 1 or project_id < 1:
        raise ValueError("Project node requires a project workflow run")
    return owner_id, project_id


class ProjectNode(Node):
    family = "project"
    group = "Core"
    icon = "lucide:folder-tree"

    operations = {
        "core.project_context": {
            "label": "Project",
            "icon": "lucide:folder-tree",
            "description": (
                "Choose a project element, execute its linked workflow, apply "
                "the rendered video in the editor, and return the result."
            ),
            "settings": {
                "project_id": 0,
                "element_id": "",
                "generate_publication_metadata": False,
                "publication_language": "Arabic",
            },
            "input_types": [],
            "output_types": ["json"],
            "output_contract": {
                "type": "object",
                "required": ["project"],
                "properties": {
                    "project": {"type": "object"},
                    "element": {
                        "anyOf": [
                            {"type": "object"},
                            {"type": "null"},
                        ]
                    },
                },
            },
        }
    }

    parameter_fields = {
        "core.project_context": {
            "project_id": {
                "type": "integer",
                "title": "Project",
                "default": 0,
                "description": "Choose one of your CLIPTORA projects.",
            },
            "generate_publication_metadata": {
                "type": "boolean",
                "title": "Generate AI Publication Metadata",
                "default": False,
                "description": (
                    "Generate publication metadata "
                    "from the linked workflow narration."
                ),
            },
            "publication_language": {
                "type": "string",
                "title": "Publication Language",
                "default": "Arabic",
            },
            "element_id": {
                "type": "string",
                "title": "Timeline Element ID",
                "description": (
                    "Filled automatically when the workflow is created from "
                    "an Empty Element."
                ),
                "readOnly": True,
            },
        }
    }

    def execute_operation(
        self,
        operation: str,
        node: dict[str, Any],
        outputs: dict[str, Any],
        source: Path | None,
        workdir: Path,
    ) -> dict[str, Any]:
        owner_id, current_project_id = workspace_identity(workdir)
        settings = node.get("settings") or {}
        configured_project_id = settings.get("project_id")
        project_id = (
            configured_project_id
            if type(configured_project_id) is int and configured_project_id > 0
            else current_project_id
        )
        element_id = str(settings.get("element_id") or "").strip()

        with SessionLocal() as db:
            project = db.get(Project, project_id)
            if project is None or project.owner_id != owner_id:
                raise ValueError("Project node could not load the selected project")

            element = None
            clip = None
            if element_id:
                clip = db.scalar(
                    select(Clip)
                    .join(Track, Track.id == Clip.track_id)
                    .where(
                        Track.project_id == project_id,
                        Clip.client_id == element_id,
                    )
                )
                if clip is not None:
                    try:
                        properties = json.loads(clip.properties_json or "{}")
                    except (TypeError, json.JSONDecodeError):
                        properties = {}
                    element = {
                        "id": clip.client_id,
                        "name": clip.name,
                        "type": clip.type,
                        "start": clip.start,
                        "duration": clip.duration,
                        "media_id": clip.media_id,
                        "text": clip.text,
                        "properties": properties,
                    }

            project_data = {
                "id": project.id,
                "name": project.name,
                "width": project.width,
                "height": project.height,
                "fps": project.fps,
                "revision": project.revision,
                "created_at": project.created_at.isoformat(),
                "updated_at": project.updated_at.isoformat(),
            }

            if clip is None:
                return {"project": project_data, "element": element}

            properties = element["properties"] if element else {}
            linked_workflow_id = properties.get("workflow_id")
            if type(linked_workflow_id) is not int or linked_workflow_id < 1:
                return {"project": project_data, "element": element}

            parent_run = db.get(WorkflowRun, int(Path(workdir).name))
            if parent_run is not None and parent_run.workflow_id == linked_workflow_id:
                raise ValueError("Project element cannot execute the current workflow recursively")

            source_asset = None
            if type(clip.media_id) is int:
                candidate = db.get(MediaAsset, clip.media_id)
                if candidate is not None and (
                    candidate.kind == "video" or str(candidate.mime).startswith("video/")
                ):
                    source_asset = candidate
            if source_asset is None:
                source_asset = db.scalar(
                    select(MediaAsset)
                    .join(Clip, Clip.media_id == MediaAsset.id)
                    .where(
                        Clip.track_id == clip.track_id,
                        Clip.start <= clip.start,
                        MediaAsset.project_id == project_id,
                        or_(
                            MediaAsset.kind == "video",
                            MediaAsset.mime.like("video/%"),
                        ),
                    )
                    .order_by(Clip.start.desc())
                    .limit(1)
                )
            if source_asset is None or not (
                source_asset.kind == "video" or str(source_asset.mime).startswith("video/")
            ):
                raise ValueError(
                    "The selected Project element needs a video clip before it on the same layer"
                )

            stack = _workflow_stack.get()
            if linked_workflow_id in stack:
                raise ValueError("Recursive Project workflow execution is not allowed")
            if len(stack) >= 5:
                raise ValueError("Project workflow nesting is limited to 5 levels")

            from app.services.WorkflowExternalEvents import launch_external_event
            child_run = launch_external_event(
                db,
                workflow_id=linked_workflow_id,
                origin="timeline",
                event={"target_clip_client_id": clip.client_id},
                user_id=owner_id,
                project_id=project_id,
                media_id=source_asset.id,
                allow_synthetic_trigger=True,
            )

        from app.services.WorkflowService import process_run
        token = _workflow_stack.set((*stack, linked_workflow_id))
        try:
            process_run(child_run.id)
        finally:
            _workflow_stack.reset(token)

        from app.services.WorkflowExternalEvents import publish_timeline_render
        editor_result = publish_timeline_render(child_run.id)

        with SessionLocal() as db:
            completed = db.get(WorkflowRun, child_run.id)
            if completed is None or completed.state != "completed":
                error = completed.error if completed is not None else "run disappeared"
                raise ValueError(f"Linked workflow failed: {error or 'unknown error'}")
            if not editor_result or type(editor_result.get("media_id")) is not int:
                raise ValueError("Linked workflow completed without a rendered MP4")
            media = db.get(MediaAsset, editor_result["media_id"])
            if media is None:
                raise ValueError("Rendered editor media was not found")

            linked_nodes = json.loads(
                completed.workflow_json
            )

            result = {
                "project": project_data,
                "element": element,
                "linked_workflow": {
                    "workflow_id": linked_workflow_id,
                    "run_id": child_run.id,
                    "status": completed.state,
                },
                "editor": editor_result,
                "video": {
                    "media_id": media.id,
                    "filename": media.name,
                    "mime": media.mime,
                    "size_bytes": media.size_bytes,
                    "video_path": media.disk_path,
                },
                "media_id": media.id,
                "video_path": media.disk_path,
            }


        if settings.get(
            "generate_publication_metadata",
            False,
        ):

            from app.workflows.nodes.publish.PublicationMetadata import (
                generate_metadata,
            )

            result["metadata"] = generate_metadata(
                run_id=child_run.id,
                nodes=linked_nodes,
                language=str(
                    settings.get(
                        "publication_language",
                        "Arabic",
                    )
                ),
            )

        return result
