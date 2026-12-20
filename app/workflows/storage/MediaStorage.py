"""Canonical storage paths for CLIPTORA media, workflows, browser data, and models."""
from __future__ import annotations

from pathlib import Path

from app.services.storage.StorageManager import (
    Storage,
    resolve_stored_path,
    to_portable_path,
)


def storage_root() -> Path:
    """Return the canonical storage root (honors CLIPTORA_STORAGE_ROOT and Settings.storage_path)."""
    return Storage.root()


def media_root() -> Path:
    """Canonical root for every project media asset (storage/app/private/projects or CLIPTORA_MEDIA_ROOT)."""
    return Storage.disk("projects").root


def workflows_root() -> Path:
    """Canonical root for workflow workspaces (storage/app/private/workflows or CLIPTORA_WORKFLOW_ROOT)."""
    return Storage.disk("workflows").root


def browser_profiles_root() -> Path:
    """Canonical private folder for browser profiles (storage/app/private/browser/profiles)."""
    return Storage.disk("browser").path("profiles")


def browser_sessions_root() -> Path:
    """Canonical private folder for browser session pickles (storage/app/private/browser/sessions)."""
    return Storage.disk("browser").path("sessions")


def models_root() -> Path:
    """Canonical root for local AI models (storage/models or CLIPTORA_MODELS_ROOT)."""
    return Storage.disk("models").root


def project_media_dir(user_id: int, project_id: int) -> Path:
    user = int(user_id)
    project = int(project_id)

    if user <= 0 or project <= 0:
        raise ValueError(
            "User and project IDs must be positive integers"
        )

    return media_root() / str(user) / str(project)


def run_media_dir(workdir: Path) -> Path:
    """Resolve the media folder belonging to a workflow run."""
    path = Path(workdir).expanduser().resolve()

    if (
        path.parent.name != "runs"
        or not path.name.isdecimal()
        or not path.parent.parent.name.isdecimal()
        or not path.parent.parent.parent.name.isdecimal()
    ):
        raise ValueError(
            "Expected a workflow workspace shaped as "
            "<workflow_root>/<user>/<project>/runs/<run_id>"
        )

    user_id = int(path.parent.parent.parent.name)
    project_id = int(path.parent.parent.name)
    run_id = int(path.name)

    if user_id <= 0 or project_id <= 0 or run_id <= 0:
        raise ValueError(
            "Workflow workspace IDs must be positive integers"
        )

    return (
        project_media_dir(user_id, project_id)
        / "workflow-runs"
        / str(run_id)
    )


__all__ = [
    "browser_profiles_root",
    "browser_sessions_root",
    "media_root",
    "models_root",
    "project_media_dir",
    "resolve_stored_path",
    "run_media_dir",
    "storage_root",
    "to_portable_path",
    "workflows_root",
]
