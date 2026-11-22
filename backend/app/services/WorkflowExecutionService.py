
"""Explicit, append-only CLIPTORA workflow execution API service."""

from __future__ import annotations

import json
from typing import Any

from fastapi import BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.Security import current_user
from app.models import Credential, User, WorkflowRun
from app.http.requests.WorkflowRequest import StartRun
from app.services.WorkflowService import (
    WorkflowService,
    WorkflowDefinition,
    WorkflowSource,
    authorize,
    enqueue_run,
    owner,
    source_location,
    view_run,
    wf_db,
)
from app.workflows.Reuse import STEP_TARGET_KEY
from app.workflows.SourceSelection import select_workflow_source_id
from app.workflows.Validation import execution_nodes, validate_workflow


_ACTIVE = ("queued", "running", "cancelling")
_FINAL = ("completed", "failed", "cancelled")
_RECOVERY = ("resume", "retry_failed", "from_node")


def _view(row: WorkflowRun) -> dict[str, Any]:
    value = view_run(row)

    if hasattr(value, "model_dump"):
        value = value.model_dump()

    if not isinstance(value, dict):
        raise TypeError(
            "Workflow run resource must be a JSON object"
        )

    return {
        **value,
        "execution_mode": row.execution_mode,
        "parent_run_id": row.parent_run_id,
        "target_node_id": row.target_node_id,
    }


class WorkflowExecutionService(WorkflowService):
    """Maintain historical runs; never select recovery sources silently."""

    def _queue(
        self,
        *,
        project_id: int,
        workflow_id: int,
        nodes: list[dict],
        source_id: int | None,
        mode: str,
        parent: WorkflowRun | None,
        target_id: str | None,
        background: BackgroundTasks,
        db: Session,
        user: User,
    ) -> dict[str, Any]:

        definition = owner(
            db,
            WorkflowDefinition,
            workflow_id,
            user.id,
            project_id,
        )

        # Serialize starts for the same workflow.
        db.execute(
            select(WorkflowDefinition.id).where(
                WorkflowDefinition.id == definition.id,
                WorkflowDefinition.user_id == user.id,
                WorkflowDefinition.project_id == project_id,
            ).with_for_update()
        ).scalar_one()

        active = db.scalar(
            select(WorkflowRun).where(
                WorkflowRun.user_id == user.id,
                WorkflowRun.project_id == project_id,
                WorkflowRun.workflow_id == workflow_id,
                WorkflowRun.state.in_(_ACTIVE),
            ).order_by(
                WorkflowRun.id.desc()
            ).limit(1)
        )

        if active is not None:
            raise HTTPException(
                409,
                f"Workflow execution #{active.id} "
                f"is already {active.state}",
            )

        if mode == "step":
            if not target_id:
                raise HTTPException(
                    422,
                    "Execute Step requires target_node_id",
                )

            nodes = execution_nodes(nodes, target_id)

            for node in nodes:
                if node["id"] == target_id:
                    node["settings"] = {
                        **node["settings"],
                        STEP_TARGET_KEY: True,
                    }

        else:
            nodes = validate_workflow(nodes)

            if target_id and target_id not in {
                node["id"] for node in nodes
            }:
                raise HTTPException(
                    422,
                    f"Unknown target node: {target_id}",
                )

        try:
            selected_source = select_workflow_source_id(
                nodes,
                source_id,
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

        if (
            parent is not None
            and selected_source != parent.source_id
        ):
            raise HTTPException(
                422,
                "Parent run media source is different",
            )

        # Preserve the existing credential ownership checks.
        for node in nodes:
            cfg = node.get("settings") or {}
            credential_id = cfg.get("credential_id")

            if credential_id is None:
                continue

            credential = db.scalar(
                select(Credential).where(
                    Credential.id == credential_id,
                    Credential.user_id == user.id,
                )
            )

            if credential is None:
                raise HTTPException(
                    422,
                    f"Credential for node {node['id']} "
                    "is missing or inaccessible",
                )

            kind = node["type"]

            expected = (
                "gemini"
                if (
                    kind in (
                        "ai.gemini",
                        "video.clip_voiceover_sync",
                    )
                    or (
                        kind in ("ai.highlights", "ai.summary")
                        and cfg.get("mode") == "gemini"
                    )
                )
                else "ollama"
                if kind == "ai.ollama"
                else str(cfg.get("provider") or "openai")
                if kind.startswith("ai.")
                else None
            )

            if expected != credential.provider:
                raise HTTPException(
                    422,
                    f"Credential provider does not match "
                    f"node {node['id']}",
                )

        if selected_source is not None:
            source_row = owner(
                db,
                WorkflowSource,
                selected_source,
                user.id,
                project_id,
            )

            try:
                source_location(db, source_row)
            except FileNotFoundError as exc:
                raise HTTPException(
                    422,
                    str(exc),
                ) from exc

        elif any(
            node["type"] in (
                "core.video_source",
                "media.probe",
                "audio.extract",
                "video.render",
            )
            and node.get("when") != "has_video"
            for node in nodes
        ):
            raise HTTPException(
                422,
                "This workflow requires a source video",
            )

        # The mode and parent are persisted atomically
        # with the new run, before it is queued.
        row = WorkflowRun(
            user_id=user.id,
            project_id=project_id,
            workflow_id=workflow_id,
            source_id=selected_source,
            workflow_json=json.dumps(
                nodes,
                ensure_ascii=False,
            ),
            results_json="{}",
            state="queued",
            progress=0,
            execution_mode=mode,
            parent_run_id=parent.id if parent else None,
            target_node_id=target_id,
        )

        db.add(row)
        db.commit()
        db.refresh(row)

        enqueue_run(row, background, db)

        return _view(row)

    def start_run(
        self,
        project_id: int,
        body: StartRun,
        background: BackgroundTasks,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        authorize(db, project_id, user.id)

        definition = owner(
            db,
            WorkflowDefinition,
            body.workflow_id,
            user.id,
            project_id,
        )

        mode = body.execution_mode
        target_id = body.target_node_id
        parent = None

        if mode in _RECOVERY:
            if body.resume_run_id is None:
                raise HTTPException(
                    422,
                    "A previous run is required",
                )

            parent = owner(
                db,
                WorkflowRun,
                body.resume_run_id,
                user.id,
                project_id,
            )

            if parent.workflow_id != definition.id:
                raise HTTPException(
                    422,
                    "Parent run belongs to another workflow",
                )

            if parent.state not in _FINAL:
                raise HTTPException(
                    409,
                    "Parent run is still active",
                )

            if (
                mode == "retry_failed"
                and parent.state not in ("failed", "cancelled")
            ):
                raise HTTPException(
                    409,
                    "Retry Failed requires a failed "
                    "or cancelled run",
                )

            if (
                body.source_id is not None
                and body.source_id != parent.source_id
            ):
                raise HTTPException(
                    422,
                    "Previous run uses a different media source",
                )

            # Recover the historical graph rather than
            # silently switching to a changed definition.
            nodes = json.loads(parent.workflow_json)
            source_id = parent.source_id

        else:
            nodes = json.loads(definition.nodes_json)
            source_id = body.source_id

        try:
            return self._queue(
                project_id=project_id,
                workflow_id=definition.id,
                nodes=nodes,
                source_id=source_id,
                mode=mode,
                parent=parent,
                target_id=target_id,
                background=background,
                db=db,
                user=user,
            )

        except ValueError as exc:
            raise HTTPException(
                422,
                str(exc),
            ) from exc

    def retry_run(
        self,
        project_id: int,
        run_id: int,
        background: BackgroundTasks,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        authorize(db, project_id, user.id)

        previous = owner(
            db,
            WorkflowRun,
            run_id,
            user.id,
            project_id,
        )

        if previous.state not in ("failed", "cancelled"):
            raise HTTPException(
                409,
                "Only failed or cancelled runs can be retried",
            )

        return self.start_run(
            project_id=project_id,
            body=StartRun(
                workflow_id=previous.workflow_id,
                source_id=previous.source_id,
                execution_mode="retry_failed",
                resume_run_id=previous.id,
            ),
            background=background,
            db=db,
            user=user,
        )

    def runs(
        self,
        project_id: int,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        authorize(db, project_id, user.id)

        rows = db.scalars(
            select(WorkflowRun).where(
                WorkflowRun.user_id == user.id,
                WorkflowRun.project_id == project_id,
            ).order_by(
                WorkflowRun.id.desc()
            ).limit(30)
        ).all()

        return [_view(row) for row in rows]

    def run_detail(
        self,
        project_id: int,
        run_id: int,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        authorize(db, project_id, user.id)

        return _view(
            owner(
                db,
                WorkflowRun,
                run_id,
                user.id,
                project_id,
            )
        )
