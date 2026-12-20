
"""CLIPTORA persisted workflow execution job.

The worker uses explicit execution modes and preserves
the existing SQLAlchemy session, ownership checks,
progress callbacks, cancellation and media registration.

The local queue calls RunWorkflowJob.execute(run_id).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from sqlalchemy import select

from app.core.Database import SessionLocal
from app.models import WorkflowRun, WorkflowSource
from app.workflows.utils.Credentials import execution_owner
from app.services.telegram.ExecutionIdentity import execution_identity
from app.services.telegram.ConversationManager import (
    ConversationCancelled,
    ConversationPending,
)
from app.workflows.engine.ExecutionRunner import execute_workflow
from app.workflows.storage.Reuse import STEP_TARGET_KEY

from app.services.WorkflowService import (
    now,
    owner,
    project_dir,
    register_run_media,
    source_location,
)


logger = logging.getLogger("cliptora.workflows.job")

ACTIVE_STATES = {
    "queued",
    "running",
    "cancelling",
}

RECOVERY_MODES = {
    "resume",
    "retry_failed",
    "from_node",
}

SUPPORTED_MODES = {
    "fresh",
    "resume",
    "retry_failed",
    "from_node",
    "step",
}


def _nodes(row: WorkflowRun) -> list[dict]:
    value = json.loads(row.workflow_json)

    if not isinstance(value, list):
        raise ValueError(
            "Workflow snapshot must contain a node array"
        )

    return value


def _execution_mode(
    row: WorkflowRun,
    nodes: list[dict],
) -> tuple[str, str | None]:
    mode = str(
        getattr(row, "execution_mode", None)
        or "fresh"
    ).lower()

    target_id = getattr(
        row,
        "target_node_id",
        None,
    )

    # Compatibility with previously saved Execute Step
    # snapshots. The target marker is stored in node settings.
    step_targets = [
        node["id"]
        for node in nodes
        if (
            isinstance(node, dict)
            and (
                node.get("settings") or {}
            ).get(STEP_TARGET_KEY) is True
        )
    ]

    if len(step_targets) > 1:
        raise ValueError(
            "Multiple Execute Step targets found"
        )

    if step_targets:
        if mode == "fresh":
            mode = "step"

        if mode != "step":
            raise ValueError(
                "Execute Step marker conflicts with "
                f"execution mode {mode}"
            )

        marked = step_targets[0]

        if target_id and target_id != marked:
            raise ValueError(
                "Stored target node does not match "
                "the Execute Step marker"
            )

        target_id = marked

    if mode not in SUPPORTED_MODES:
        raise ValueError(
            f"Unsupported execution mode: {mode}"
        )

    if mode in {"step", "from_node"} and not target_id:
        raise ValueError(
            f"{mode} requires a target node"
        )

    return mode, target_id


def _parent_run(
    session,
    row: WorkflowRun,
    mode: str,
) -> WorkflowRun | None:
    parent_id = getattr(
        row,
        "parent_run_id",
        None,
    )

    if mode not in RECOVERY_MODES:
        if parent_id is not None:
            raise ValueError(
                "This execution mode cannot use "
                "a parent run"
            )
        return None

    if parent_id is None:
        raise ValueError(
            f"{mode} requires a previous run"
        )

    if parent_id == row.id:
        raise ValueError(
            "A run cannot recover itself"
        )

    parent = session.get(
        WorkflowRun,
        parent_id,
    )

    if parent is None:
        raise ValueError(
            "Previous run was not found"
        )

    if (
        parent.user_id != row.user_id
        or parent.project_id != row.project_id
        or parent.workflow_id != row.workflow_id
        or parent.source_id != row.source_id
    ):
        raise ValueError(
            "Previous run does not belong to "
            "the same workflow and source"
        )

    if parent.state in ACTIVE_STATES:
        raise ValueError(
            "Previous run is still active"
        )

    if parent.id >= row.id:
        raise ValueError(
            "Recovery requires an older run"
        )

    return parent


def _step_history(
    session,
    row: WorkflowRun,
) -> list[WorkflowRun]:
    # Execute Step may reuse compatible completed database artifacts.
    # Missing or changed upstream nodes execute normally.
    return list(
        session.scalars(
            select(WorkflowRun).where(
                WorkflowRun.user_id == row.user_id,
                WorkflowRun.project_id == row.project_id,
                WorkflowRun.workflow_id == row.workflow_id,
                WorkflowRun.source_id == row.source_id,
                WorkflowRun.id < row.id,
                WorkflowRun.state.in_(
                    (
                        "completed",
                        "failed",
                        "cancelled",
                    )
                ),
            )
            .order_by(WorkflowRun.id.desc())
            .limit(50)
        ).all()
    )


def process_workflow_run(run_id: int) -> None:
    session = SessionLocal()

    try:
        row = session.get(
            WorkflowRun,
            run_id,
        )

        if row is None or row.state != "queued":
            return

        nodes = _nodes(row)
        mode, target_id = _execution_mode(
            row,
            nodes,
        )

        parent = _parent_run(
            session,
            row,
            mode,
        )

        source: Path | None = None

        if row.source_id is not None:
            source_row = owner(
                session,
                WorkflowSource,
                row.source_id,
                row.user_id,
                row.project_id,
            )

            source = source_location(
                session,
                source_row,
            )

        workspace = (
            project_dir(
                row.user_id,
                row.project_id,
            )
            / "runs"
            / str(row.id)
        )

        previous_runs: list[WorkflowRun] = []

        if mode == "step":
            previous_runs = _step_history(
                session,
                row,
            )

        row.state = "running"
        row.error = None
        row.current_node = None

        session.commit()

        def update(
            progress: int,
            current: str,
            results: dict,
        ) -> None:
            session.refresh(row)

            if row.state == "cancelling":
                return

            row.progress = progress
            row.current_node = current
            row.results_json = json.dumps(
                results,
                ensure_ascii=False,
            )

            session.commit()

        def cancelled() -> bool:
            session.refresh(row)
            return row.state == "cancelling"

        logger.info(
            "Starting workflow run #%s | mode=%s | "
            "parent=%s | target=%s",
            row.id,
            mode,
            parent.id if parent else None,
            target_id,
        )

        with execution_owner(row.user_id), execution_identity(row.id):
            result = execute_workflow(
                nodes=nodes,
                source=source,
                workspace=workspace,
                update=update,
                cancelled=cancelled,
                mode=mode,
                parent_run=parent,
                source_id=row.source_id,
                target_node_id=target_id,
                previous_runs=previous_runs,
            )

        session.refresh(row)

        if row.state == "cancelling":
            row.state = "cancelled"
        else:
            row.state = result["status"]

        if row.state == "completed":
            row.progress = 100

        row.results_json = json.dumps(
            result["nodes"],
            ensure_ascii=False,
        )

        row.current_node = None
        row.finished_at = now()

        session.commit()

        try:
            register_run_media(
                row.user_id,
                row.project_id,
                row.id,
            )
        except Exception:
            logger.exception(
                "Failed to index media for run #%s",
                row.id,
            )

        logger.info(
            "Finished workflow run #%s | state=%s",
            row.id,
            row.state,
        )

    except ConversationPending:
        session.rollback()
        row = session.get(WorkflowRun, run_id)
        if row is not None:
            row.state = "waiting_input"
            row.error = None
            session.commit()

    except ConversationCancelled:
        session.rollback()
        row = session.get(WorkflowRun, run_id)
        if row is not None:
            row.state = "cancelled"
            row.error = None
            row.finished_at = now()
            session.commit()

    except Exception as exc:
        logger.exception(
            "Workflow run #%s failed",
            run_id,
        )

        session.rollback()

        row = session.get(
            WorkflowRun,
            run_id,
        )

        if row is not None:
            row.state = "failed"
            row.error = str(exc)[:1500]
            row.finished_at = now()

            session.commit()

    finally:
        session.close()


class RunWorkflowJob:
    """Execute a persisted CLIPTORA workflow run."""

    def execute(self, run_id: int) -> None:
        process_workflow_run(run_id)
