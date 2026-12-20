"""CLIPTORA FastAPI application bootstrap."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect, select, text
from starlette.middleware.cors import CORSMiddleware

from app.core.AppLogging import install_cliptora_logging
from app.core.Config import settings
from app.core.Database import Base, SessionLocal, engine
from app.http.middleware.CSRF import CSRFMiddleware
from app.models import (
    BrowserAccount,
    BrowserAuditLog,
    BrowserConnection,
    BrowserJob,
    Credential,
    TelegramActivityLog,
    TelegramBotCommand,
    TelegramBotPermission,
    TelegramBotProfile,
    TelegramConversationSession,
    TelegramExecutionSubscription,
    TelegramMenu,
    TelegramMessageTemplate,
    WorkflowRun,
)
from app.models.Timestamps import now
from app.services.BrowserBridgeService import EXPECTED_EXTENSION_ID
from routes.api import router as api_router
from routes.web import router as web_router
from routes.webhooks import router as webhooks_router


def _prepare_runtime_tables_and_runs() -> None:
    Base.metadata.create_all(
        bind=engine,
        tables=[
            Credential.__table__,
            BrowserConnection.__table__,
            BrowserAccount.__table__,
            BrowserJob.__table__,
            BrowserAuditLog.__table__,
            TelegramBotProfile.__table__,
            TelegramBotCommand.__table__,
            TelegramMessageTemplate.__table__,
            TelegramMenu.__table__,
            TelegramBotPermission.__table__,
            TelegramActivityLog.__table__,
            TelegramExecutionSubscription.__table__,
            TelegramConversationSession.__table__,
        ],
        checkfirst=True,
    )
    command_columns = {
        column["name"] for column in inspect(engine).get_columns("telegram_bot_commands")
    }
    if "input_mapping_json" not in command_columns:
        with engine.begin() as connection:
            connection.execute(
                text("ALTER TABLE telegram_bot_commands ADD COLUMN input_mapping_json TEXT NULL")
            )

    # Background workflow tasks are process-local. After a service restart,
    # queued/running rows have no worker left and must not block the single-run
    # guard forever.
    session = SessionLocal()
    try:
        interrupted = session.scalars(
            select(WorkflowRun).where(
                WorkflowRun.state.in_(("queued", "running", "cancelling"))
            )
        ).all()
        finished_at = now()
        for run in interrupted:
            if run.state == "cancelling":
                run.state = "cancelled"
            else:
                run.state = "failed"
                run.error = "Execution interrupted by application restart"
            run.finished_at = finished_at
        if interrupted:
            session.commit()
    finally:
        session.close()


def create_app() -> FastAPI:
    application = FastAPI(title="Cliptora API", version="2.0.0")
    application.add_middleware(
        CORSMiddleware,
        allow_origins=[
            settings().frontend_origin,
            f"chrome-extension://{EXPECTED_EXTENSION_ID}",
        ],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=[
            "Content-Type",
            "X-CSRF-Token",
            "X-Inertia",
            "X-Inertia-Version",
            "X-Inertia-Partial-Component",
            "X-Inertia-Partial-Data",
        ],
    )
    application.add_middleware(CSRFMiddleware)

    @application.get("/api/v1/health", tags=["Health"])
    def health():
        return {"status": "ok", "service": "cliptora-api", "version": "2.0.0"}

    @application.on_event("startup")
    def prepare_credentials():
        _prepare_runtime_tables_and_runs()

    # Mount API & webhook routes before static/SPA routes so /api/v1 is never intercepted.
    application.include_router(api_router)
    application.include_router(webhooks_router)

    # Expose ONLY the explicit public storage disk (never private storage or the whole storage dir).
    public_storage_dir = (settings().storage_path / "app" / "public").resolve()
    public_storage_dir.mkdir(parents=True, exist_ok=True)
    application.mount(
        "/storage",
        StaticFiles(directory=str(public_storage_dir)),
        name="public-storage",
    )

    # Production SPA and public assets fallback.
    application.include_router(web_router)

    install_cliptora_logging(application)
    return application


app = create_app()
