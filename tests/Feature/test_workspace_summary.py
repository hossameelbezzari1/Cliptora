from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.core.Database import Base
from app.http.requests.AuthRequest import RegisterIn
from app.http.requests.UserRequest import ProfileIn
from app.models import Project, User, WorkflowRun
from app.services.WorkflowExecutionService import WorkflowExecutionService


@pytest.mark.parametrize("name", ["  ", " a "])
def test_name_length_is_checked_after_trimming(name):
    with pytest.raises(ValidationError):
        ProfileIn(display_name=name)
    with pytest.raises(ValidationError):
        RegisterIn(display_name=name, email="qa@example.test",
                   password="valid-pass", password_confirmation="valid-pass")


def test_only_the_name_is_trimmed():
    password = "  example password  "
    request = RegisterIn(display_name="  Video editor  ", email="qa@example.test",
                         password=password, password_confirmation=password)
    assert request.display_name == "Video editor"
    assert request.password == password


def test_workspace_run_summary_is_scoped_and_does_not_load_node_payloads():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[User.__table__, Project.__table__, WorkflowRun.__table__])
    service = WorkflowExecutionService()
    user = SimpleNamespace(id=1)
    with Session(engine) as db:
        db.add(Project(id=1, owner_id=1, name="Workspace"))
        for number in range(1, 34):
            db.add(WorkflowRun(
                id=number, user_id=2 if number == 33 else 1, project_id=2 if number == 32 else 1,
                workflow_id=4, workflow_json="[]", state="completed", results_json='{"node":{"state":"completed"}}',
            ))
        db.commit()

        statements = []

        @event.listens_for(engine, "before_cursor_execute")
        def record_sql(_conn, _cursor, statement, *_args):
            statements.append(statement)

        rows = service.runs(1, db, user, summary=True)
        assert [row["id"] for row in rows] == list(range(31, 1, -1))
        assert set(rows[0]) == {"id", "workflow_id", "state", "created_at"}
        assert all("results_json" not in sql and "workflow_json" not in sql for sql in statements)
        with pytest.raises(HTTPException) as denied:
            service.runs(1, db, SimpleNamespace(id=2), summary=True)
        assert denied.value.status_code == 404

        detailed = service.runs(1, db, user)
        assert detailed[0]["results"]["node"]["state"] == "completed"
        assert rows == [{key: row[key] for key in rows[0]} for row in detailed]
