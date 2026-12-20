"""Centralized static public asset serving and SPA web fallback handler.

Separates compiled Vite assets (`public/build/`) and explicitly public files (`public/`)
from business routing in `routes/web.py`. Private storage is never exposed here.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import FileResponse

from app.core.Inertia import BUILD_DIR, Inertia, PUBLIC_DIR


def safe_public_file(base: Path, relative_path: str) -> Path | None:
    """Resolve a relative path safely within `base`, rejecting traversal and symlinks."""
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


def serve_public_asset_or_fallback(fallback_path: str):
    """Serve compiled Vite assets or public static files, 404 missing file-like assets,
    and redirect unknown web routes to `/dashboard`.
    """
    clean = fallback_path.lstrip("/")

    built_asset = safe_public_file(BUILD_DIR, clean)
    if built_asset is not None:
        return FileResponse(built_asset)

    public_asset = safe_public_file(PUBLIC_DIR, clean)
    if public_asset is not None:
        return FileResponse(public_asset)

    if "." in Path(clean).name:
        raise HTTPException(status_code=404, detail="Asset not found")

    return Inertia.redirect("/dashboard")


__all__ = [
    "BUILD_DIR",
    "PUBLIC_DIR",
    "safe_public_file",
    "serve_public_asset_or_fallback",
]
