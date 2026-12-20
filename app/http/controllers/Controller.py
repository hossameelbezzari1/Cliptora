"""Base HTTP Controller class providing thin, brand-agnostic response & authorization helpers.

Delegates all work to existing specialized infrastructure (`Inertia`, `ResponseNegotiation`,
`ApiResource`, `Gate`). Contains no domain logic, no DB queries, and no branding.
"""

from __future__ import annotations

from collections.abc import AsyncIterable, Iterable
from pathlib import Path
from typing import Any

from fastapi import Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response, StreamingResponse

from app.core.Inertia import Inertia
from app.http.ResponseNegotiation import ResponseFormat, respond as negotiate_respond
from app.http.resources.ApiResource import (
    download_response,
    json_response,
    no_content as make_no_content,
    redirect_response,
    stream_response,
)
from app.policies.Gate import Gate


class Controller:
    """Base class for all concrete HTTP controllers."""

    def render(
        self,
        request: Request,
        component: str,
        props: dict[str, Any] | None = None,
        *,
        title: str | None = None,
        status_code: int = 200,
    ) -> Response:
        """Render an Inertia page with centrally formatted page title."""
        resolved_title = Inertia.page_title(title) if title else None
        return Inertia.render(
            request,
            component,
            props,
            status_code=status_code,
            title=resolved_title,
        )

    def respond(
        self,
        request: Request,
        *,
        data: Any = None,
        component: str | None = None,
        props: dict[str, Any] | None = None,
        html_content: str | None = None,
        title: str | None = None,
        status_code: int = 200,
        headers: dict[str, str] | None = None,
        format_override: ResponseFormat | None = None,
    ) -> Response:
        """Return a negotiated JSON, Inertia, or HTML response."""
        resolved_title = Inertia.page_title(title) if title else None
        return negotiate_respond(
            request,
            data=data,
            component=component,
            props=props,
            html_content=html_content,
            title=resolved_title,
            status_code=status_code,
            headers=headers,
            format_override=format_override,
        )

    def json(
        self,
        data: Any,
        *,
        status_code: int = 200,
        headers: dict[str, str] | None = None,
    ) -> JSONResponse:
        return json_response(data, status_code=status_code, headers=headers)

    def redirect(
        self,
        url: str,
        *,
        status_code: int = 302,
        headers: dict[str, str] | None = None,
    ) -> RedirectResponse:
        return redirect_response(url, status_code=status_code, headers=headers)

    def no_content(self, headers: dict[str, str] | None = None) -> Response:
        return make_no_content(headers=headers)

    def download(
        self,
        path: Path | str,
        filename: str | None = None,
        *,
        media_type: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> FileResponse:
        return download_response(path, filename=filename, media_type=media_type, headers=headers)

    def stream(
        self,
        content: Iterable[bytes] | AsyncIterable[bytes],
        *,
        media_type: str = "application/octet-stream",
        status_code: int = 200,
        headers: dict[str, str] | None = None,
    ) -> StreamingResponse:
        return stream_response(
            content,
            media_type=media_type,
            status_code=status_code,
            headers=headers,
        )

    def authorize(
        self,
        request_or_user: Request | Any,
        ability: str,
        *args: Any,
        message: str | None = None,
    ) -> None:
        if isinstance(request_or_user, Request):
            from app.http.middleware.BuiltinMiddleware import resolve_request_user

            user = resolve_request_user(request_or_user)
        else:
            user = request_or_user
        Gate.authorize(user, ability, *args, message=message)


__all__ = ["Controller"]
