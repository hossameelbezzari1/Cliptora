"""Laravel-inspired filesystem disk configuration for CLIPTORA.

All disks resolve relative to the configured storage root (default: <PROJECT_ROOT>/storage).
Private disks are never exposed through the public /storage HTTP mount.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from app.core.Config import PROJECT_ROOT, settings


Visibility = Literal["private", "public"]


@dataclass(frozen=True)
class DiskConfig:
    name: str
    driver: Literal["local", "s3"]
    root: Path
    visibility: Visibility = "private"
    url_prefix: str | None = None
    env_override: str | None = None


def storage_base_path() -> Path:
    configured = os.environ.get("CLIPTORA_STORAGE_ROOT", "").strip()
    if configured:
        return Path(configured).expanduser().resolve()
    try:
        return settings().storage_path
    except Exception:
        return (PROJECT_ROOT / "storage").resolve()


def _resolve_root(default_path: Path, env_var: str | None = None) -> Path:
    if env_var:
        override = os.environ.get(env_var, "").strip()
        if override:
            return Path(override).expanduser().resolve()
    return default_path.resolve()


def filesystem_disks(base: Path | None = None) -> dict[str, DiskConfig]:
    """Return canonical disk configurations following the CLIPTORA storage layout."""
    root = (base or storage_base_path()).resolve()
    return {
        "local": DiskConfig(
            name="local",
            driver="local",
            root=root / "app" / "private",
            visibility="private",
        ),
        "blobs": DiskConfig(
            name="blobs",
            driver="local",
            root=_resolve_root(root / "app" / "private" / "blobs", "CLIPTORA_BLOBS_ROOT"),
            visibility="private",
            env_override="CLIPTORA_BLOBS_ROOT",
        ),
        "projects": DiskConfig(
            name="projects",
            driver="local",
            root=_resolve_root(root / "app" / "private" / "projects", "CLIPTORA_MEDIA_ROOT"),
            visibility="private",
            env_override="CLIPTORA_MEDIA_ROOT",
        ),
        "workflows": DiskConfig(
            name="workflows",
            driver="local",
            root=_resolve_root(root / "app" / "private" / "workflows", "CLIPTORA_WORKFLOW_ROOT"),
            visibility="private",
            env_override="CLIPTORA_WORKFLOW_ROOT",
        ),
        "browser": DiskConfig(
            name="browser",
            driver="local",
            root=root / "app" / "private" / "browser",
            visibility="private",
        ),
        "public": DiskConfig(
            name="public",
            driver="local",
            root=root / "app" / "public",
            visibility="public",
            url_prefix="/storage",
        ),
        "cache": DiskConfig(
            name="cache",
            driver="local",
            root=root / "cache",
            visibility="private",
        ),
        "temp": DiskConfig(
            name="temp",
            driver="local",
            root=root / "temp",
            visibility="private",
        ),
        "models": DiskConfig(
            name="models",
            driver="local",
            root=_resolve_root(root / "models", "CLIPTORA_MODELS_ROOT"),
            visibility="private",
            env_override="CLIPTORA_MODELS_ROOT",
        ),
        "logs": DiskConfig(
            name="logs",
            driver="local",
            root=root / "logs",
            visibility="private",
        ),
    }


DEFAULT_RETENTION_HOURS = {
    "temp": 24,
    "cache": 24 * 7,
    "artifacts": 24 * 30,
    "orphan_blobs": 24 * 3,
}

STORAGE_LAYOUT_DIRS = (
    "app/private/blobs",
    "app/private/users",
    "app/private/projects",
    "app/private/workflows",
    "app/private/browser/profiles",
    "app/private/browser/sessions",
    "app/public/avatars",
    "app/public/thumbnails",
    "cache/ai",
    "cache/media",
    "cache/transcripts",
    "cache/workflow",
    "models/llm",
    "models/whisper",
    "models/tts",
    "models/other",
    "logs",
    "temp/uploads",
    "temp/downloads",
    "temp/processing",
)
