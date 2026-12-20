from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.Database import Base
from app.http.requests.WorkflowRequest import WorkflowEditBody
from app.models import Project, User, WorkflowDefinition, WorkflowProjectLink, WorkflowVersion
from app.services.WorkflowService import WorkflowService


def _database() -> tuple[Session, WorkflowDefinition]:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[
        User.__table__, Project.__table__, WorkflowDefinition.__table__,
        WorkflowProjectLink.__table__, WorkflowVersion.__table__,
    ])
    db = Session(engine, expire_on_commit=False)
    user = User(id=1, email="history@example.test", display_name="History", password_hash="test")
    project = Project(id=1, owner_id=1, name="History")
    workflow = WorkflowDefinition(
        id=1, user_id=1, project_id=1, name="Original", nodes_json="[]", current_version=1,
    )
    db.add_all([user, project, workflow])
    db.flush()
    db.add(WorkflowProjectLink(workflow_id=1, project_id=1, user_id=1))
    db.add(WorkflowVersion(
        workflow_id=1, user_id=1, project_id=1, version=1,
        name="Original", action_label="Created workflow", nodes_json="[]",
    ))
    db.commit()
    return db, workflow


def _count(db: Session) -> int:
    return int(db.scalar(select(func.count()).select_from(WorkflowVersion)) or 0)


def test_undo_and_redo_move_database_cursor_without_new_history_rows():
    db, _workflow = _database()
    service = WorkflowService()
    user = SimpleNamespace(id=1)

    edited = service.record_definition_edit(
        1, 1, WorkflowEditBody(
            name="Edited", nodes=[], action_label="Typed workflow name “Edited”",
        ), db, user,
    )
    assert edited["cursor"] == 2
    assert _count(db) == 2

    undone = service.move_definition_edit_history(1, 1, "undo", db, user)
    assert undone["cursor"] == 1
    assert undone["definition"]["name"] == "Original"
    assert undone["can_redo"] is True
    assert _count(db) == 2

    redone = service.move_definition_edit_history(1, 1, "redo", db, user)
    assert redone["cursor"] == 2
    assert redone["definition"]["name"] == "Edited"
    assert _count(db) == 2


def test_new_edit_after_undo_replaces_only_the_redo_branch():
    db, _workflow = _database()
    service = WorkflowService()
    user = SimpleNamespace(id=1)

    service.record_definition_edit(
        1, 1, WorkflowEditBody(name="First", nodes=[], action_label="First edit"), db, user,
    )
    service.move_definition_edit_history(1, 1, "undo", db, user)
    replaced = service.record_definition_edit(
        1, 1, WorkflowEditBody(name="Second", nodes=[], action_label="Second edit"), db, user,
    )

    labels = db.scalars(select(WorkflowVersion.action_label).order_by(WorkflowVersion.version)).all()
    assert labels == ["Created workflow", "Second edit"]
    assert replaced["cursor"] == 2
    assert replaced["can_redo"] is False
    assert _count(db) == 2


def test_selecting_an_edit_moves_cursor_without_creating_an_entry():
    db, _workflow = _database()
    service = WorkflowService()
    user = SimpleNamespace(id=1)
    service.record_definition_edit(
        1, 1, WorkflowEditBody(name="Second", nodes=[], action_label="Second"), db, user,
    )
    service.record_definition_edit(
        1, 1, WorkflowEditBody(name="Third", nodes=[], action_label="Third"), db, user,
    )

    selected = service.set_definition_edit_cursor(1, 1, 1, db, user)
    assert selected["cursor"] == 1
    assert selected["definition"]["name"] == "Original"
    assert selected["can_redo"] is True
    assert _count(db) == 3
