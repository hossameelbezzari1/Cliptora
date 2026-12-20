import asyncio
import json
from io import BytesIO
from pathlib import Path

import pytest
from fastapi import HTTPException, UploadFile
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from starlette.datastructures import Headers

from app.core.Database import Base
from app.models import MediaAsset, Project, User, WorkflowDefinition, WorkflowFormDraft, WorkflowProjectLink
from app.services.MediaService import MediaService
from app.services.WorkflowFormDrafts import load_draft, save_draft
from app.services.WorkflowFormOptions import validate_run_form
from app.workflows.nodes.FormTrigger import validate_submission


FIELDS = [
    {"name": "title", "type": "text", "required": True},
    {"name": "url", "type": "url"},
    {"name": "count", "type": "number"},
    {"name": "active", "type": "checkbox"},
    {"name": "api_key", "type": "text"},
    {"name": "video", "type": "video"},
    {"name": "cover", "type": "image"},
    {"name": "document", "type": "file"},
]
SCOPE = (1, 5, 8, "trigger")


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPTORA_MEDIA_ROOT", str(tmp_path))
    engine = create_engine("sqlite://")
    tables = [User, Project, WorkflowDefinition, WorkflowProjectLink, WorkflowFormDraft, MediaAsset]
    Base.metadata.create_all(engine, tables=[model.__table__ for model in tables])
    with Session(engine) as session:
        session.add(User(id=1, email="draft@example.test", display_name="Draft", password_hash="test"))
        session.add_all(Project(id=i, owner_id=1, name="Project") for i in (5, 6))
        nodes = [{"id": name, "type": "core.form_trigger", "settings": {"fields": FIELDS}}
                 for name in ("trigger", "other")]
        session.add(WorkflowDefinition(id=8, user_id=1, project_id=5, name="Test", nodes_json=json.dumps(nodes)))
        session.add_all(WorkflowProjectLink(workflow_id=8, project_id=i, user_id=1) for i in (5, 6))
        session.commit()
        yield session


def test_partial_drafts_are_private_and_independent_of_workflow_history(db):
    original = db.get(WorkflowDefinition, 8).nodes_json
    values = {"title": "", "url": "https:/", "count": 0, "active": False}
    save_draft(db, *SCOPE, {**values, "api_key": "secret", "removed": "old"})
    db.expire_all()
    assert load_draft(db, *SCOPE) == values
    assert set(db.scalar(select(WorkflowFormDraft)).fields) == set(values)
    assert db.get(WorkflowDefinition, 8).nodes_json == original
    assert load_draft(db, 1, 6, 8, "trigger") == {}
    assert load_draft(db, 1, 5, 8, "other") == {}
    for scope in [(2, 5, 8, "trigger"), (1, 5, 9, "trigger"), (1, 5, 8, "missing")]:
        with pytest.raises(HTTPException) as error:
            load_draft(db, *scope)
        assert error.value.status_code == 404
        with pytest.raises(HTTPException):
            save_draft(db, *scope, {})
    save_draft(db, *SCOPE, {"title": "قصة", "count": None})
    definition = db.get(WorkflowDefinition, 8)
    nodes = json.loads(original)
    nodes[0]["settings"]["fields"][2]["type"] = "text"
    definition.nodes_json = json.dumps(nodes)
    db.commit()
    assert load_draft(db, *SCOPE) == {"title": "قصة"}
    save_draft(db, *SCOPE, {})
    assert db.scalar(select(WorkflowFormDraft)) is None


def upload(db, name, mime, project_id=5, generic=False):
    service = MediaService()
    method = service.upload_form_file if generic else service.upload
    file = UploadFile(BytesIO(b"test file"), filename=name, headers=Headers({"content-type": mime}))
    return asyncio.run(method(file, db.get(Project, project_id), db))


def test_upload_ids_are_hydrated_from_storage_and_reusable_without_reupload(db):
    video = upload(db, "movie.mp4", "video/mp4")
    cover = upload(db, "cover.png", "image/png")
    document = upload(db, "script.pdf", "application/pdf", generic=True)
    save_draft(db, *SCOPE, {
        "title": "Film", "video": {"media_id": video.id, "name": "forged"},
        "cover": {"media_id": cover.id}, "document": {"media_id": document.id},
    })
    stored = db.scalar(select(WorkflowFormDraft)).fields
    assert stored["document"] == {"media_id": document.id, "kind": "file"}
    values = load_draft(db, *SCOPE)
    assert values["video"]["name"] == "movie.mp4"
    assert values["cover"]["mime"] == "image/png"
    assert values["document"]["name"] == "script.pdf"
    assert "disk_path" not in values["document"]
    submitted = validate_run_form(FIELDS, values, db, 1, 5)
    assert validate_submission(FIELDS, submitted)["document"] == values["document"]
    service = MediaService()
    response = service.download(document.id, db, db.get(User, 1))
    assert response.headers["content-disposition"].startswith("attachment")
    assert Path(response.path).read_bytes() == b"test file"
    assert document not in service.listing(db.get(Project, 5), db)

    Path(cover.disk_path).unlink()
    db.delete(video)
    db.commit()
    assert load_draft(db, *SCOPE) == {"title": "Film", "document": values["document"]}
    with pytest.raises(ValueError, match="no longer available"):
        validate_run_form(FIELDS, values, db, 1, 5)
    save_draft(db, *SCOPE, {})
    assert Path(document.disk_path).is_file()


def test_rejects_wrong_project_kind_and_invalid_values_without_overwriting(db):
    foreign = upload(db, "video.mp4", "video/mp4", project_id=6)
    image = upload(db, "image.png", "image/png")
    save_draft(db, *SCOPE, {"title": "kept"})
    for values in [
        {"video": {"media_id": foreign.id}}, {"video": {"media_id": image.id}},
        {"video": {"media_id": True}}, {"video": "local path"}, {"count": False},
        {"title": "a" * 20001}, {"active": 0},
    ]:
        with pytest.raises(HTTPException) as error:
            save_draft(db, *SCOPE, values)
        assert error.value.status_code == 422
        db.rollback()
        assert load_draft(db, *SCOPE) == {"title": "kept"}
