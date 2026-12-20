"""Laravel-style Web routes using Inertia.render() plus static public asset serving.

Every page route is declared here in Python (single source of truth) and renders
its React view from `resources/js/pages/` via `Inertia.render(request, ...)`.
API (`/api/*`), storage (`/storage/*`), and OpenAPI docs routes are never intercepted.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse

from app.core.Inertia import BUILD_DIR, Inertia, PUBLIC_DIR
from app.core.Security import optional_user
from app.http.controllers.WebController import WebController
from app.models import User


_RESERVED_PREFIXES = (
    "api",
    "api/",
    "storage",
    "storage/",
    "docs",
    "redoc",
    "openapi.json",
)

router = APIRouter(include_in_schema=False)


# ------------------------------------------------------------------
# Server-driven Inertia page routes (Laravel routes/web.php style)
# ------------------------------------------------------------------

@router.get("/")
def web_home():
    return WebController.home()


@router.get("/login")
def web_login(request: Request, user: User | None = Depends(optional_user)):
    return WebController.login(request, user)


@router.get("/register")
def web_register(request: Request, user: User | None = Depends(optional_user)):
    return WebController.register(request, user)


@router.get("/forgot-password")
def web_forgot_password(request: Request, user: User | None = Depends(optional_user)):
    return WebController.forgot_password(request, user)


@router.get("/reset-password")
def web_reset_password(request: Request, user: User | None = Depends(optional_user)):
    return WebController.reset_password(request, user)


@router.get("/dashboard")
def web_dashboard(request: Request, user: User | None = Depends(optional_user)):
    return WebController.dashboard(request, user)


@router.get("/projects/{id}/editor")
def web_editor(id: int, request: Request, user: User | None = Depends(optional_user)):
    return WebController.editor(request, id, user)


@router.get("/workflows/{workflowId}")
def web_workflow(workflowId: str, request: Request, user: User | None = Depends(optional_user)):
    return WebController.workflow(request, workflowId, user)


@router.get("/projects/{id}/workflows/{workflowId}")
def web_project_workflow(
    id: int,
    workflowId: str,
    request: Request,
    user: User | None = Depends(optional_user),
):
    return WebController.workflow(request, workflowId, user, project_id=id)


@router.get("/projects/{id}/ai-studio")
def web_ai_studio(id: int, request: Request, user: User | None = Depends(optional_user)):
    return WebController.ai_studio(request, id, user)


@router.get("/profile")
def web_profile(request: Request, user: User | None = Depends(optional_user)):
    return WebController.profile(request, user)


@router.get("/settings")
def web_settings(request: Request, user: User | None = Depends(optional_user)):
    return WebController.settings(request, user)


@router.get("/settings/telegram")
def web_telegram_manager(request: Request, user: User | None = Depends(optional_user)):
    return WebController.telegram_manager(request, user)


# ------------------------------------------------------------------
# Compiled Vite assets (public/build/) and static public files
# ------------------------------------------------------------------

def _safe_public_file(base: Path, relative_path: str) -> Path | None:
    if not relative_path or "\x00" in relative_path:
        return None
    normalized = relative_path.replace("\\", "/").lstrip("/")
    if not normalized:
        return None
    candidate = (base / normalized).resolve()
    if not candidate.is_relative_to(base):
        return None
    if candidate.is_symlink() or not candidate.is_file():
        return None
    return candidate


@router.get("/{full_path:path}")
def serve_public_asset_or_fallback(full_path: str):
    clean = full_path.lstrip("/")
    for prefix in _RESERVED_PREFIXES:
        if clean == prefix or clean.startswith(prefix):
            raise HTTPException(status_code=404, detail="Not found")

    # 1. Compiled Vite build assets (public/build/...)
    built_asset = _safe_public_file(BUILD_DIR, clean)
    if built_asset is not None:
        return FileResponse(built_asset)

    # 2. Static public files (public/assets/..., public/icons/...)
    public_asset = _safe_public_file(PUBLIC_DIR, clean)
    if public_asset is not None:
        return FileResponse(public_asset)

    # 3. Missing file-like assets return 404 (never HTML fallback)
    if "." in Path(clean).name:
        raise HTTPException(status_code=404, detail="Asset not found")

    # 4. Unknown web path redirects to /dashboard (matching previous SPA catch-all)
    return Inertia.redirect("/dashboard")
