"""Integration tests for realtime Workflow WebSocket endpoint (`/api/v1/workflows/{project_id}/ws`)."""

from __future__ import annotations

import json
import threading
import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.Database import SessionLocal
from app.core.Security import SESSION_COOKIE, new_session
from app.models import Project, User, WorkflowRun
from app.services.WorkflowRealtime import workflow_realtime
from bootstrap.app import app


def _seed_user_and_project() -> tuple[int, int, str]:
    with SessionLocal() as db:
        user = db.query(User).first()
        assert user is not None, "Expected at least one user in database"
        project = db.query(Project).filter(Project.owner_id == user.id).first()
        assert project is not None, "Expected at least one project for user"
        token = new_session(db, user)
        return user.id, project.id, token


def test_workflow_ws_rejects_unauthenticated() -> None:
    _, project_id, _ = _seed_user_and_project()
    client = TestClient(app)
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(f"/api/v1/workflows/{project_id}/ws"):
            pass
    assert exc_info.value.code == 4401


def test_workflow_ws_streams_snapshot_ping_and_cross_process_run_updates() -> None:
    user_id, project_id, token = _seed_user_and_project()
    client = TestClient(app)
    created_run_id: int | None = None

    try:
        with client.websocket_connect(
            f"/api/v1/workflows/{project_id}/ws",
            cookies={SESSION_COOKIE: token},
        ) as ws:
            snapshot = ws.receive_json()
            assert snapshot["type"] == "snapshot"
            assert snapshot["project_id"] == project_id
            assert isinstance(snapshot["runs"], list)

            # Verify ping -> pong
            ws.send_json({"type": "ping"})
            pong = ws.receive_json()
            assert pong["type"] == "pong"

            # Simulate an external CLI / Telegram process creating & updating a run in DB
            def external_cli_worker() -> None:
                nonlocal created_run_id
                time.sleep(0.05)
                with SessionLocal() as db:
                    row = WorkflowRun(
                        user_id=user_id,
                        project_id=project_id,
                        workflow_id=8,
                        workflow_json="[]",
                        state="running",
                        progress=25,
                        current_node="import_media",
                        results_json=json.dumps({"import_media": {"state": "running", "progress": 25}}),
                    )
                    db.add(row)
                    db.commit()
                    db.refresh(row)
                    created_run_id = row.id
                workflow_realtime.notify(project_id, created_run_id)

                time.sleep(0.15)
                with SessionLocal() as db:
                    row = db.get(WorkflowRun, created_run_id)
                    assert row is not None
                    row.state = "completed"
                    row.progress = 100
                    row.current_node = "render_remix"
                    row.results_json = json.dumps({"render_remix": {"state": "completed", "progress": 100}})
                    db.commit()
                workflow_realtime.notify(project_id, created_run_id)

            worker = threading.Thread(target=external_cli_worker, daemon=True)
            worker.start()

            msg1 = ws.receive_json()
            assert msg1["type"] == "run_update"
            assert msg1["is_new"] is True
            assert msg1["run"]["state"] == "running"
            assert msg1["run"]["current_node"] == "import_media"
            assert msg1["run"]["progress"] == 25

            msg2 = ws.receive_json()
            assert msg2["type"] == "run_update"
            assert msg2["is_new"] is False
            assert msg2["run"]["id"] == msg1["run"]["id"]
            assert msg2["run"]["state"] == "completed"
            assert msg2["run"]["current_node"] == "render_remix"
            assert msg2["run"]["progress"] == 100

            worker.join(timeout=5)
    finally:
        if created_run_id is not None:
            with SessionLocal() as db:
                row = db.get(WorkflowRun, created_run_id)
                if row is not None:
                    db.delete(row)
                    db.commit()
