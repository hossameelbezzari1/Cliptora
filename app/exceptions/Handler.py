"""Centralized Laravel-inspired Exception Reporting & Rendering for FastAPI.

Handles Web/Inertia, JSON API, and Webhook requests consistently while preventing
sensitive details, credentials, and stack traces from leaking in production.
"""

from __future__ import annotations

import html
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, HTTPException as FastAPIHTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.AppLogging import Log
from app.core.Config import settings
from app.exceptions.HttpExceptions import (
    AuthenticationException,
    AuthorizationException,
    HttpException,
    InvalidSignatureException,
    ModelNotFoundException,
    RouteNotFoundException,
    ThrottleRequestsException,
    ValidationException,
)


def _is_api_request(request: Request) -> bool:
    path = request.url.path or ""
    if path.startswith("/api/"):
        return True
    accept = request.headers.get("accept", "").lower()
    return "application/json" in accept and not _is_inertia_request(request)


def _is_webhook_request(request: Request) -> bool:
    path = request.url.path or ""
    return path.startswith("/api/v1/webhooks/") or path.startswith("/webhooks/")


def _is_inertia_request(request: Request) -> bool:
    return request.headers.get("x-inertia", "").strip().lower() == "true"


def _safe_login_redirect(request: Request, target_login: str = "/login") -> RedirectResponse:
    path = request.url.path or "/dashboard"
    query = request.url.query
    full = f"{path}?{query}" if query else path
    if full in {"/", "/dashboard", "/login"}:
        return RedirectResponse(url=target_login, status_code=302)
    return RedirectResponse(url=f"{target_login}?from={quote(full, safe='/?=&')}", status_code=302)


def _render_html_error(status_code: int, title: str, message: str) -> HTMLResponse:
    cfg = settings()
    safe_app = html.escape(cfg.app_name, quote=False)
    safe_title = html.escape(title, quote=False)
    safe_msg = html.escape(message, quote=False)
    body = (
        f"<!doctype html><html lang='{html.escape(cfg.app_locale)}'><head><meta charset='UTF-8'/>"
        f"<title>{status_code} {safe_title} — {safe_app}</title></head>"
        f"<body style='font-family:system-ui,sans-serif;display:grid;place-items:center;min-height:100vh;"
        f"margin:0;background:#101214;color:#f3f4f6'><main style='text-align:center;max-width:440px;padding:24px'>"
        f"<p style='margin:0 0 8px;color:#9ca3af;font-size:14px'>{status_code}</p>"
        f"<h1 style='margin:0 0 8px'>{safe_title}</h1>"
        f"<p style='margin:0;color:#9ca3af'>{safe_msg}</p></main></body></html>"
    )
    return HTMLResponse(content=body, status_code=status_code)


class ExceptionConfig:
    """Fluent configuration builder passed to `with_exceptions(configure_exceptions)`."""

    def __init__(self) -> None:
        self._dont_report: set[type[BaseException]] = {
            AuthenticationException,
            AuthorizationException,
            ModelNotFoundException,
            RouteNotFoundException,
            ValidationException,
            ThrottleRequestsException,
            InvalidSignatureException,
            FastAPIHTTPException,
            StarletteHTTPException,
            RequestValidationError,
        }
        self._reporters: list[Callable[[BaseException, Request], None]] = []
        self._renderers: list[tuple[type[BaseException], Callable[[Request, Any], Response | None]]] = []

    def dont_report(self, *exc_types: type[BaseException]) -> ExceptionConfig:
        self._dont_report.update(exc_types)
        return self

    def report(self, callback: Callable[[BaseException, Request], None]) -> ExceptionConfig:
        self._reporters.append(callback)
        return self

    def render(
        self,
        exc_type: type[BaseException],
        renderer: Callable[[Request, Any], Response | None],
    ) -> ExceptionConfig:
        self._renderers.append((exc_type, renderer))
        return self

    def should_report(self, exc: BaseException) -> bool:
        return not isinstance(exc, tuple(self._dont_report))

    def report_exception(self, exc: BaseException, request: Request) -> None:
        if not self.should_report(exc):
            return
        for reporter in self._reporters:
            try:
                reporter(exc, request)
            except Exception:
                pass
        request_id = getattr(request.state, "request_id", None)
        Log.exception(
            f"Unhandled {type(exc).__name__} on {request.method} {request.url.path}",
            {"request_id": request_id, "path": request.url.path, "method": request.method},
        )

    def try_custom_render(self, request: Request, exc: BaseException) -> Response | None:
        for exc_type, renderer in self._renderers:
            if isinstance(exc, exc_type):
                rendered = renderer(request, exc)
                if rendered is not None:
                    return rendered
        return None


def install_exception_handlers(app: FastAPI, exc_config: ExceptionConfig) -> None:
    """Register unified exception handlers onto the FastAPI application."""

    @app.exception_handler(HttpException)
    async def handle_http_exception(request: Request, exc: HttpException) -> Response:
        exc_config.report_exception(exc, request)
        custom = exc_config.try_custom_render(request, exc)
        if custom is not None:
            return custom

        if isinstance(exc, AuthenticationException):
            if not _is_api_request(request) and not _is_webhook_request(request):
                return _safe_login_redirect(request, exc.redirect_to or "/login")

        if isinstance(exc, ValidationException):
            payload: dict[str, Any] = {
                "detail": exc.message,
                "message": exc.message,
                "errors": exc.errors or {},
            }
            if _is_inertia_request(request):
                return JSONResponse(payload, status_code=exc.status_code, headers=exc.headers)
            return JSONResponse(payload, status_code=exc.status_code, headers=exc.headers)

        if _is_api_request(request) or _is_webhook_request(request) or _is_inertia_request(request):
            payload = {"detail": exc.message, "code": exc.code}
            if exc.errors:
                payload["errors"] = exc.errors
            return JSONResponse(payload, status_code=exc.status_code, headers=exc.headers)

        return _render_html_error(exc.status_code, exc.code.replace("_", " ").title(), exc.message)

    @app.exception_handler(StarletteHTTPException)
    async def handle_starlette_http_exception(
        request: Request,
        exc: StarletteHTTPException,
    ) -> Response:
        custom = exc_config.try_custom_render(request, exc)
        if custom is not None:
            return custom

        headers = dict(exc.headers) if exc.headers else None
        if _is_api_request(request) or _is_webhook_request(request) or _is_inertia_request(request):
            return JSONResponse(
                {"detail": exc.detail},
                status_code=exc.status_code,
                headers=headers,
            )
        return _render_html_error(exc.status_code, "Error", str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        exc: RequestValidationError,
    ) -> Response:
        custom = exc_config.try_custom_render(request, exc)
        if custom is not None:
            return custom

        # Preserve FastAPI's `detail` list contract while also providing Laravel `errors` map
        errors_map: dict[str, list[str]] = {}
        for err in exc.errors():
            loc = [str(part) for part in err.get("loc", ()) if part not in {"body", "query", "path"}]
            key = ".".join(loc) if loc else "_root"
            errors_map.setdefault(key, []).append(str(err.get("msg", "Invalid value.")))

        return JSONResponse(
            {
                "detail": exc.errors(),
                "message": "The given data was invalid.",
                "errors": errors_map,
            },
            status_code=422,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_exception(request: Request, exc: Exception) -> Response:
        exc_config.report_exception(exc, request)
        custom = exc_config.try_custom_render(request, exc)
        if custom is not None:
            return custom

        cfg = settings()
        request_id = getattr(request.state, "request_id", None)
        if cfg.debug and not cfg.production:
            detail = f"{type(exc).__name__}: {exc}"
        else:
            detail = "Internal Server Error."

        if _is_api_request(request) or _is_webhook_request(request) or _is_inertia_request(request):
            body: dict[str, Any] = {"detail": detail, "code": "internal_server_error"}
            if request_id:
                body["request_id"] = request_id
            return JSONResponse(body, status_code=500)

        return _render_html_error(500, "Server Error", detail)


__all__ = [
    "ExceptionConfig",
    "install_exception_handlers",
]
