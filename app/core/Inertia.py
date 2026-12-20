"""Laravel-style Inertia.render() adapter for FastAPI + React.

Usage in any FastAPI web route or controller:

    from app.core.Inertia import Inertia, lazy

    @router.get("/dashboard")
    def dashboard(request: Request):
        return Inertia.render(request, "HomePage", {
            "title": "Dashboard — Cliptora",
            "stats": lazy(lambda: {"projects": 3}),
        })

Protocol:
- Initial browser load (no `X-Inertia: true` header): returns HTML with the page
  payload safely embedded inside `<script id="inertia-page" type="application/json">`.
- Client SPA visit (`X-Inertia: true` header): returns JSON `{component, props, url, version, route}`
  with `X-Inertia: true` and `Vary: X-Inertia`.
- Asset version mismatch on GET (`X-Inertia-Version` != current): returns `409` with
  `X-Inertia-Location` so stale browser tabs perform a clean full reload.
- Partial reloads (`X-Inertia-Partial-Component` + `X-Inertia-Partial-Data`): evaluates
  and returns only requested props plus `always(...)` props.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from app.core.Config import PROJECT_ROOT, settings


PUBLIC_DIR = (PROJECT_ROOT / "public").resolve()
BUILD_DIR = (PUBLIC_DIR / "build").resolve()
DEV_INDEX_FILE = (PROJECT_ROOT / "index.html").resolve()

_COMPONENT_PATTERN = re.compile(r"^[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*$")
_PARAM_PATTERN = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)(?::[^}]+)?\}")
_TITLE_PATTERN = re.compile(r"<title>.*?</title>", re.IGNORECASE | re.DOTALL)


@dataclass(frozen=True)
class LazyProp:
    """Prop evaluated ONLY during explicit partial reloads (`only=[key]`)."""

    factory: Callable[[], Any]


@dataclass(frozen=True)
class AlwaysProp:
    """Prop ALWAYS included even during partial reloads (e.g. shared auth/errors)."""

    value: Any


def lazy(factory: Callable[[], Any]) -> LazyProp:
    if not callable(factory):
        raise TypeError("lazy() expects a callable")
    return LazyProp(factory=factory)


def always(value: Any) -> AlwaysProp:
    return AlwaysProp(value=value)


def _safe_json_for_html(payload: dict[str, Any]) -> str:
    """Serialize JSON safely for embedding inside an HTML `<script type='application/json'>` tag."""
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return (
        raw.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _is_inertia_request(request: Request) -> bool:
    return request.headers.get("x-inertia", "").strip().lower() == "true"


def _request_url(request: Request) -> str:
    path = request.url.path or "/"
    query = request.url.query
    return f"{path}?{query}" if query else path


def _route_pattern(request: Request) -> str | None:
    route = request.scope.get("route")
    raw_path = getattr(route, "path", None)
    if not isinstance(raw_path, str) or not raw_path:
        return None
    return _PARAM_PATTERN.sub(r":\1", raw_path)


def _asset_version() -> str:
    index_file = (BUILD_DIR / "index.html").resolve()
    if index_file.is_relative_to(BUILD_DIR) and index_file.is_file() and not index_file.is_symlink():
        try:
            digest = hashlib.sha256(index_file.read_bytes()).hexdigest()
            return digest[:16]
        except OSError:
            pass
    return "dev"


def _html_template() -> str:
    built = (BUILD_DIR / "index.html").resolve()
    if built.is_relative_to(BUILD_DIR) and built.is_file() and not built.is_symlink():
        return built.read_text(encoding="utf-8")
    if DEV_INDEX_FILE.is_file() and not DEV_INDEX_FILE.is_symlink():
        return DEV_INDEX_FILE.read_text(encoding="utf-8")
    app_name = html.escape(settings().app_name, quote=False)
    locale = html.escape(settings().app_locale, quote=False)
    return (
        f'<!doctype html><html lang="{locale}"><head><meta charset="UTF-8"/>'
        f'<title>{app_name}</title></head><body><div id="root"></div></body></html>'
    )


def _inject_page_into_html(template: str, page: dict[str, Any], title: str | None = None) -> str:
    document = template
    if title:
        safe_title = html.escape(str(title), quote=False)
        if _TITLE_PATTERN.search(document):
            document = _TITLE_PATTERN.sub(f"<title>{safe_title}</title>", document, count=1)
        elif "</head>" in document:
            document = document.replace("</head>", f"<title>{safe_title}</title></head>", 1)

    encoded = _safe_json_for_html(page)
    script_tag = f'<script id="inertia-page" type="application/json">{encoded}</script>'
    if "</body>" in document:
        return document.replace("</body>", f"{script_tag}</body>", 1)
    return document + script_tag


def _resolve_props(
    raw_props: dict[str, Any],
    *,
    partial_only: set[str] | None,
) -> dict[str, Any]:
    resolved: dict[str, Any] = {}
    for key, value in raw_props.items():
        if isinstance(value, AlwaysProp):
            actual = value.value() if callable(value.value) else value.value
            resolved[key] = jsonable_encoder(actual)
            continue

        if partial_only is not None:
            if key not in partial_only:
                continue
            if isinstance(value, LazyProp):
                resolved[key] = jsonable_encoder(value.factory())
            elif callable(value):
                resolved[key] = jsonable_encoder(value())
            else:
                resolved[key] = jsonable_encoder(value)
        else:
            if isinstance(value, LazyProp):
                continue
            actual = value() if callable(value) else value
            resolved[key] = jsonable_encoder(actual)
    return resolved


class InertiaEngine:
    """Laravel-style Inertia facade: `Inertia.render(request, component, props)`."""

    def __init__(self) -> None:
        self._shared: dict[str, Any] = {}
        self._shared_resolvers: list[Callable[[Request], dict[str, Any]]] = []

    def share(self, key: str, value: Any) -> None:
        """Register a globally shared prop (value or callable)."""
        self._shared[key] = value

    def share_resolver(self, resolver: Callable[[Request], dict[str, Any]]) -> None:
        """Register a per-request shared props resolver (similar to HandleInertiaRequests::share)."""
        if resolver not in self._shared_resolvers:
            self._shared_resolvers.append(resolver)

    def clear_shared(self) -> None:
        self._shared.clear()
        self._shared_resolvers.clear()

    def version(self) -> str:
        return _asset_version()

    def page_title(self, section: str) -> str:
        """Format a section title using the dynamically configured application name."""
        app_name = settings().app_name
        clean = str(section or "").strip()
        if not clean:
            return app_name
        if app_name in clean:
            return clean
        return f"{clean} — {app_name}"

    def location(self, url: str) -> Response:
        """Force a full browser visit/reload to `url` (Inertia 409 protocol)."""
        return Response(status_code=409, headers={"X-Inertia-Location": url, "Vary": "X-Inertia"})

    def redirect(self, url: str, *, status_code: int = 302) -> RedirectResponse:
        """Server-side redirect that works cleanly for both browser visits and X-Inertia XHR."""
        return RedirectResponse(url=url, status_code=status_code)

    def render(
        self,
        request: Request,
        component: str,
        props: dict[str, Any] | None = None,
        *,
        status_code: int = 200,
        title: str | None = None,
    ) -> Response:
        """Render a React page component from Python just like Laravel's `Inertia::render()`."""
        clean_component = str(component or "").strip().strip("/")
        if not _COMPONENT_PATTERN.fullmatch(clean_component):
            raise ValueError(f"Invalid Inertia page component name: {component!r}")

        current_version = self.version()
        is_inertia = _is_inertia_request(request)
        current_url = _request_url(request)

        # Asset version check on Inertia GET visits
        client_version = request.headers.get("x-inertia-version", "").strip()
        if (
            is_inertia
            and request.method.upper() == "GET"
            and client_version
            and client_version != current_version
        ):
            return self.location(current_url)

        merged: dict[str, Any] = dict(self._shared)
        request_shared = getattr(request.state, "inertia_shared", None)
        if isinstance(request_shared, dict):
            merged.update(request_shared)
        for resolver in self._shared_resolvers:
            extra = resolver(request)
            if isinstance(extra, dict):
                merged.update(extra)
        if props:
            merged.update(props)

        # Partial reload detection
        partial_component = request.headers.get("x-inertia-partial-component", "").strip()
        partial_data = request.headers.get("x-inertia-partial-data", "").strip()
        partial_only: set[str] | None = None
        if is_inertia and partial_component == clean_component and partial_data:
            partial_only = {item.strip() for item in partial_data.split(",") if item.strip()}

        resolved_props = _resolve_props(merged, partial_only=partial_only)
        resolved_title = title or (
            resolved_props.get("title") if isinstance(resolved_props.get("title"), str) else None
        )

        page_payload: dict[str, Any] = {
            "component": clean_component,
            "props": resolved_props,
            "url": current_url,
            "version": current_version,
            "route": _route_pattern(request),
            "params": dict(request.path_params),
        }

        if is_inertia:
            return JSONResponse(
                content=page_payload,
                status_code=status_code,
                headers={
                    "X-Inertia": "true",
                    "Vary": "X-Inertia",
                    "Cache-Control": "no-store",
                },
            )

        html_body = _inject_page_into_html(
            _html_template(),
            page_payload,
            title=resolved_title,
        )
        return HTMLResponse(
            content=html_body,
            status_code=status_code,
            headers={
                "Vary": "X-Inertia",
                "Cache-Control": "no-store",
            },
        )


Inertia = InertiaEngine()

__all__ = [
    "AlwaysProp",
    "Inertia",
    "InertiaEngine",
    "LazyProp",
    "always",
    "lazy",
]
