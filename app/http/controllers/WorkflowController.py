"""CLIPTORA workflow HTTP controller."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response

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
from app.http.requests.WorkflowRequest import FormDraftBody
from app.services.WorkflowFormDrafts import load_draft, save_draft


class WorkflowController:
    def __init__(self):
        self.service = WorkflowExecutionService()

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


controller = WorkflowController()

router = APIRouter(
    prefix="/workflows",
    tags=["Dynamic Workflows"],
)

router.add_api_route("/form-options/catalog", controller.form_option_catalog, methods=["GET"])
router.add_api_route("/form-options/database", controller.database_form_options, methods=["POST"])
router.add_api_route("/catalog", controller.catalog, methods=["GET"])
router.add_api_route("/form-options/youtube-pickle-accounts", controller.youtube_pickle_accounts, methods=["GET"])
router.add_api_route("/openai/status", controller.openai_status, methods=["GET"])
router.add_api_route("/gemini/status", controller.gemini_status, methods=["GET"])
router.add_api_route("/ollama/status", controller.ollama_status, methods=["GET"])
router.add_api_route("/templates", controller.templates, methods=["GET"])

router.add_api_route("/definitions", controller.global_definitions, methods=["GET"])
router.add_api_route("/definitions/{definition_id}", controller.global_definition, methods=["GET"])
router.add_api_route("/{project_id}/definitions", controller.definitions, methods=["GET"])
router.add_api_route("/{project_id}/definitions", controller.create_definition, methods=["POST"], status_code=201)
router.add_api_route("/{project_id}/definitions/{definition_id}", controller.update_definition, methods=["PUT"])
router.add_api_route("/{project_id}/definitions/{definition_id}/form-drafts/{node_id}", controller.form_draft, methods=["GET"])
router.add_api_route("/{project_id}/definitions/{definition_id}/form-drafts/{node_id}", controller.save_form_draft, methods=["PUT"], status_code=204)
router.add_api_route("/{project_id}/definitions/{definition_id}/telegram-test", controller.test_telegram, methods=["POST"])
router.add_api_route("/{project_id}/definitions/{definition_id}/duplicate", controller.duplicate_definition, methods=["POST"], status_code=201)
router.add_api_route("/{project_id}/definitions/{definition_id}/versions", controller.definition_versions, methods=["GET"])
router.add_api_route("/{project_id}/definitions/{definition_id}/versions/{version}/restore", controller.restore_version, methods=["POST"])
router.add_api_route("/{project_id}/definitions/{definition_id}/edits", controller.definition_edit_history, methods=["GET"])
router.add_api_route("/{project_id}/definitions/{definition_id}/edits", controller.record_definition_edit, methods=["POST"])
router.add_api_route("/{project_id}/definitions/{definition_id}/edits/undo", controller.undo_definition_edit, methods=["POST"])
router.add_api_route("/{project_id}/definitions/{definition_id}/edits/redo", controller.redo_definition_edit, methods=["POST"])
router.add_api_route("/{project_id}/definitions/{definition_id}/edits/{version}", controller.set_definition_edit_cursor, methods=["POST"])
router.add_api_route("/{project_id}/definitions/{definition_id}", controller.delete_definition, methods=["DELETE"], status_code=204)

router.add_api_route("/{project_id}/definitions/{definition_id}/browser-dev/start", controller.start_browser_dev, methods=["POST"])
router.add_api_route("/{project_id}/definitions/{definition_id}/browser-dev", controller.browser_dev_status, methods=["GET"])
router.add_api_route("/{project_id}/definitions/{definition_id}/browser-dev/command", controller.execute_browser_dev_command, methods=["POST"])
router.add_api_route("/{project_id}/definitions/{definition_id}/browser-dev", controller.close_browser_dev, methods=["DELETE"])

router.add_api_route("/{project_id}/sources", controller.sources, methods=["GET"])
router.add_api_route("/{project_id}/sources", controller.upload_source, methods=["POST"], status_code=201)
router.add_api_route("/{project_id}/sources/from-media/{media_id}", controller.source_from_media, methods=["POST"], status_code=201)
router.add_api_route("/{project_id}/sources/{source_id}/stream", controller.source_video, methods=["GET"])

router.add_api_route("/{project_id}/runs", controller.start_run, methods=["POST"], status_code=202)
router.add_api_route("/{project_id}/runs", controller.runs, methods=["GET"])
router.add_api_route("/{project_id}/runs/{run_id}", controller.run_detail, methods=["GET"])
router.add_api_route("/{project_id}/runs/{run_id}/cancel", controller.cancel_run, methods=["POST"])
router.add_api_route("/{project_id}/runs/{run_id}/retry", controller.retry_run, methods=["POST"], status_code=202)
router.add_api_route("/{project_id}/runs/{run_id}/skip-input", controller.skip_waiting_input, methods=["POST"], status_code=202)
router.add_api_route("/{project_id}/runs/{run_id}/artifacts/{node_id}", controller.artifact, methods=["GET"])
router.add_api_route("/{project_id}/runs/{run_id}/audio/{node_id}/{track}", controller.audio_file, methods=["GET"])
router.add_api_route("/{project_id}/runs/{run_id}/audios", controller.run_audio_previews, methods=["GET"])
router.add_api_route("/{project_id}/runs/{run_id}/audios/{file_id}", controller.stream_run_audio, methods=["GET"])
router.add_api_route("/{project_id}/runs/{run_id}/browser-preview", controller.run_browser_preview, methods=["GET"])
router.add_api_route("/{project_id}/runs/{run_id}/browser-preview/{frame_id}", controller.stream_browser_frame, methods=["GET"])
router.add_api_route("/{project_id}/runs/{run_id}/video", controller.rendered_video, methods=["GET"])
