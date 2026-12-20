"""Centralized Laravel-inspired FastAPI application bootstrap."""

from __future__ import annotations

from fastapi import FastAPI
from sqlalchemy import inspect, select, text
from starlette.middleware.cors import CORSMiddleware

from app.core.Application import Application
from app.core.Config import settings
from app.core.Database import Base, SessionLocal, engine
from app.exceptions.Handler import ExceptionConfig
from app.http.middleware import (
    MaintenanceMode,
    MiddlewareConfig,
    RequestId,
    RequestSizeLimit,
    SecurityHeaders,
    TrustedProxy,
    VerifyCsrfToken,
)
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
from config.cors import cors_config
from routes import api as api_routes
from routes import web as web_routes
from routes import webhooks as webhook_routes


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


def configure_middleware(middleware: MiddlewareConfig) -> None:
    """Configure global ASGI middleware and mandatory security layers using direct classes."""
    cors = cors_config(settings())
    middleware.append(TrustedProxy, mandatory=True)
    middleware.append(RequestId, mandatory=True)
    middleware.append(SecurityHeaders, mandatory=True)
    middleware.append(
        MaintenanceMode,
        mandatory=True,
        settings_provider=lambda: settings(),
    )
    middleware.append(RequestSizeLimit, mandatory=True)
    middleware.append(VerifyCsrfToken, mandatory=True)
    middleware.append(CORSMiddleware, mandatory=True, **cors)


def configure_exceptions(exceptions: ExceptionConfig) -> None:
    """Configure centralized exception reporting and rendering."""
    _ = exceptions


def create_app() -> FastAPI:
    return (
        Application.configure()
        .with_settings(lambda: settings())
        .with_routing(
            web=web_routes.register,
            api=api_routes.register,
            webhooks=webhook_routes.register,
            health="/api/v1/health",
        )
        .with_middleware(configure_middleware)
        .with_exceptions(configure_exceptions)
        .with_lifespan(startup=[_prepare_runtime_tables_and_runs])
        .with_storage(public_mount="/storage")
        .create()
    )


app = create_app()
