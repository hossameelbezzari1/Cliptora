"""Shared workflow-side dispatch for explicit Browser Bridge node operations."""
from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path
from typing import Any

from sqlalchemy import select

from app.core.Database import SessionLocal
from app.core.Encryption import decrypt
from app.models import BrowserAccount, BrowserConnection, Credential, MediaAsset, WorkflowRun
from app.services.BrowserBridgeService import browser_bridge, wait_for_job
from app.workflows.engine.InputResolver import resolve_input_path


def workflow_identity(workdir: Path) -> tuple[int, int, int]:
    try:
        run_id = int(Path(workdir).resolve().name)
    except (TypeError, ValueError) as exc:
        raise ValueError("Browser Bridge requires a persisted workflow run") from exc
    with SessionLocal() as db:
        run = db.get(WorkflowRun, run_id)
        if run is None:
            raise ValueError("Browser Bridge workflow run was not found")
        return run.user_id, run.project_id, run.id


def _upstream(outputs: dict[str, Any], value: Any) -> Any:
    if not isinstance(value, str) or not value.strip():
        return value
    try:
        return resolve_input_path(outputs, value.strip())
    except (KeyError, IndexError, TypeError, ValueError, AttributeError):
        return value


def _upstream_media_id(
    outputs: dict[str, Any],
    media_input: str,
) -> int | None:
    """Resolve a sibling media id for a selected upstream path.

    Project-producing nodes expose both ``video_path`` and ``media_id``.
    The stable database id is a safer ownership key than relying only on a
    platform-specific string representation of the same Windows path.
    """
    parts = media_input.strip().split(".")
    if len(parts) < 2:
        return None

    candidates = [
        ".".join((*parts[:-1], "media_id")),
    ]
    if parts[-1] == "video_path":
        candidates.append(
            ".".join((*parts[:-1], "video", "media_id"))
        )

    for candidate in candidates:
        value = _upstream(outputs, candidate)
        if type(value) is int and value > 0:
            return value

    return None


def clean_parameters(settings: dict[str, Any], outputs: dict[str, Any],
                     allowed: set[str]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key in allowed:
        if key not in settings:
            continue
        value = _upstream(outputs, settings[key])
        if isinstance(value, str):
            value = value.strip()
            if len(value) > 20_000:
                raise ValueError(f"{key} exceeds the Browser Bridge limit")
        if isinstance(value, list) and len(value) > 500:
            raise ValueError(f"{key} exceeds the Browser Bridge list limit")
        if isinstance(value, (str, int, float, bool, list, dict)) or value is None:
            result[key] = value
    return result


def dispatch_bridge_operation(
    *, provider: str, operation: str, node: dict[str, Any], outputs: dict[str, Any],
    workdir: Path, parameters: dict[str, Any], media_input: str | None = None,
) -> dict[str, Any]:
    settings = node.get("settings") or {}
    user_id, project_id, run_id = workflow_identity(Path(workdir))
    credential_id = settings.get("credential_id")
    if type(credential_id) is not int or credential_id < 1:
        raise ValueError(f"Select a {provider.title()} Browser Bridge credential")
    with SessionLocal() as db:
        credential = db.scalar(select(Credential).where(
            Credential.id == credential_id, Credential.user_id == user_id,
            Credential.provider == provider, Credential.auth_type == "browser_bridge",
        ))
        if credential is None:
            raise ValueError(f"Selected credential is not a {provider.title()} Browser Bridge account")
        secret = decrypt(credential.encrypted_data)
        account_id = secret.get("browser_account_id")
        connection_id = secret.get("connection_id")
        if type(account_id) is not int or not isinstance(connection_id, str):
            raise ValueError("Browser Bridge credential is invalid")
        account = db.scalar(select(BrowserAccount).where(
            BrowserAccount.id == account_id, BrowserAccount.user_id == user_id,
            BrowserAccount.connection_id == connection_id,
            BrowserAccount.provider == provider,
        ))
        connection = db.scalar(select(BrowserConnection).where(
            BrowserConnection.id == connection_id, BrowserConnection.user_id == user_id,
        ))
        if account is None or connection is None:
            raise ValueError("Browser Bridge account is no longer connected")
        if account.session_status == "login_required":
            raise ValueError(f"Reconnect {account.account_name} in Chrome before running this node")
        if media_input:
            selected = _upstream(outputs, media_input)
            if not isinstance(selected, str) or not selected.strip():
                raise ValueError("Select a project-owned media source")
            path = Path(selected).resolve()
            media = db.scalar(select(MediaAsset).where(
                MediaAsset.project_id == project_id, MediaAsset.disk_path == str(path)
            ))

            # A workflow artifact can preserve the canonical media id even
            # when a Windows path string is normalized differently between
            # the rendering and Browser Bridge processes. Fall back to that
            # project-scoped id, but only when its canonical path is exactly
            # the selected path. This keeps the ownership boundary intact.
            if media is None:
                media_id = _upstream_media_id(outputs, media_input)
                if media_id is not None:
                    candidate = db.scalar(select(MediaAsset).where(
                        MediaAsset.id == media_id,
                        MediaAsset.project_id == project_id,
                    ))
                    from app.workflows.storage.MediaStorage import resolve_stored_path
                    if candidate is not None:
                        candidate_path = resolve_stored_path(candidate.disk_path).resolve()
                        if candidate_path == path:
                            media = candidate
                            path = candidate_path

            # Recovery/Execute Step can supply a restored artifact without
            # the sibling media id in its live output map. Keep the fallback
            # project-scoped and compare canonical paths in Python so Windows
            # path normalization cannot cause a false ownership failure.
            if media is None:
                from app.workflows.storage.MediaStorage import resolve_stored_path
                candidates = db.scalars(select(MediaAsset).where(
                    MediaAsset.project_id == project_id,
                )).all()
                for candidate in candidates:
                    candidate_path = resolve_stored_path(candidate.disk_path).resolve()
                    if candidate_path == path:
                        media = candidate
                        path = candidate_path
                        break

            if media is None or not path.is_file():
                raise ValueError("Browser Bridge media must belong to this CLIPTORA project")
            parameters["media_asset_id"] = media.id
            parameters["media_name"] = media.name
            parameters["media_kind"] = media.kind
        canonical = json.dumps(parameters, sort_keys=True, ensure_ascii=False, default=str)
        key = hashlib.sha256(
            f"bridge:v1:{run_id}:{node.get('id')}:{provider}:{operation}:{canonical}".encode()
        ).hexdigest()
        timeout = settings.get("timeout_seconds", 900)
        if type(timeout) is not int or not 30 <= timeout <= 7200:
            raise ValueError("Browser Bridge timeout must be 30 to 7200 seconds")
        job = browser_bridge.create_job(
            db, user_id=user_id, connection_id=connection_id, account_id=account.id,
            provider=provider, operation=operation, parameters=parameters,
            idempotency_key=key, workflow_run_id=run_id,
            node_id=str(node.get("id") or "browser_bridge"), credential_id=credential_id,
            timeout_seconds=timeout,
        )
        job_id = job.id
    result = asyncio.run(wait_for_job(
        job_id, timeout, node.get("_cancelled_callback"), node.get("_progress_callback")
    ))
    if not isinstance(result, dict):
        raise RuntimeError("Browser Bridge returned an invalid result")
    return {"status": "completed", "job_id": job_id, **result}


CONNECTION_METHOD = {
    "type": "string", "title": "Connection method",
    "enum": ["browser_bridge", "browser_session"], "default": "browser_bridge",
    "group": "Connection",
}
CREDENTIAL_FIELD = {
    "type": "integer", "title": "Credential", "widget": "credential",
    "minimum": 1, "group": "Connection",
}
ACCOUNT_FIELD = {
    "type": "string", "title": "Account", "widget": "browser_account",
    "optional": True, "group": "Connection",
}
TIMEOUT_FIELD = {
    "type": "integer", "title": "Timeout", "minimum": 30, "maximum": 7200,
    "default": 900, "group": "Execution",
}

