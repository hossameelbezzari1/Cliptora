"""Web and production SPA routes.

Serves compiled frontend assets from public/build and static assets from public/
without ever intercepting API, OpenAPI, or public storage paths.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.core.Config import PROJECT_ROOT


PUBLIC_DIR = (PROJECT_ROOT / "public").resolve()
BUILD_DIR = (PUBLIC_DIR / "build").resolve()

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


def _spa_index() -> Path | None:
    index = (BUILD_DIR / "index.html").resolve()
    if index.is_relative_to(BUILD_DIR) and index.is_file() and not index.is_symlink():
        return index
    return None


@router.get("/")
def serve_spa_root():
    index = _spa_index()
    if index is None:
        raise HTTPException(
            status_code=404,
            detail="Frontend build not found. Run `npm run build` or start Vite with `npm run dev`.",
        )
    return FileResponse(index)


@router.get("/{full_path:path}")
def serve_spa_or_public_asset(full_path: str):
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

    # 3. Client-side SPA route fallback (never for file-like missing assets)
    if "." in Path(clean).name:
        raise HTTPException(status_code=404, detail="Asset not found")

    index = _spa_index()
    if index is None:
        raise HTTPException(
            status_code=404,
            detail="Frontend build not found. Run `npm run build` or start Vite with `npm run dev`.",
        )
    return FileResponse(index)
