
"""Explicit, append-only CLIPTORA workflow execution API service."""

from __future__ import annotations

import json
import hashlib
import sqlite3
import time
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
    owned_definition,
    source_location,
    view_run,
    wf_db,
    process_run,
    root_dir,
)
from app.workflows.storage.Reuse import STEP_TARGET_KEY, without_step_markers
from app.workflows.utils.SourceSelection import select_workflow_source_id
from app.workflows.engine.Validation import execution_nodes, validate_workflow


_ACTIVE = ("queued", "running", "waiting_input", "cancelling")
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

        definition = owned_definition(
            db, workflow_id, user.id, project_id
        )

        # Serialize starts for the same workflow.
        db.execute(
            select(WorkflowDefinition.id).where(
                WorkflowDefinition.id == definition.id,
                WorkflowDefinition.user_id == user.id,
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
            nodes = without_step_markers(
                validate_workflow(nodes)
            )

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

            from app.workflows.utils.Credentials import provider_for_node
            expected = provider_for_node(node)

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

        definition = owned_definition(
            db, body.workflow_id, user.id, project_id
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
            from app.services.WorkflowFormOptions import validate_run_form

            if mode not in _RECOVERY:

                # Never trust a submission stored in the
                # editable workflow definition.
                for node in nodes:
                    cfg = node.get("settings") or {}
                    cfg.pop("__cliptora_form_submission", None)

                if mode == "step":
                    nodes = execution_nodes(nodes, target_id)

                form_nodes = [
                    node for node in nodes
                    if node.get("type") == "core.form_trigger"
                ]

                if len(form_nodes) > 1:
                    raise ValueError(
                        "Only one Form Trigger is supported per execution."
                    )

                if body.form_values is not None and not form_nodes:
                    raise ValueError(
                        "This execution has no Form Trigger."
                    )

                if form_nodes:
                    form = form_nodes[0]
                    cfg = form.get("settings") or {}

                    if form.get("depends_on"):
                        raise ValueError(
                            "Form Trigger must be a root node."
                        )

                    if cfg.get("enabled") is False:
                        raise ValueError(
                            "Form Trigger is disabled."
                        )

                    if body.form_values is not None:
                        encoded = json.dumps(
                            body.form_values,
                            ensure_ascii=False,
                            allow_nan=False,
                        )

                        if len(encoded.encode("utf-8")) > 100000:
                            raise ValueError(
                                "Form submission is too large."
                            )

                        values = validate_run_form(
                            cfg.get("fields", []),
                            body.form_values,
                            db, user.id, project_id,
                        )

                        cfg["__cliptora_form_submission"] = {
                            "values": values,
                        }

                    elif cfg.get("test_mode") is True:
                        cfg["test_values"] = validate_run_form(
                            cfg.get("fields", []),
                            cfg.get("test_values", {}),
                            db, user.id, project_id,
                        )

                    else:
                        raise ValueError(
                            "Complete the form before starting the workflow."
                        )

                    form["settings"] = cfg
                    form["cache"] = False
                    form["retry_limit"] = 0

            elif body.form_values is not None:
                raise ValueError(
                    "Recovery cannot replace the original form submission."
                )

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

    def skip_waiting_input(
        self,
        project_id: int,
        run_id: int,
        background: BackgroundTasks,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        authorize(db, project_id, user.id)
        run = owner(db, WorkflowRun, run_id, user.id, project_id)
        if run.state != "waiting_input":
            raise HTTPException(409, "Run is not waiting for Telegram input")

        try:
            nodes = json.loads(run.workflow_json or "[]")
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise HTTPException(422, "Run workflow snapshot is invalid") from exc
        credential_id = next((
            (node.get("settings") or {}).get("credential_id")
            for node in nodes
            if isinstance(node, dict)
            and str(node.get("type") or "").startswith(("core.telegram", "telegram."))
            and type((node.get("settings") or {}).get("credential_id")) is int
        ), None)
        if credential_id is None:
            raise HTTPException(422, "Run has no Telegram credential")

        from app.services.CredentialService import CredentialService
        secret = CredentialService().resolve(db, user.id, credential_id, "telegram")
        token = str(secret.get("bot_token") or "")
        key = hashlib.sha256(token.encode("utf-8")).hexdigest()[:24]
        queue_path = root_dir() / "telegram" / f"trigger_queue_{key}.sqlite3"
        if not queue_path.is_file():
            raise HTTPException(409, "Telegram conversation queue is unavailable")

        response = json.dumps({"text": "skip", "value": "skip", "source": "web"})
        with sqlite3.connect(queue_path, timeout=30) as queue:
            pending = queue.execute(
                "SELECT id FROM conversations WHERE run_id=? AND response_json IS NULL "
                "ORDER BY created_at DESC LIMIT 1",
                (run.id,),
            ).fetchone()
            if pending is None:
                raise HTTPException(409, "Run has no skippable pending question")
            changed = queue.execute(
                "UPDATE conversations SET response_json=? "
                "WHERE id=? AND response_json IS NULL",
                (response, pending[0]),
            )
            if changed.rowcount != 1:
                raise HTTPException(409, "Pending question was already answered")
            queue.execute(
                "INSERT INTO conversation_messages "
                "(conversation_id,direction,payload_json,created_at) VALUES (?,?,?,?)",
                (pending[0], "incoming", response, time.time()),
            )
            queue.commit()

        run.state = "queued"
        run.error = None
        db.commit()
        db.refresh(run)
        background.add_task(process_run, run.id)
        return _view(run)

    def runs(
        self,
        project_id: int,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
        summary: bool = False,
    ):
        authorize(db, project_id, user.id)

        query = select(WorkflowRun).where(
            WorkflowRun.user_id == user.id,
            WorkflowRun.project_id == project_id,
        ).order_by(WorkflowRun.id.desc()).limit(30)
        if summary:
            # The workspace needs no node results or serialized workflow snapshots.
            columns = query.with_only_columns(
                WorkflowRun.id, WorkflowRun.workflow_id, WorkflowRun.state, WorkflowRun.created_at,
            )
            return [
                {"id": row.id, "workflow_id": row.workflow_id, "state": row.state,
                 "created_at": row.created_at.isoformat() if row.created_at else None}
                for row in db.execute(columns)
            ]
        return [_view(row) for row in db.scalars(query)]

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
