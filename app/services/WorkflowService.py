"""Authenticated, project-owned workflow definitions, media sources and runs.

Connect to app.main using:
 from app.http.controllers.WorkflowController import router as workflow_router
 app.include_router(workflow_router, prefix="/api/v1")

Tables are created explicitly and use shared SQLAlchemy metadata.
For deployment, review database/migrations.
"""

from __future__ import annotations

from app.workflows.utils.SourceSelection import select_workflow_source_id
from app.workflows.storage.MediaStorage import (
    project_media_dir,
    resolve_stored_path,
    run_media_dir,
    to_portable_path,
    workflows_root,
)

import json

import os

import re

import shutil

import uuid

from datetime import datetime, timezone

from pathlib import Path

from threading import Lock

from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile

from fastapi.responses import FileResponse

from pydantic import BaseModel, Field

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, delete, inspect, select, text

from sqlalchemy.dialects.mysql import LONGTEXT

from sqlalchemy.orm import Mapped, Session, mapped_column

from app.core.Config import settings as app_settings

from app.core.Database import Base, SessionLocal, engine, get_db

from app.core.Security import current_user

from app.models import MediaAsset, Project, User, WorkflowFormDraft

from app.workflows.engine.Validation import execution_nodes, validate_workflow
from app.workflows.engine.Catalog import preset_templates, tool_catalog
from app.helpers.Media import probe
from app.workflows.engine.Engine import run_graph
from app.workflows.storage.Reuse import STEP_TARGET_KEY, collect_reusable_outputs
from app.workflows.utils.Credentials import execution_owner
from app.workflows.runtime.browser.BrowserDevSession import browser_dev_sessions
from app.services.WorkflowRealtime import workflow_realtime

_schema_lock = Lock()

_schema_ready = False

def now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)

def root_dir() -> Path:
    return workflows_root()

def project_dir(user_id: int, project_id: int) -> Path:
    folder = root_dir() / str(user_id) / str(project_id)
    folder.mkdir(parents=True, exist_ok=True)
    return folder

def ensure_schema() -> None:
    global _schema_ready
    if _schema_ready:
        return
    with _schema_lock:
        if _schema_ready:
            return
        try:
            tables = [
                WorkflowDefinition.__table__,
                WorkflowProjectLink.__table__,
                WorkflowFormDraft.__table__,
                WorkflowSource.__table__,
                WorkflowRun.__table__,
                WorkflowVersion.__table__,
            ]
            Base.metadata.create_all(bind=engine, tables=tables, checkfirst=True)
            columns = {column["name"] for column in inspect(engine).get_columns("workflow_definitions")}
            if "current_version" not in columns:
                with engine.begin() as connection:
                    connection.execute(text("ALTER TABLE workflow_definitions ADD COLUMN current_version INT NOT NULL DEFAULT 1"))
            version_columns = {column["name"] for column in inspect(engine).get_columns("workflow_versions")}
            if "action_label" not in version_columns:
                with engine.begin() as connection:
                    connection.execute(text(
                        "ALTER TABLE workflow_versions "
                        "ADD COLUMN action_label VARCHAR(160) NOT NULL DEFAULT 'Edited workflow'"
                    ))
            source_columns = {column["name"] for column in inspect(engine).get_columns("workflow_sources")}
            if "media_id" not in source_columns:
                with engine.begin() as connection:
                    connection.execute(text("ALTER TABLE workflow_sources ADD COLUMN media_id INT NULL"))
            for table in tables:
                if not inspect(engine).has_table(table.name):
                    raise RuntimeError(f"Missing table {table.name}")
            # Existing definitions were project-owned. Backfill one link for
            # each row so the migration is lossless and immediately usable.
            with SessionLocal() as session:
                existing = {
                    (workflow_id, project_id)
                    for workflow_id, project_id in session.execute(
                        select(
                            WorkflowProjectLink.workflow_id,
                            WorkflowProjectLink.project_id,
                        )
                    )
                }
                projects = {
                    (project_id, owner_id)
                    for project_id, owner_id in session.execute(
                        select(Project.id, Project.owner_id)
                    )
                }
                for definition in session.scalars(
                    select(WorkflowDefinition)
                ):
                    key = (definition.id, definition.project_id)
                    if (
                        key not in existing
                        and (definition.project_id, definition.user_id) in projects
                    ):
                        session.add(WorkflowProjectLink(
                            workflow_id=definition.id,
                            project_id=definition.project_id,
                            user_id=definition.user_id,
                        ))
                session.commit()
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Workflow DB unavailable. Start MySQL and check DATABASE_URL / cliptora_v2") from exc
        _schema_ready = True

def wf_db(db: Session = Depends(get_db)) -> Session:
    ensure_schema()
    return db

def authorize(db: Session, project_id: int, user_id: int) -> None:
    WorkflowRepository(db).authorize(project_id, user_id)


def owner(db: Session, model: Any, identifier: int, user_id: int, project_id: int):
    return WorkflowRepository(db).owned(model, identifier, user_id, project_id)


def owned_definition(
    db: Session,
    identifier: int,
    user_id: int,
    project_id: int,
) -> WorkflowDefinition:
    """Authorize a workflow through its project link, not its legacy owner."""
    row = db.scalar(
        select(WorkflowDefinition)
        .join(
            WorkflowProjectLink,
            WorkflowProjectLink.workflow_id == WorkflowDefinition.id,
        )
        .where(
            WorkflowDefinition.id == identifier,
            WorkflowDefinition.user_id == user_id,
            WorkflowProjectLink.user_id == user_id,
            WorkflowProjectLink.project_id == project_id,
        )
    )
    if row is None:
        raise HTTPException(404, "Workflow not found in this project")
    return row


def sync_definition_projects(
    db: Session,
    row: WorkflowDefinition,
    project_ids: list[int],
) -> None:
    target = set(project_ids)
    owned = set(db.scalars(
        select(Project.id).where(
            Project.owner_id == row.user_id,
            Project.id.in_(target),
        )
    ).all())
    if owned != target:
        raise HTTPException(404, "One or more projects were not found")

    current = {
        link.project_id: link
        for link in list(row.project_links)
    }
    for project_id, link in current.items():
        if project_id not in target:
            db.delete(link)
    for project_id in target - current.keys():
        db.add(WorkflowProjectLink(
            workflow_id=row.id,
            project_id=project_id,
            user_id=row.user_id,
        ))
    if row.project_id not in target:
        row.project_id = min(target)


def referenced_project_ids(nodes: list[dict[str, Any]]) -> set[int]:
    """Projects explicitly selected by project-aware workflow nodes."""
    result: set[int] = set()
    for node in nodes:
        if not isinstance(node, dict) or node.get("type") not in {
            "core.project_context",
        }:
            continue
        project_id = (node.get("settings") or {}).get("project_id")
        if type(project_id) is int and project_id > 0:
            result.add(project_id)
    return result


def view_definition(row):
    return WorkflowResource.definition(row)


def snapshot(db: Session, row: WorkflowDefinition, action_label: str = "Edited workflow") -> None:
    WorkflowRepository(db).snapshot(row, action_label)


def view_source(row):
    return WorkflowResource.source(row)


def view_run(row):
    return WorkflowResource.run(row)


def source_location(db: Session, row: WorkflowSource) -> Path:
    """Use Media Library first; support legacy workflow sources."""

    if row.media_id is not None:
        media = db.get(MediaAsset, row.media_id)

        if media is not None and media.project_id == row.project_id:
            candidate = resolve_stored_path(media.disk_path).resolve()
            owned = project_media_dir(
                row.user_id, row.project_id
            ).resolve()

            if candidate.is_relative_to(owned) and candidate.is_file():
                return candidate

    name = Path(str(row.stored_name)).name

    if not name or name != row.stored_name:
        raise FileNotFoundError("Invalid source filename")

    candidates = [
        project_media_dir(
            row.user_id, row.project_id
        ) / "workflow-sources" / name,
        root_dir()
        / str(row.user_id)
        / str(row.project_id)
        / "sources"
        / name,
    ]

    for path in candidates:
        if path.is_file():
            return path.resolve()

    raise FileNotFoundError(
        f"Workflow source #{row.id} is missing"
    )


def register_run_media(
    user_id: int,
    project_id: int,
    run_id: int
) -> None:
    """Register generated files in the existing Media Library."""

    import mimetypes

    folder = (
        project_media_dir(user_id, project_id)
        / "workflow-runs"
        / str(run_id)
    )

    if not folder.is_dir():
        return

    kinds = {
        ".mp4": "video",
        ".mov": "video",
        ".mkv": "video",
        ".webm": "video",
        ".m4v": "video",
        ".png": "image",
        ".jpg": "image",
        ".jpeg": "image",
        ".webp": "image",
        ".gif": "image",
        ".svg": "image",
        ".wav": "audio",
        ".mp3": "audio",
        ".m4a": "audio",
        ".flac": "audio",
        ".mka": "audio",
        ".ogg": "audio",
        ".aac": "audio",
    }

    with SessionLocal() as db:
        for path in folder.rglob("*"):
            if not path.is_file() or path.is_symlink():
                continue

            kind = kinds.get(path.suffix.lower())

            if kind is None:
                continue

            size = path.stat().st_size

            if not 0 < size <= 2147483647:
                continue

            portable = to_portable_path(path)
            absolute = str(path.resolve())

            existing = db.scalar(
                select(MediaAsset.id).where(
                    MediaAsset.project_id == project_id,
                    MediaAsset.disk_path.in_((portable, absolute)),
                )
            )

            if existing is not None:
                continue

            mime = (
                mimetypes.guess_type(path.name)[0]
                or "application/octet-stream"
            )

            db.add(
                MediaAsset(
                    project_id=project_id,
                    name=f"Workflow {run_id} - {path.name}"[:255],
                    kind=kind,
                    mime=mime,
                    disk_path=portable,
                    size_bytes=size,
                    created_at=now(),
                )
            )

        db.commit()


def process_run(run_id: int) -> None:
    session = SessionLocal()
    try:
        row = session.get(WorkflowRun, run_id)
        if not row or row.state != "queued":
            return
        row.state = "running"
        session.commit()
        workflow_realtime.notify(row.project_id, row.id)
        source = None
        if row.source_id is not None:
            item = owner(session, WorkflowSource, row.source_id, row.user_id, row.project_id)
            source = source_location(session, item)
        workspace = project_dir(row.user_id, row.project_id) / "runs" / str(run_id)

        previous_runs = session.scalars(
            select(WorkflowRun).where(
                WorkflowRun.user_id == row.user_id,
                WorkflowRun.project_id == row.project_id,
                WorkflowRun.workflow_id == row.workflow_id,
                WorkflowRun.source_id == row.source_id,
                WorkflowRun.id < row.id,
                WorkflowRun.state.in_((
                    "completed", "failed", "cancelled"
                )),
            ).order_by(
                WorkflowRun.id.desc()
            ).limit(50)
        ).all()

        reusable = collect_reusable_outputs(
            json.loads(row.workflow_json),
            previous_runs,
            workspace,
            row.source_id,
            source=source,
        )

        def update(progress: int, current: str, results: dict) -> None:
            session.refresh(row)
            if row.state == "cancelling":
                return
            row.progress = progress
            row.current_node = current
            row.results_json = json.dumps(results, ensure_ascii=False)
            session.commit()
            workflow_realtime.notify(row.project_id, row.id)

        def cancelled() -> bool:
            session.refresh(row)
            return row.state == "cancelling"

        from app.services.telegram.ExecutionIdentity import execution_identity
        from app.services.telegram.ConversationManager import (
            ConversationCancelled,
            ConversationPending,
        )
        try:
            with execution_owner(row.user_id), execution_identity(row.id):
                output = run_graph(json.loads(row.workflow_json), source, workspace, update, cancelled, reusable)
        except ConversationPending:
            session.rollback()
            row = session.get(WorkflowRun, run_id)
            if row is not None:
                row.state = "waiting_input"
                row.error = None
                session.commit()
                workflow_realtime.notify(row.project_id, row.id)
            return
        except ConversationCancelled:
            session.rollback()
            row = session.get(WorkflowRun, run_id)
            if row is not None:
                row.state = "cancelled"
                row.error = None
                row.finished_at = now()
                session.commit()
                workflow_realtime.notify(row.project_id, row.id)
            return
        session.refresh(row)
        row.state = output["status"]
        row.progress = 100 if row.state == "completed" else row.progress
        row.results_json = json.dumps(output["nodes"], ensure_ascii=False)
        row.finished_at = now()
        session.commit()
        workflow_realtime.notify(row.project_id, row.id)

        try:
            register_run_media(
                row.user_id,
                row.project_id,
                run_id
            )
        except Exception:
            import logging
            logging.getLogger(
                "cliptora.workflows.storage"
            ).exception(
                "Failed to index run %s media",
                run_id
            )
    except Exception as exc:
        session.rollback()
        row = session.get(WorkflowRun, run_id)
        if row:
            row.state = "failed"
            row.error = str(exc)[:1500]
            row.finished_at = now()
            session.commit()
            workflow_realtime.notify(row.project_id, row.id)
    finally:
        session.close()

def enqueue_run(row: WorkflowRun, background: BackgroundTasks, db: Session) -> None:
    from app.core.Config import settings as app_settings
    queue_driver = (
        os.environ.get("QUEUE_CONNECTION")
        or os.environ.get("WORKFLOW_QUEUE")
        or app_settings().queue_connection
    ).strip().lower()
    if queue_driver == "celery":
        try:
            from app.jobs.WorkflowTask import run_workflow
            run_workflow.delay(row.id)
        except Exception as exc:
            row.state = "failed"
            row.error = "Workflow queue is unavailable. Check Redis and the Celery worker."
            row.finished_at = now()
            db.commit()
            raise HTTPException(503, row.error) from exc
    else:
        from app.jobs.RunWorkflow import RunWorkflowJob
        background.add_task(RunWorkflowJob().execute, row.id)

from app.models import (
    WorkflowDefinition,
    WorkflowProjectLink,
    WorkflowRun,
    WorkflowSource,
    WorkflowVersion,
)
from app.http.requests.WorkflowRequest import BrowserDevCommand, BrowserDevStart, DefinitionBody, StartRun, TelegramTestRequest, WorkflowEditBody
from app.repositories.WorkflowRepository import WorkflowRepository


class WorkflowService:
    def _credential_status(self, provider: str, user: User):
        from app.models import Credential
        with SessionLocal() as db:
            total = len(db.scalars(select(Credential).where(Credential.user_id == user.id, Credential.provider == provider)).all())
        return {'configured': total > 0, 'credential_count': total, 'credential_source': 'encrypted_database'}

    """Business operations previously mixed into API routes."""

    def catalog(self, user: User = Depends(current_user)):
        return tool_catalog()

    def openai_status(self, user: User = Depends(current_user)):
        """Expose credential readiness without ever returning the server-side secret."""
        return self._credential_status("openai", user)

    def gemini_status(self, user: User = Depends(current_user)):
        """Expose Gemini credential readiness without ever returning the server-side secret."""
        return self._credential_status("gemini", user)

    def ollama_status(self, user: User = Depends(current_user)):
        """Report local Ollama reachability and installed model names without exposing secrets."""
        return self._credential_status("ollama", user)

    def templates(self, user: User = Depends(current_user)):
        return preset_templates()

    def test_telegram(self, project_id: int, definition_id: int, body: TelegramTestRequest,
                      db: Session = Depends(wf_db), user: User = Depends(current_user)):
        authorize(db, project_id, user.id)
        row = owned_definition(db, definition_id, user.id, project_id)
        nodes = validate_workflow(json.loads(row.nodes_json))
        node = next((item for item in nodes if item['id'] == body.node_id and item['type'] == 'core.telegram_trigger'), None)
        if node is None:
            raise HTTPException(404, 'Telegram trigger node not found')
        settings = node.get('settings') or {}
        chat_id = settings.get('test_chat_id')
        if type(chat_id) is not int or chat_id == 0:
            raise HTTPException(422, 'Set Test Chat ID and save the workflow first')
        if chat_id not in settings.get('allowed_chat_ids', []):
            raise HTTPException(422, 'Test Chat ID must also be in Allowed Telegram Chat IDs')
        credential_id = settings.get('credential_id')
        if type(credential_id) is int and credential_id > 0:
            from app.services.CredentialService import CredentialService
            try:
                token = str(CredentialService().resolve(
                    db, user.id, credential_id, 'telegram'
                ).get('bot_token') or '').strip()
            except (HTTPException, ValueError) as exc:
                raise HTTPException(422, 'Select a valid Telegram credential') from exc
        else:
            from app.core.Config import settings as app_settings
            token = (
                os.environ.get('TELEGRAM_BOT_TOKEN')
                or os.environ.get('CLIPTORA_TELEGRAM_BOT_TOKEN')
                or app_settings().cliptora_telegram_bot_token
            ).strip()
        if not re.fullmatch(r'[0-9]{4,15}:[A-Za-z0-9_-]{20,}', token):
            raise HTTPException(503, 'Telegram bot token is not configured')
        from app.workers.TelegramWorkflowRunner import _api, _menu
        data = {'chat_id': chat_id, 'text': str(settings.get('test_message') or f'{app_settings().app_name} bot is connected.')[:3900]}
        markup = _menu(settings)
        if markup:
            data['reply_markup'] = markup
        try:
            result = _api(token, 'sendMessage', data)
        except RuntimeError as exc:
            raise HTTPException(502, str(exc)) from None
        return {'sent': True, 'chat_id': chat_id, 'message_id': result.get('message_id') if isinstance(result, dict) else None}

    def definitions(self, project_id: int, db: Session = Depends(wf_db), user: User = Depends(current_user)):
        authorize(db, project_id, user.id)
        rows = db.scalars(
            select(WorkflowDefinition)
            .join(
                WorkflowProjectLink,
                WorkflowProjectLink.workflow_id == WorkflowDefinition.id,
            )
            .where(
                WorkflowDefinition.user_id == user.id,
                WorkflowProjectLink.user_id == user.id,
                WorkflowProjectLink.project_id == project_id,
            )
            .order_by(WorkflowDefinition.id.desc())
        ).unique().all()
        return [view_definition(row) for row in rows]

    def global_definitions(self, db: Session = Depends(wf_db), user: User = Depends(current_user)):
        rows = db.scalars(
            select(WorkflowDefinition)
            .where(WorkflowDefinition.user_id == user.id)
            .order_by(WorkflowDefinition.id.desc())
        ).all()
        return [view_definition(row) for row in rows]

    def global_definition(self, definition_id: int, db: Session = Depends(wf_db), user: User = Depends(current_user)):
        row = db.scalar(select(WorkflowDefinition).where(
            WorkflowDefinition.id == definition_id,
            WorkflowDefinition.user_id == user.id,
        ))
        if row is None:
            raise HTTPException(404, "Workflow not found")
        return view_definition(row)

    def create_definition(self, project_id: int, body: DefinitionBody, db: Session = Depends(wf_db), user: User = Depends(current_user)):
        authorize(db, project_id, user.id)
        try:
            nodes = validate_workflow(body.nodes, allow_empty=True)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        project_ids = sorted(
            set(body.project_ids or [project_id])
            | referenced_project_ids(nodes)
        )
        row = WorkflowDefinition(user_id=user.id, project_id=project_id, name=body.name.strip(), nodes_json=json.dumps(nodes, ensure_ascii=False))
        db.add(row)
        db.flush()
        sync_definition_projects(db, row, project_ids)
        snapshot(db, row, body.action_label or "Created workflow")
        db.commit()
        db.refresh(row)
        return view_definition(row)

    def update_definition(self, project_id: int, definition_id: int, body: DefinitionBody, db: Session = Depends(wf_db), user: User = Depends(current_user)):
        authorize(db, project_id, user.id)
        row = owned_definition(db, definition_id, user.id, project_id)
        try:
            nodes = validate_workflow(body.nodes, allow_empty=True)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        next_json = json.dumps(nodes, ensure_ascii=False)
        content_changed = row.name != body.name.strip() or row.nodes_json != next_json
        current_project_ids = {
            link.project_id for link in row.project_links
        }
        target_project_ids = (
            set(body.project_ids)
            if body.project_ids is not None
            else set(current_project_ids)
        ) | referenced_project_ids(nodes)
        links_changed = target_project_ids != current_project_ids
        if not content_changed and not links_changed:
            return view_definition(row)
        if content_changed:
            db.execute(delete(WorkflowVersion).where(
                WorkflowVersion.workflow_id == row.id,
                WorkflowVersion.version > row.current_version,
            ))
            row.current_version += 1
            row.name, row.nodes_json, row.updated_at = body.name.strip(), next_json, now()
            snapshot(db, row, body.action_label or "Saved workflow")
        if links_changed:
            sync_definition_projects(db, row, sorted(target_project_ids))
        db.commit()
        db.refresh(row)
        return view_definition(row)

    @staticmethod
    def _history_payload(db: Session, row: WorkflowDefinition) -> dict[str, Any]:
        versions = db.scalars(select(WorkflowVersion).where(
            WorkflowVersion.workflow_id == row.id,
            WorkflowVersion.user_id == row.user_id,
        ).order_by(WorkflowVersion.version.desc()).limit(100)).all()
        can_undo = db.scalar(select(WorkflowVersion.id).where(
            WorkflowVersion.workflow_id == row.id,
            WorkflowVersion.user_id == row.user_id,
            WorkflowVersion.version < row.current_version,
        ).limit(1)) is not None
        can_redo = db.scalar(select(WorkflowVersion.id).where(
            WorkflowVersion.workflow_id == row.id,
            WorkflowVersion.user_id == row.user_id,
            WorkflowVersion.version > row.current_version,
        ).limit(1)) is not None
        return {
            "cursor": row.current_version,
            "can_undo": can_undo,
            "can_redo": can_redo,
            "entries": [
                {
                    "id": item.id,
                    "version": item.version,
                    "action_label": item.action_label,
                    "created_at": item.created_at.isoformat(),
                    "applied": item.version <= row.current_version,
                    "current": item.version == row.current_version,
                }
                for item in versions
            ],
        }

    @staticmethod
    def _locked_definition(
        db: Session, definition_id: int, user_id: int, project_id: int,
    ) -> WorkflowDefinition:
        row = db.scalar(
            select(WorkflowDefinition)
            .join(WorkflowProjectLink, WorkflowProjectLink.workflow_id == WorkflowDefinition.id)
            .where(
                WorkflowDefinition.id == definition_id,
                WorkflowDefinition.user_id == user_id,
                WorkflowProjectLink.user_id == user_id,
                WorkflowProjectLink.project_id == project_id,
            )
            .with_for_update()
        )
        if row is None:
            raise HTTPException(404, "Workflow not found in this project")
        return row

    def definition_edit_history(
        self, project_id: int, definition_id: int,
        db: Session = Depends(wf_db), user: User = Depends(current_user),
    ):
        authorize(db, project_id, user.id)
        row = owned_definition(db, definition_id, user.id, project_id)
        return self._history_payload(db, row)

    def record_definition_edit(
        self, project_id: int, definition_id: int, body: WorkflowEditBody,
        db: Session = Depends(wf_db), user: User = Depends(current_user),
    ):
        authorize(db, project_id, user.id)
        row = self._locked_definition(db, definition_id, user.id, project_id)
        try:
            nodes = validate_workflow(body.nodes, allow_empty=True)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        next_name = body.name.strip()
        next_json = json.dumps(nodes, ensure_ascii=False)
        if row.name == next_name and row.nodes_json == next_json:
            return {"definition": view_definition(row), **self._history_payload(db, row)}

        db.execute(delete(WorkflowVersion).where(
            WorkflowVersion.workflow_id == row.id,
            WorkflowVersion.version > row.current_version,
        ))
        row.current_version += 1
        row.name = next_name
        row.nodes_json = next_json
        row.updated_at = now()
        snapshot(db, row, body.action_label.strip())
        db.flush()
        db.commit()
        db.refresh(row)
        return {"definition": view_definition(row), **self._history_payload(db, row)}

    def move_definition_edit_history(
        self, project_id: int, definition_id: int, direction: str,
        db: Session = Depends(wf_db), user: User = Depends(current_user),
    ):
        authorize(db, project_id, user.id)
        row = self._locked_definition(db, definition_id, user.id, project_id)
        target_version = row.current_version + (-1 if direction == "undo" else 1)
        target = db.scalar(select(WorkflowVersion).where(
            WorkflowVersion.workflow_id == row.id,
            WorkflowVersion.user_id == user.id,
            WorkflowVersion.version == target_version,
        ))
        if target is None:
            raise HTTPException(409, f"Nothing to {direction}")

        row.current_version = target.version
        row.name = target.name
        row.nodes_json = target.nodes_json
        row.updated_at = now()
        db.commit()
        db.refresh(row)
        return {"definition": view_definition(row), **self._history_payload(db, row)}

    def set_definition_edit_cursor(
        self, project_id: int, definition_id: int, version: int,
        db: Session = Depends(wf_db), user: User = Depends(current_user),
    ):
        authorize(db, project_id, user.id)
        row = self._locked_definition(db, definition_id, user.id, project_id)
        target = db.scalar(select(WorkflowVersion).where(
            WorkflowVersion.workflow_id == row.id,
            WorkflowVersion.user_id == user.id,
            WorkflowVersion.version == version,
        ))
        if target is None:
            raise HTTPException(404, "Workflow edit was not found")
        row.current_version = target.version
        row.name = target.name
        row.nodes_json = target.nodes_json
        row.updated_at = now()
        db.commit()
        db.refresh(row)
        return {"definition": view_definition(row), **self._history_payload(db, row)}

    @staticmethod
    def _browser_dev_nodes(row: WorkflowDefinition, browser_node_id: str):
        nodes = validate_workflow(json.loads(row.nodes_json))
        by_id = {node["id"]: node for node in nodes}
        browser_node = by_id.get(browser_node_id)
        if browser_node is None or browser_node["type"] != "browser.playwright":
            raise HTTPException(422, "Select a Playwright Browser node")
        return by_id, browser_node

    def start_browser_dev(self, project_id: int, definition_id: int, body: BrowserDevStart,
                          db: Session = Depends(wf_db), user: User = Depends(current_user)):
        authorize(db, project_id, user.id)
        row = owned_definition(db, definition_id, user.id, project_id)
        by_id, browser_node = self._browser_dev_nodes(row, body.browser_node_id)
        cfg = browser_node.get("settings") or {}
        from app.workflows.nodes.browser.Browser import _positive, _public_url
        hosts = cfg.get("allowed_hosts")
        if not isinstance(hosts, list) or not hosts or any(not isinstance(item, str) for item in hosts):
            raise HTTPException(422, "Configure allowed HTTPS hosts first")
        normalized_hosts = [item.casefold().rstrip(".") for item in hosts]
        try:
            url = _public_url(str(cfg.get("url", "")), normalized_hosts)
            timeout_ms = _positive(cfg.get("timeout_ms", 15000), "timeout_ms", 1000, 60000)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        browser_name = str(cfg.get("browser", "chromium"))
        if browser_name not in {"chromium", "firefox", "webkit"}:
            raise HTTPException(422, "Unsupported Playwright browser engine")
        storage_state_path = None
        for dependency_id in browser_node.get("depends_on", []):
            dependency = by_id.get(dependency_id)
            if dependency is None or dependency.get("type") != "pickle.load":
                continue
            pickle_settings = dependency.get("settings") or {}
            from app.workflows.nodes.browser.Pickle import account_path
            storage_state_path = account_path(
                str(pickle_settings.get("platform") or ""),
                str(pickle_settings.get("account_name") or ""),
            )
            break
        session = browser_dev_sessions.start(
            (user.id, project_id, definition_id),
            session_id=uuid.uuid4().hex,
            url=url,
            browser_name=browser_name,
            timeout_ms=timeout_ms,
            allowed_hosts=normalized_hosts,
            download_dir=project_dir(user.id, project_id) / "browser-dev" / str(definition_id),
            upload_root=project_media_dir(user.id, project_id),
            storage_state_path=storage_state_path,
        )
        try:
            return session.wait_ready(timeout_ms / 1000 + 15)
        except (RuntimeError, TimeoutError) as exc:
            browser_dev_sessions.close((user.id, project_id, definition_id))
            raise HTTPException(422, str(exc)) from exc

    def browser_dev_status(self, project_id: int, definition_id: int,
                           db: Session = Depends(wf_db), user: User = Depends(current_user)):
        authorize(db, project_id, user.id)
        owned_definition(db, definition_id, user.id, project_id)
        session = browser_dev_sessions.get((user.id, project_id, definition_id))
        return session.state() if session is not None else {"status": "inactive", "history": []}

    @staticmethod
    def _resolve_browser_dev_action(
        db: Session,
        user_id: int,
        project_id: int,
        definition_id: int,
        action: dict[str, Any],
    ) -> dict[str, Any]:
        """Resolve browser expressions from database-backed node artifacts."""

        from app.workflows.nodes.browser.Browser import (
            EXPRESSION,
        )

        from app.workflows.engine.InputResolver import (
            resolve_input_path,
        )

        from app.workflows.storage.WorkflowArtifactStore import (
            load_record,
        )

        from app.workflows.storage.Reuse import signature

        # -------------------------------------------------
        # Collect expression paths
        # -------------------------------------------------

        expression_paths: set[str] = set()

        def collect_expressions(value: Any) -> None:

            if isinstance(value, dict):
                for item in value.values():
                    collect_expressions(item)
                return

            if isinstance(value, list):
                for item in value:
                    collect_expressions(item)
                return

            if not isinstance(value, str):
                return

            for match in EXPRESSION.finditer(value):
                expression_paths.add(
                    match.group(1).strip()
                )

        collect_expressions(action)

        outputs: dict[str, Any] = {}

        # -------------------------------------------------
        # Load current workflow definition
        # -------------------------------------------------

        if expression_paths:

            definition = owned_definition(
                db,
                definition_id,
                user_id,
                project_id,
            )

            current_nodes = validate_workflow(
                json.loads(definition.nodes_json)
            )

            current_by_id = {
                node["id"]: node
                for node in current_nodes
            }

            required_nodes: set[str] = set()

            for expression_path in expression_paths:

                node_id = (
                    expression_path
                    .split(".", 1)[0]
                    .split("[", 1)[0]
                )

                if node_id not in current_by_id:
                    raise ValueError(
                        f"Expression source node not found: {node_id}. "
                        "Use the actual workflow node ID."
                    )

                required_nodes.add(node_id)

            # ---------------------------------------------
            # Find one compatible historical run
            # ---------------------------------------------

            runs = db.scalars(
                select(WorkflowRun)
                .where(
                    WorkflowRun.user_id == user_id,
                    WorkflowRun.project_id == project_id,
                    WorkflowRun.workflow_id == definition_id,
                    WorkflowRun.state.in_((
                        "completed",
                        "failed",
                        "cancelled",
                    )),
                )
                .order_by(WorkflowRun.id.desc())
                .limit(50)
            ).all()

            selected_run = None

            for run in runs:

                try:
                    snapshot = json.loads(
                        run.workflow_json or "[]"
                    )

                    summary = json.loads(
                        run.results_json or "{}"
                    )

                except (TypeError, ValueError):
                    continue

                if not isinstance(snapshot, list):
                    continue

                if not isinstance(summary, dict):
                    continue

                old_by_id = {
                    node["id"]: node
                    for node in snapshot
                    if isinstance(node, dict)
                    and isinstance(node.get("id"), str)
                }

                # Execute Step may contain only a subset
                # of the workflow's nodes.

                if not required_nodes.issubset(
                    old_by_id.keys()
                ):
                    continue

                # Do not use a result from an older node
                # configuration.

                incompatible = any(
                    signature(current_by_id[node_id])
                    != signature(old_by_id[node_id])
                    for node_id in required_nodes
                )

                if incompatible:
                    raise ValueError(
                        "Expression source settings have changed. "
                        "Execute the source node again."
                    )

                incomplete = [
                    node_id
                    for node_id in required_nodes
                    if not isinstance(
                        summary.get(node_id), dict
                    )
                    or summary[node_id].get("state")
                    != "completed"
                ]

                if incomplete:
                    continue

                selected_run = run
                break

            if selected_run is None:
                raise ValueError(
                    "No matching workflow execution found for: "
                    + ", ".join(sorted(required_nodes))
                    + ". Execute the required source nodes first."
                )

            # ---------------------------------------------
            # Load actual results from MySQL
            # ---------------------------------------------

            for node_id in sorted(required_nodes):

                saved = load_record(
                    run_id=int(selected_run.id),
                    node_id=node_id,
                )

                if saved is None:
                    raise ValueError(
                        f"No database artifact for node {node_id}. "
                        "Execute the node again."
                    )

                result, fingerprint = saved

                if not isinstance(result, dict):
                    raise ValueError(
                        f"Invalid database output for node {node_id}"
                    )

                outputs[node_id] = result

        # -------------------------------------------------
        # Resolve individual expression paths
        # -------------------------------------------------

        def read_expression(path: str) -> Any:

            path = path.strip()

            try:
                value = resolve_input_path(
                    outputs,
                    path,
                )

            except ValueError as exc:

                node_id = (
                    path
                    .split(".", 1)[0]
                    .split("[", 1)[0]
                )

                node_output = outputs.get(node_id)

                if isinstance(node_output, dict):

                    from app.workflows.engine.InputResolver import (
                        SECRET_FIELDS,
                    )

                    fields = ", ".join(
                        sorted(
                            key
                            for key in node_output.keys()
                            if isinstance(key, str)
                            and key.lower() not in SECRET_FIELDS
                        )[:30]
                    )

                    raise ValueError(
                        f"Expression field unavailable: {path}. "
                        f"Available fields: {fields or 'none'}"
                    ) from exc

                raise ValueError(
                    f"Expression source unavailable: {path}"
                ) from exc

            if value is None:
                raise ValueError(
                    f"Expression returned null: {path}"
                )

            return value

        # -------------------------------------------------
        # Recursive interpolation
        # -------------------------------------------------

        def resolve_value(value: Any) -> Any:

            if isinstance(value, dict):
                return {
                    key: resolve_value(item)
                    for key, item in value.items()
                }

            if isinstance(value, list):
                return [
                    resolve_value(item)
                    for item in value
                ]

            if not isinstance(value, str):
                return value

            if "{{" not in value and "}}" not in value:
                return value

            exact = EXPRESSION.fullmatch(
                value.strip()
            )

            if exact:

                resolved = read_expression(
                    exact.group(1)
                )

                if isinstance(resolved, (dict, list)):
                    raise ValueError(
                        "Browser expression must reference "
                        "a scalar field"
                    )

                return resolved

            def substitute(match):

                resolved = read_expression(
                    match.group(1)
                )

                if isinstance(resolved, (dict, list)):
                    raise ValueError(
                        "Browser text expressions require "
                        "a scalar field"
                    )

                return str(resolved)

            resolved = EXPRESSION.sub(
                substitute,
                value,
            )

            if "{{" in resolved or "}}" in resolved:
                raise ValueError(
                    "Invalid or unresolved browser expression"
                )

            return resolved

        resolved_action = resolve_value(action)

        # -------------------------------------------------
        # Validate upload files
        # -------------------------------------------------

        if resolved_action.get("command") in {
            "select_file",
            "upload_media",
        }:

            value = resolved_action.get("value")

            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    "Upload requires a valid file path"
                )

            path = Path(value).expanduser()

            if not path.is_absolute():
                raise ValueError(
                    "Upload requires an absolute project media path"
                )

            path = path.resolve()

            allowed_root = project_media_dir(
                user_id,
                project_id,
            ).resolve()

            if not path.is_relative_to(allowed_root):
                raise ValueError(
                    "Upload file is outside this project's "
                    "media folder"
                )

            if not path.is_file():
                raise ValueError(
                    f"Upload file no longer exists: {path.name}"
                )

            if path.stat().st_size < 1:
                raise ValueError(
                    f"Upload file is empty: {path.name}"
                )

            resolved_action["value"] = str(path)

        return resolved_action


    def execute_browser_dev_command(self, project_id: int, definition_id: int, body: BrowserDevCommand,
                                    db: Session = Depends(wf_db), user: User = Depends(current_user)):
        authorize(db, project_id, user.id)
        row = owned_definition(db, definition_id, user.id, project_id)
        by_id, browser_node = self._browser_dev_nodes(row, body.browser_node_id)
        commands_node = by_id.get(body.commands_node_id)
        if (
            commands_node is None
            or commands_node["type"] != "browser.commands"
            or commands_node["id"] not in browser_node["depends_on"]
        ):
            raise HTTPException(422, "Browser Commands must be connected to this Playwright Browser")
        actions = (commands_node.get("settings") or {}).get("actions")
        if not isinstance(actions, list) or body.command_index >= len(actions):
            raise HTTPException(422, "Browser command does not exist")
        action = actions[body.command_index]
        if not isinstance(action, dict):
            raise HTTPException(422, "Browser command is invalid")
        session = browser_dev_sessions.get((user.id, project_id, definition_id))
        if session is None:
            raise HTTPException(409, "Start Developer Browser from the Playwright node first")
        try:
            resolved_action = self._resolve_browser_dev_action(
                db=db,
                user_id=user.id,
                project_id=project_id,
                definition_id=definition_id,
                action=action,
            )

            # Internal metadata is supplied by the trusted
            # workflow service, not by the browser page.

            recovery_settings = (
                (commands_node.get("settings") or {})
                .get("smart_recovery")
            )

            if not isinstance(recovery_settings, dict):
                recovery_settings = {}

            if recovery_settings.get("enabled", True):

                recovery_actions = [
                    dict(item) if isinstance(item, dict)
                    else {}
                    for item in actions
                ]

                recovery_actions[body.command_index] = (
                    dict(resolved_action)
                )

                resolved_action["__recovery_context"] = {

                    "node_id": body.commands_node_id,

                    "failed_index": body.command_index,

                    "actions": recovery_actions,

                }

            else:

                resolved_action.pop(
                    "__recovery_context",
                    None,
                )

            result = session.execute(
                resolved_action,
                f"{body.commands_node_id}:{body.command_index}",
            )
        except (RuntimeError, TimeoutError, ValueError) as exc:
            raise HTTPException(422, str(exc)) from exc
        return {"session": session.state(), "result": result}

    def close_browser_dev(self, project_id: int, definition_id: int,
                          db: Session = Depends(wf_db), user: User = Depends(current_user)):
        authorize(db, project_id, user.id)
        owned_definition(db, definition_id, user.id, project_id)
        result = browser_dev_sessions.close((user.id, project_id, definition_id))
        return result or {"status": "inactive", "history": []}

    def duplicate_definition(self, project_id: int, definition_id: int, db: Session = Depends(wf_db), user: User = Depends(current_user)):
        authorize(db, project_id, user.id)
        source = owned_definition(db, definition_id, user.id, project_id)
        row = WorkflowDefinition(user_id=user.id, project_id=project_id,
                                 name=f"{source.name} (copy)"[:160], nodes_json=source.nodes_json)
        db.add(row)
        db.flush()
        sync_definition_projects(db, row, [project_id])
        snapshot(db, row, "Duplicated workflow")
        db.commit()
        db.refresh(row)
        return view_definition(row)

    def definition_versions(self, project_id: int, definition_id: int, db: Session = Depends(wf_db), user: User = Depends(current_user)):
        authorize(db, project_id, user.id)
        owned_definition(db, definition_id, user.id, project_id)
        rows = db.scalars(select(WorkflowVersion).where(
            WorkflowVersion.workflow_id == definition_id,
            WorkflowVersion.user_id == user.id,
        ).order_by(WorkflowVersion.version.desc())).all()
        return [{"id": item.id, "version": item.version, "name": item.name,
                 "action_label": item.action_label,
                 "nodes": json.loads(item.nodes_json), "created_at": item.created_at.isoformat()} for item in rows]

    def restore_version(self, project_id: int, definition_id: int, version: int, db: Session = Depends(wf_db), user: User = Depends(current_user)):
        authorize(db, project_id, user.id)
        row = owned_definition(db, definition_id, user.id, project_id)
        old = db.scalar(select(WorkflowVersion).where(
            WorkflowVersion.workflow_id == definition_id,
            WorkflowVersion.version == version,
            WorkflowVersion.user_id == user.id,
        ))
        if old is None:
            raise HTTPException(404, "Workflow version not found")
        db.execute(delete(WorkflowVersion).where(
            WorkflowVersion.workflow_id == row.id,
            WorkflowVersion.version > row.current_version,
        ))
        row.current_version += 1
        row.name, row.nodes_json, row.updated_at = old.name, old.nodes_json, now()
        snapshot(db, row, f"Restored version {version}")
        db.commit()
        return view_definition(row)

    def delete_definition(self, project_id: int, definition_id: int, db: Session = Depends(wf_db), user: User = Depends(current_user)):
        authorize(db, project_id, user.id)
        row = owned_definition(db, definition_id, user.id, project_id)
        db.delete(row)
        db.commit()

    def sources(self, project_id: int, db: Session = Depends(wf_db), user: User = Depends(current_user)):
        authorize(db, project_id, user.id)
        rows = db.scalars(select(WorkflowSource).where(WorkflowSource.user_id == user.id, WorkflowSource.project_id == project_id).order_by(WorkflowSource.id.desc())).all()
        return [view_source(row) for row in rows]

    async def upload_source(self, project_id: int, file: UploadFile = File(...), db: Session = Depends(wf_db), user: User = Depends(current_user)):
        authorize(db, project_id, user.id)
        name = (file.filename or "video").replace("\\", "/").split("/")[-1][:190]
        ext = Path(name).suffix.lower()
        if ext not in (".mp4", ".mov", ".mkv", ".webm", ".m4v"):
            raise HTTPException(422, "Upload a video: MP4/MOV/MKV/WEBM/M4V")
        stored = f"{uuid.uuid4().hex}{ext}"
        location = (
            project_media_dir(user.id, project_id)
            / "workflow-sources"
        )
        location.mkdir(parents=True, exist_ok=True)
        path = location / stored
        from app.core.Config import settings as app_settings
        raw_limit_mb = (
            os.environ.get("WORKFLOW_MAX_UPLOAD_MB")
            or os.environ.get("CLIPTORA_WORKFLOW_MAX_UPLOAD_MB")
            or str(app_settings().workflow_max_upload_mb)
        )
        limit = int(raw_limit_mb) * 1024 * 1024
        amount = 0
        try:
            with path.open("wb") as handle:
                while chunk := await file.read(1024 * 1024):
                    amount += len(chunk)
                    if amount > limit:
                        raise HTTPException(413, "Video exceeds upload limit")
                    handle.write(chunk)
            if amount < 1000:
                raise HTTPException(422, "Video file is empty or too small")
            # A mislabeled file cannot pass ffprobe. It is not interpreted as code.
            try:
                info = probe(path)
            except RuntimeError as exc:
                raise HTTPException(422, str(exc)[:250]) from exc
            if not info["width"] or not info["duration"]:
                raise HTTPException(422, "Could not detect a video stream")
            import mimetypes

            media = MediaAsset(
                project_id=project_id,
                name=name,
                kind="video",
                mime=mimetypes.guess_type(name)[0] or "video/mp4",
                disk_path=to_portable_path(path),
                size_bytes=amount,
                created_at=now(),
            )

            db.add(media)
            db.flush()

            row = WorkflowSource(
                user_id=user.id,
                project_id=project_id,
                media_id=media.id,
                filename=name,
                stored_name=stored,
                size_bytes=amount,
            )

            db.add(row)
            db.commit()
            db.refresh(row)
            return view_source(row)
        except Exception:
            path.unlink(missing_ok=True)
            raise
        finally:
            await file.close()

    def source_from_media(self, project_id: int, media_id: int, db: Session = Depends(wf_db), user: User = Depends(current_user)):
        """Create a workflow source from the owned Media Library without another upload."""
        authorize(db, project_id, user.id)
        media = db.scalar(select(MediaAsset).where(MediaAsset.id == media_id, MediaAsset.project_id == project_id))
        if media is None or media.kind != "video":
            raise HTTPException(404, "Video media asset not found")
        origin = resolve_stored_path(media.disk_path).resolve()
        if not origin.is_file():
            raise HTTPException(404, "Media file is missing from storage")
        if not origin.is_relative_to(
            project_media_dir(user.id, project_id).resolve()
        ):
            raise HTTPException(
                422, "Media must belong to this project's media folder"
            )

        info = probe(origin)

        if not info["width"] or not info["duration"]:
            raise HTTPException(
                422, "Could not detect a video stream"
            )

        row = WorkflowSource(
            user_id=user.id,
            project_id=project_id,
            media_id=media.id,
            filename=media.name[:200],
            stored_name=origin.name,
            size_bytes=origin.stat().st_size,
        )

        db.add(row)
        db.commit()
        db.refresh(row)

        return view_source(row)

    def source_video(self, project_id: int, source_id: int,
                     db: Session = Depends(wf_db), user: User = Depends(current_user)):
        """Authorized video streaming for browser-only remix preview."""
        authorize(db, project_id, user.id)
        item = owner(db, WorkflowSource, source_id, user.id, project_id)
        try:
            path = source_location(db, item)
        except FileNotFoundError as exc:
            raise HTTPException(404, "Workflow source video not found") from exc
        mime = {".mp4": "video/mp4", ".webm": "video/webm",
                ".mov": "video/quicktime", ".m4v": "video/mp4",
                ".mkv": "video/x-matroska"}.get(path.suffix.lower())
        if not mime:
            raise HTTPException(415, "Unsupported preview media format")
        return FileResponse(path, media_type=mime, content_disposition_type="inline",
                            headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})
    def start_run(self, project_id: int, body: StartRun, background: BackgroundTasks, db: Session = Depends(wf_db), user: User = Depends(current_user)):
        authorize(db, project_id, user.id)
        definition = owned_definition(db, body.workflow_id, user.id, project_id)

        # Serialize starts for one workflow definition.  The row lock closes
        # the race where two near-simultaneous POST requests both check before
        # either has inserted its queued run.
        db.execute(
            select(WorkflowDefinition.id).where(
                WorkflowDefinition.id == definition.id,
                WorkflowDefinition.user_id == user.id,
            ).with_for_update()
        ).scalar_one()

        active_run = db.scalar(
            select(WorkflowRun).where(
                WorkflowRun.user_id == user.id,
                WorkflowRun.project_id == project_id,
                WorkflowRun.workflow_id == definition.id,
                WorkflowRun.state.in_(("queued", "running", "waiting_input", "cancelling")),
            ).order_by(WorkflowRun.id.desc()).limit(1)
        )
        if active_run is not None:
            raise HTTPException(
                409,
                f"Workflow execution #{active_run.id} is already {active_run.state}",
            )
        
        try:
            nodes = execution_nodes(
                json.loads(definition.nodes_json),
                body.target_node_id,
            )

            # Execute Step restores compatible upstream database outputs and
            # executes any missing/changed dependencies before the target.
            # The marker lives only in the run snapshot.
            if body.target_node_id is not None:
                for step_node in nodes:
                    if step_node["id"] == body.target_node_id:
                        step_node["settings"] = {
                            **step_node["settings"], STEP_TARGET_KEY: True,
                        }
                        break

        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

        try:
            source_id = select_workflow_source_id(nodes, body.source_id)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        # Check credential ownership before queuing a run, never after starting an API call.
        from app.models import Credential
        for workflow_node in nodes:
            cfg = workflow_node.get('settings') or {}
            credential_id = cfg.get('credential_id')
            if credential_id is None:
                continue
            row_cred = db.scalar(select(Credential).where(Credential.id == credential_id, Credential.user_id == user.id))
            if row_cred is None:
                raise HTTPException(422, f'Credential for node {workflow_node["id"]} is missing or inaccessible')
            from app.workflows.utils.Credentials import provider_for_node
            expected = provider_for_node(workflow_node)
            if expected != row_cred.provider:
                raise HTTPException(422, f'Credential provider does not match node {workflow_node["id"]}')
        if source_id is not None:
            source_row = owner(
                db, WorkflowSource, source_id, user.id, project_id
            )

            try:
                source_location(db, source_row)
            except FileNotFoundError as exc:
                raise HTTPException(422, str(exc)) from exc
        if source_id is None and any(node["type"] in ("core.video_source", "media.probe", "audio.extract", "video.render") and node.get("when") != "has_video" for node in nodes):
            raise HTTPException(422, "This workflow requires a source video. Upload/select one first")
        row = WorkflowRun(user_id=user.id, project_id=project_id, workflow_id=definition.id, source_id=source_id,
                          workflow_json=json.dumps(nodes, ensure_ascii=False), results_json="{}")
        db.add(row)
        db.commit()
        db.refresh(row)
        workflow_realtime.notify(row.project_id, row.id)
        enqueue_run(row, background, db)
        return view_run(row)

    def runs(self, project_id: int, db: Session = Depends(wf_db), user: User = Depends(current_user)):
        authorize(db, project_id, user.id)
        items = db.scalars(select(WorkflowRun).where(WorkflowRun.project_id == project_id, WorkflowRun.user_id == user.id).order_by(WorkflowRun.id.desc()).limit(30)).all()
        return [view_run(row) for row in items]

    def run_detail(self, project_id: int, run_id: int, db: Session = Depends(wf_db), user: User = Depends(current_user)):
        authorize(db, project_id, user.id)
        return view_run(owner(db, WorkflowRun, run_id, user.id, project_id))

    def cancel_run(self, project_id: int, run_id: int, db: Session = Depends(wf_db), user: User = Depends(current_user)):
        authorize(db, project_id, user.id)
        row = owner(db, WorkflowRun, run_id, user.id, project_id)
        if row.state in {"queued", "waiting_input"}:
            row.state = "cancelled"
            row.finished_at = now()
            db.commit()
            workflow_realtime.notify(row.project_id, row.id)
        elif row.state == "running":
            row.state = "cancelling"
            db.commit()
            workflow_realtime.notify(row.project_id, row.id)
        return view_run(row)

    def retry_run(self, project_id: int, run_id: int, background: BackgroundTasks, db: Session = Depends(wf_db), user: User = Depends(current_user)):
        authorize(db, project_id, user.id)
        row = owner(db, WorkflowRun, run_id, user.id, project_id)
        if row.state not in ("failed", "cancelled"):
            raise HTTPException(409, "Only failed or cancelled runs can be retried")
        row.state = "queued"
        row.error = None
        row.finished_at = None
        row.current_node = None
        db.commit()
        enqueue_run(row, background, db)
        return view_run(row)

    def artifact(self, project_id: int, run_id: int, node_id: str, db: Session = Depends(wf_db), user: User = Depends(current_user)):
        authorize(db, project_id, user.id)
        owner(db, WorkflowRun, run_id, user.id, project_id)
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,47}", node_id):
            raise HTTPException(422, "Invalid node name")
        path = project_dir(user.id, project_id) / "runs" / str(run_id) / f"{node_id}.json"
        if not path.is_file():
            raise HTTPException(404, "Artifact is not available")
        return FileResponse(path, media_type="application/json", filename=f"{node_id}.json")

    def audio_file(self, project_id: int, run_id: int, node_id: str, track: int,
                   download: bool = False, db: Session = Depends(wf_db), user: User = Depends(current_user)):
        """Stream only an extracted audio artifact belonging to the authenticated user/run.

        The artifact path is never accepted from a URL. It must be recorded in
        the matching workflow node's JSON artifact and confined to this run's
        audio folder. No other file under the server can be fetched.
        """
        authorize(db, project_id, user.id)
        owner(db, WorkflowRun, run_id, user.id, project_id)
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,47}", node_id) or track < 0 or track > 255:
            raise HTTPException(422, "Invalid audio artifact identifier")
        workspace = project_dir(user.id, project_id) / "runs" / str(run_id)
        artifact = workspace / f"{node_id}.json"
        if not artifact.is_file():
            raise HTTPException(404, "Audio artifact not available")
        try:
            data = json.loads(artifact.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise HTTPException(404, "Audio artifact unavailable") from exc
        if not isinstance(data, dict):
            raise HTTPException(404, "Audio artifact unavailable")
        files = data.get("audio_files")
        if not isinstance(files, list):
            raise HTTPException(404, "This node has no extracted audio")
        entry = next((item for item in files if isinstance(item, dict) and item.get("track") == track), None)
        if not entry or not isinstance(entry.get("path"), str):
            raise HTTPException(404, "Audio track not available")
        target = Path(entry["path"]).resolve()

        allowed = [
            (workspace / "audio").resolve(),
            (run_media_dir(workspace) / "audio").resolve(),
        ]

        if not any(
            target.is_relative_to(folder)
            for folder in allowed
        ):
            raise HTTPException(
                404, "Audio artifact unavailable"
            )
        suffix = target.suffix.lower()
        content_types = {
            ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4",
            ".flac": "audio/flac", ".mka": "audio/x-matroska",
        }
        if suffix not in content_types or not target.is_file():
            raise HTTPException(404, "Audio file missing")
        return FileResponse(
            target, media_type=content_types[suffix], filename=target.name,
            content_disposition_type="attachment" if download else "inline",
            headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
        )

    def run_audio_previews(self, project_id: int, run_id: int,
                           db: Session = Depends(wf_db), user: User = Depends(current_user)):
        """List playable run-owned audio, including in-progress browser downloads."""
        from app.services.WorkflowAudioPreview import scan_run_audio
        authorize(db, project_id, user.id)
        owner(db, WorkflowRun, run_id, user.id, project_id)
        workspace = project_dir(user.id, project_id) / "runs" / str(run_id)
        return [info for info, _ in scan_run_audio(workspace)]

    def stream_run_audio(self, project_id: int, run_id: int, file_id: str,
                         download: bool = False,
                         db: Session = Depends(wf_db), user: User = Depends(current_user)):
        """Stream a run-owned audio identified by its opaque inventory ID."""
        from app.services.WorkflowAudioPreview import AUDIO_TYPES, get_audio_by_id
        authorize(db, project_id, user.id)
        owner(db, WorkflowRun, run_id, user.id, project_id)
        workspace = project_dir(user.id, project_id) / "runs" / str(run_id)
        matched = get_audio_by_id(workspace, file_id)
        if matched is None:
            raise HTTPException(404, "Audio preview is unavailable")
        _, path = matched
        return FileResponse(
            path,
            media_type=AUDIO_TYPES[path.suffix.lower()],
            filename=path.name,
            content_disposition_type="attachment" if download else "inline",
            headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
        )

    def run_browser_preview(self, project_id: int, run_id: int,
                            db: Session = Depends(wf_db), user: User = Depends(current_user)):
        """Read browser screenshots only from the authorized execution's folders."""
        from app.services.WorkflowBrowserPreview import scan_browser_frames, read_browser_live_status
        authorize(db, project_id, user.id)
        owner(db, WorkflowRun, run_id, user.id, project_id)
        workspace = project_dir(user.id, project_id) / "runs" / str(run_id)
        frames = [info for info, _ in scan_browser_frames(workspace)]
        return {"frames": frames, "total": len(frames), "live": read_browser_live_status(workspace)}

    def stream_browser_frame(self, project_id: int, run_id: int, frame_id: str,
                             db: Session = Depends(wf_db), user: User = Depends(current_user)):
        from app.services.WorkflowBrowserPreview import FRAME_TYPES, find_browser_frame
        authorize(db, project_id, user.id)
        owner(db, WorkflowRun, run_id, user.id, project_id)
        workspace = project_dir(user.id, project_id) / "runs" / str(run_id)
        matched = find_browser_frame(workspace, frame_id)
        if matched is None:
            raise HTTPException(404, "Browser screenshot not found")
        _, path = matched
        return FileResponse(path, media_type=FRAME_TYPES[path.suffix.lower()],
                            content_disposition_type="inline",
                            headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})

    def rendered_video(self, project_id: int, run_id: int, download: bool = False,
                       db: Session = Depends(wf_db), user: User = Depends(current_user)):
        authorize(db, project_id, user.id)
        owner(db, WorkflowRun, run_id, user.id, project_id)
        workspace = (
            project_dir(user.id, project_id)
            / "runs"
            / str(run_id)
        )

        path = (
            run_media_dir(workspace)
            / "videos"
            / "final.mp4"
        )

        if not path.is_file():
            path = workspace / "final.mp4"

        if not path.is_file():
            raise HTTPException(404, "Rendered video not available. Enable video.render in workflow")
        return FileResponse(
            path,
            media_type="video/mp4",
            filename=f"{app_settings().app_slug}_run_{run_id}.mp4",
            content_disposition_type="attachment" if download else "inline",
            headers={
                "Cache-Control": "private, no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )

from app.http.resources.WorkflowResource import WorkflowResource


