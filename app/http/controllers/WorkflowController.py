"""CLIPTORA workflow HTTP controller."""

from __future__ import annotations

from fastapi import Depends, HTTPException, Request, Response, WebSocket

from app.http.controllers.Controller import Controller
from app.services.WorkflowService import (
    BackgroundTasks,
    BrowserDevCommand,
    BrowserDevStart,
    DefinitionBody,
    File,
    Session,
    StartRun,
    TelegramTestRequest,
    UploadFile,
    User,
    WorkflowEditBody,
    current_user,
    wf_db,
)

from app.services.WorkflowExecutionService import (
    WorkflowExecutionService,
)
from app.services.WorkflowFormOptions import FORM_SOURCES, database_options, youtube_options
from app.http.requests.WorkflowRequest import FormDraftBody, WorkflowTypeCompatibilityRequest
from app.services.WorkflowFormDrafts import load_draft, save_draft
from app.workflows.engine.ListNodes import get_families, get_nodes


class WorkflowController(Controller):
    def __init__(self):
        self.service = WorkflowExecutionService()

    def show_page(self, workflowId: str, request: Request) -> Response:
        return self.render(request, "workflows/index", {"workflowId": workflowId}, title="Workflows")

    def show_project_page(self, id: int, workflowId: str, request: Request) -> Response:
        return self.render(
            request,
            "workflows/index",
            {"workflowId": workflowId, "projectId": id},
            title="Workflows",
        )

    def catalog(self, user: User = Depends(current_user)):
        return self.service.catalog(user=user)

    def form_option_catalog(self, user: User = Depends(current_user)):
        return {"tables": {
            name: {"label": name.replace("_", " ").title(), "columns": list(columns)}
            for name, (model, columns) in FORM_SOURCES.items()
            if getattr(model, "user_id", None) is not None
        }}

    def database_form_options(self, body: dict, db: Session = Depends(wf_db), user: User = Depends(current_user)):
        return {"options": database_options(body, db, user.id)}

    def youtube_pickle_accounts(self, user: User = Depends(current_user)):
        return {"options": youtube_options()}

    def form_draft(self, project_id: int, definition_id: int, node_id: str, response: Response,
                   db: Session = Depends(wf_db), user: User = Depends(current_user)):
        response.headers["Cache-Control"] = "no-store"
        return {"values": load_draft(db, user.id, project_id, definition_id, node_id)}

    def save_form_draft(self, project_id: int, definition_id: int, node_id: str, body: FormDraftBody,
                        db: Session = Depends(wf_db), user: User = Depends(current_user)):
        save_draft(db, user.id, project_id, definition_id, node_id, body.values)

    def openai_status(self, user: User = Depends(current_user)):
        return self.service.openai_status(user=user)

    def gemini_status(self, user: User = Depends(current_user)):
        return self.service.gemini_status(user=user)

    def ollama_status(self, user: User = Depends(current_user)):
        return self.service.ollama_status(user=user)

    def templates(self, user: User = Depends(current_user)):
        return self.service.templates(user=user)

    def test_telegram(self, project_id: int, definition_id: int, body: TelegramTestRequest,
                      db: Session = Depends(wf_db), user: User = Depends(current_user)):
        return self.service.test_telegram(project_id=project_id, definition_id=definition_id, body=body, db=db, user=user)

    def definitions(
        self, project_id: int,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.definitions(
            project_id=project_id, db=db, user=user
        )

    def global_definitions(
        self, db: Session = Depends(wf_db), user: User = Depends(current_user),
    ):
        return self.service.global_definitions(db=db, user=user)

    def global_definition(
        self, definition_id: int,
        db: Session = Depends(wf_db), user: User = Depends(current_user),
    ):
        return self.service.global_definition(
            definition_id=definition_id, db=db, user=user
        )

    def create_definition(
        self, project_id: int, body: DefinitionBody,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.create_definition(
            project_id=project_id, body=body, db=db, user=user
        )

    def update_definition(
        self, project_id: int, definition_id: int,
        body: DefinitionBody,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.update_definition(
            project_id=project_id,
            definition_id=definition_id,
            body=body, db=db, user=user
        )

    def duplicate_definition(
        self, project_id: int, definition_id: int,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.duplicate_definition(
            project_id=project_id,
            definition_id=definition_id,
            db=db, user=user
        )

    def definition_versions(
        self, project_id: int, definition_id: int,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.definition_versions(
            project_id=project_id,
            definition_id=definition_id,
            db=db, user=user
        )

    def definition_edit_history(
        self, project_id: int, definition_id: int,
        db: Session = Depends(wf_db), user: User = Depends(current_user),
    ):
        return self.service.definition_edit_history(
            project_id=project_id, definition_id=definition_id,
            db=db, user=user,
        )

    def record_definition_edit(
        self, project_id: int, definition_id: int, body: WorkflowEditBody,
        db: Session = Depends(wf_db), user: User = Depends(current_user),
    ):
        return self.service.record_definition_edit(
            project_id=project_id, definition_id=definition_id,
            body=body, db=db, user=user,
        )

    def undo_definition_edit(
        self, project_id: int, definition_id: int,
        db: Session = Depends(wf_db), user: User = Depends(current_user),
    ):
        return self.service.move_definition_edit_history(
            project_id=project_id, definition_id=definition_id,
            direction="undo", db=db, user=user,
        )

    def redo_definition_edit(
        self, project_id: int, definition_id: int,
        db: Session = Depends(wf_db), user: User = Depends(current_user),
    ):
        return self.service.move_definition_edit_history(
            project_id=project_id, definition_id=definition_id,
            direction="redo", db=db, user=user,
        )

    def set_definition_edit_cursor(
        self, project_id: int, definition_id: int, version: int,
        db: Session = Depends(wf_db), user: User = Depends(current_user),
    ):
        return self.service.set_definition_edit_cursor(
            project_id=project_id, definition_id=definition_id,
            version=version, db=db, user=user,
        )

    def restore_version(
        self, project_id: int, definition_id: int,
        version: int,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.restore_version(
            project_id=project_id,
            definition_id=definition_id,
            version=version, db=db, user=user
        )

    def delete_definition(
        self, project_id: int, definition_id: int,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.delete_definition(
            project_id=project_id,
            definition_id=definition_id,
            db=db, user=user
        )

    def start_browser_dev(
        self, project_id: int, definition_id: int,
        body: BrowserDevStart,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.start_browser_dev(
            project_id=project_id,
            definition_id=definition_id,
            body=body, db=db, user=user
        )

    def browser_dev_status(
        self, project_id: int, definition_id: int,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.browser_dev_status(
            project_id=project_id,
            definition_id=definition_id,
            db=db, user=user
        )

    def execute_browser_dev_command(
        self, project_id: int, definition_id: int,
        body: BrowserDevCommand,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.execute_browser_dev_command(
            project_id=project_id,
            definition_id=definition_id,
            body=body, db=db, user=user
        )

    def close_browser_dev(
        self, project_id: int, definition_id: int,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.close_browser_dev(
            project_id=project_id,
            definition_id=definition_id,
            db=db, user=user
        )

    def sources(
        self, project_id: int,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.sources(
            project_id=project_id, db=db, user=user
        )

    async def upload_source(
        self, project_id: int,
        file: UploadFile = File(...),
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return await self.service.upload_source(
            project_id=project_id,
            file=file, db=db, user=user
        )

    def source_from_media(
        self, project_id: int, media_id: int,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.source_from_media(
            project_id=project_id,
            media_id=media_id,
            db=db, user=user
        )

    def source_video(
        self, project_id: int, source_id: int,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.source_video(
            project_id=project_id,
            source_id=source_id,
            db=db, user=user
        )

    def start_run(
        self, project_id: int, body: StartRun,
        background: BackgroundTasks,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.start_run(
            project_id=project_id,
            body=body,
            background=background,
            db=db, user=user
        )

    def runs(
        self, project_id: int,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
        summary: bool = False,
    ):
        return self.service.runs(
            project_id=project_id, db=db, user=user, summary=summary
        )

    def run_detail(
        self, project_id: int, run_id: int,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.run_detail(
            project_id=project_id,
            run_id=run_id,
            db=db, user=user
        )

    def cancel_run(
        self, project_id: int, run_id: int,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.cancel_run(
            project_id=project_id,
            run_id=run_id,
            db=db, user=user
        )

    def retry_run(
        self, project_id: int, run_id: int,
        background: BackgroundTasks,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.retry_run(
            project_id=project_id,
            run_id=run_id,
            background=background,
            db=db, user=user
        )

    def skip_waiting_input(
        self, project_id: int, run_id: int,
        background: BackgroundTasks,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.skip_waiting_input(
            project_id=project_id,
            run_id=run_id,
            background=background,
            db=db, user=user,
        )

    def artifact(
        self, project_id: int, run_id: int,
        node_id: str,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.artifact(
            project_id=project_id,
            run_id=run_id,
            node_id=node_id,
            db=db, user=user
        )

    def audio_file(
        self, project_id: int, run_id: int,
        node_id: str, track: int,
        download: bool = False,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.audio_file(
            project_id=project_id,
            run_id=run_id,
            node_id=node_id,
            track=track,
            download=download,
            db=db, user=user
        )

    def run_audio_previews(
        self, project_id: int, run_id: int,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.run_audio_previews(
            project_id=project_id,
            run_id=run_id,
            db=db, user=user
        )

    def stream_run_audio(
        self, project_id: int, run_id: int,
        file_id: str,
        download: bool = False,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.stream_run_audio(
            project_id=project_id,
            run_id=run_id,
            file_id=file_id,
            download=download,
            db=db, user=user
        )

    def run_browser_preview(
        self, project_id: int, run_id: int,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.run_browser_preview(
            project_id=project_id,
            run_id=run_id,
            db=db, user=user
        )

    def stream_browser_frame(
        self, project_id: int, run_id: int,
        frame_id: str,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.stream_browser_frame(
            project_id=project_id,
            run_id=run_id,
            frame_id=frame_id,
            db=db, user=user
        )

    def rendered_video(
        self, project_id: int, run_id: int,
        download: bool = False,
        db: Session = Depends(wf_db),
        user: User = Depends(current_user),
    ):
        return self.service.rendered_video(
            project_id=project_id,
            run_id=run_id,
            download=download,
            db=db, user=user
        )

    def node_list(self):
        return {"nodes": get_nodes()}

    def node_families(self):
        return {"families": get_families()}

    def type_catalog(self):
        from app.workflows.engine.Registry import node_metadata
        from app.workflows.types.TypeRegistry import node_type_catalog

        entries = node_type_catalog(
            node_metadata(),
            include_unknown=True,
        )

        return {
            "version": 3,
            "nodes": entries,
            "total_nodes": len(entries),
            "declared_contract_nodes": sum(
                row["contract_status"] == "declared"
                for row in entries
            ),
        }

    def type_compatibility(self, body: WorkflowTypeCompatibilityRequest):
        from app.workflows.types.TypeEngine import TypeContractError
        from app.workflows.types.TypeRegistry import registered_connection_report

        try:
            return registered_connection_report(
                body.source_type,
                body.target_type,
                source_path=body.source_path,
                target_path=body.target_path,
            )
        except (TypeContractError, ValueError) as exc:
            raise HTTPException(
                status_code=422,
                detail=str(exc),
            ) from exc

    async def websocket_runs(
        self,
        project_id: int,
        websocket: WebSocket,
    ):
        from app.core.Database import SessionLocal
        from app.core.Security import SESSION_COOKIE, user_from_session
        from app.services.WorkflowRealtime import stream_project_runs
        from app.services.WorkflowService import authorize

        token = websocket.cookies.get(SESSION_COOKIE)
        with SessionLocal() as db:
            user = user_from_session(db, token)
            if user is None:
                await websocket.close(code=4401, reason="Unauthorized")
                return
            try:
                authorize(db, project_id, user.id)
            except HTTPException:
                await websocket.close(code=4403, reason="Forbidden")
                return
            user_id = user.id

        await stream_project_runs(
            websocket,
            user_id=user_id,
            project_id=project_id,
        )
