
"""Authenticated CLIPTORA node artifact API."""

from __future__ import annotations

import json
import re

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.Security import current_user
from app.models import User, WorkflowRun
from app.services.WorkflowService import (
    authorize,
    owner,
    project_dir,
    wf_db,
)
from app.services.WorkflowAudioPreview import refresh_audio_urls
from app.workflows.storage.WorkflowArtifactStore import (
    load_artifact,
    node_records,
)


router = APIRouter(tags=["Workflow Artifacts"])

NODE_ID_PATTERN = re.compile(
    r"[A-Za-z][A-Za-z0-9_-]{0,47}\Z"
)


def get_owned_run(
    project_id: int,
    run_id: int,
    db: Session,
    user: User,
) -> WorkflowRun:
    authorize(db, project_id, user.id)

    return owner(
        db,
        WorkflowRun,
        run_id,
        user.id,
        project_id,
    )


@router.get(
    "/workflows/{project_id}/runs/{run_id}/artifacts/{node_id}"
)
def read_node_artifact(
    project_id: int,
    run_id: int,
    node_id: str,
    db: Session = Depends(wf_db),
    user: User = Depends(current_user),
):
    run = get_owned_run(project_id, run_id, db, user)

    if NODE_ID_PATTERN.fullmatch(node_id) is None:
        raise HTTPException(422, "Invalid node identifier")

    try:
        value = load_artifact(
            run_id=run.id,
            node_id=node_id,
            user_id=user.id,
            project_id=project_id,
        )
    except ValueError as exc:
        raise HTTPException(
            409, "Stored artifact integrity check failed"
        ) from exc

    if value is not None:
        workspace = (
            project_dir(user.id, project_id)
            / "runs"
            / str(run_id)
        )
        value = refresh_audio_urls(
            value,
            workspace,
            project_id,
            run_id,
        )
        return JSONResponse(
            value,
            headers={"Cache-Control": "private, no-store"},
        )

    # Read-only compatibility for historical disk-backed runs.
    path = (
        project_dir(user.id, project_id)
        / "runs"
        / str(run_id)
        / f"{node_id}.json"
    )

    if not path.is_file() or path.is_symlink():
        raise HTTPException(404, "Artifact is not available")

    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HTTPException(
            404, "Historical artifact is invalid"
        ) from exc

    if not isinstance(value, dict):
        raise HTTPException(404, "Artifact is not a JSON object")

    value = refresh_audio_urls(
        value,
        path.parent,
        project_id,
        run_id,
    )

    return JSONResponse(
        value,
        headers={"Cache-Control": "private, no-store"},
    )


@router.get(
    "/workflows/{project_id}/runs/{run_id}/node-artifacts"
)
def list_node_artifacts(
    project_id: int,
    run_id: int,
    db: Session = Depends(wf_db),
    user: User = Depends(current_user),
):
    run = get_owned_run(project_id, run_id, db, user)

    return {
        "run_id": run.id,
        "artifacts": node_records(
            run_id=run.id,
            user_id=user.id,
            project_id=project_id,
        ),
    }
