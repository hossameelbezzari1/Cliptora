"""Centralized Laravel-inspired content negotiation with typed ResponseFormat."""

from __future__ import annotations

from enum import Enum
from typing import Any

from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import HTMLResponse, JSONResponse, Response

from app.core.Inertia import Inertia


class ResponseFormat(str, Enum):
    """Typed HTTP response representations."""

    JSON = "json"
    INERTIA = "inertia"
    HTML = "html"


def is_inertia(request: Request) -> bool:
    """True when the request carries the Inertia protocol header (`X-Inertia: true`)."""
    return request.headers.get("x-inertia", "").strip().lower() == "true"


def is_json(request: Request) -> bool:
    """True when the request payload Content-Type is JSON (does NOT imply JSON response)."""
    content_type = request.headers.get("content-type", "").lower()
    return "application/json" in content_type or "+json" in content_type


def accepts(request: Request, media_type: str) -> bool:
    """True if the client's Accept header permits `media_type`."""
    accept = request.headers.get("accept", "*/*").lower()
    target = media_type.lower()
    if target in accept or "*/*" in accept:
        return True
    if "/" in target:
        major = target.split("/", 1)[0]
        if f"{major}/*" in accept:
            return True
    return False


def wants_json(request: Request) -> bool:
    """True when the client explicitly prefers JSON over HTML/Inertia."""
    if is_inertia(request):
        return False
    accept = request.headers.get("accept", "").lower()
    if not accept:
        return False
    first_token = accept.split(",", 1)[0].strip()
    return "application/json" in first_token or "+json" in first_token


def expects_json(request: Request) -> bool:
    """True when the route or client expects a JSON API response.

    Honors explicit route/group `ResponseFormat` first so API routes preserve their
    JSON contract even when a browser or client sends generic Accept headers.
    """
    explicit = getattr(request.state, "response_format", None)
    if explicit is ResponseFormat.JSON:
        return True
    if explicit in {ResponseFormat.INERTIA, ResponseFormat.HTML}:
        return False
    if is_inertia(request):
        return False
    path = request.url.path or ""
    if path.startswith("/api/"):
        return True
    return wants_json(request)


def negotiate_format(request: Request, *, default: ResponseFormat | None = None) -> ResponseFormat:
    """Determine the canonical `ResponseFormat` for the current request."""
    explicit = getattr(request.state, "response_format", None)
    if isinstance(explicit, ResponseFormat):
        return explicit
    if is_inertia(request):
        return ResponseFormat.INERTIA
    if expects_json(request):
        return ResponseFormat.JSON
    if default is not None:
        return default
    return ResponseFormat.INERTIA


def respond(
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
    """Return the appropriate FastAPI/Starlette response for the negotiated format."""
    target = format_override or negotiate_format(
        request,
        default=ResponseFormat.INERTIA if component else ResponseFormat.JSON,
    )

    if target is ResponseFormat.JSON:
        return JSONResponse(
            content=jsonable_encoder(data),
            status_code=status_code,
            headers=headers,
        )

    if target is ResponseFormat.HTML and html_content is not None:
        return HTMLResponse(
            content=html_content,
            status_code=status_code,
            headers=headers,
        )

    if component is not None:
        response = Inertia.render(
            request,
            component,
            props if props is not None else (data if isinstance(data, dict) else {}),
            status_code=status_code,
            title=title,
        )
        if headers:
            for k, v in headers.items():
                response.headers[k] = v
        return response

    return JSONResponse(
        content=jsonable_encoder(data),
        status_code=status_code,
        headers=headers,
    )


__all__ = [
    "ResponseFormat",
    "accepts",
    "expects_json",
    "is_inertia",
    "is_json",
    "negotiate_format",
    "respond",
    "wants_json",
]
