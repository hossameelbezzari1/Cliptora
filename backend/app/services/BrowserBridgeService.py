"""Authenticated CLIPTORA Browser Bridge queue and security contracts."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import secrets
import threading
import time
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.Config import settings
from app.core.Encryption import decrypt, encrypt
from app.models import (
    BrowserAccount,
    BrowserAuditLog,
    BrowserConnection,
    BrowserJob,
    Credential,
)
from app.models.Timestamps import now


PROVIDERS = {"youtube", "tiktok", "instagram", "facebook", "google"}
DOMAINS = {
    "youtube": {"youtube.com", "www.youtube.com", "studio.youtube.com"},
    "google": {"accounts.google.com", "myaccount.google.com"},
    "tiktok": {"tiktok.com", "www.tiktok.com"},
    "instagram": {"instagram.com", "www.instagram.com"},
    "facebook": {"facebook.com", "www.facebook.com", "business.facebook.com"},
}
OPERATIONS = {
    "youtube": {
        "discover_accounts", "verify_account", "open_account", "upload_video",
        "get_my_videos", "get_video", "search_videos", "update_video",
        "delete_video", "update_thumbnail", "set_visibility", "get_comments",
        "create_comment", "reply_comment", "update_comment", "delete_comment",
        "moderate_comment", "react_comment", "like_video",
    },
    "tiktok": {
        "discover_accounts", "verify_account", "open_account", "upload_video",
        "get_my_videos", "get_video", "search_videos", "get_comments",
        "reply_comment", "delete_comment",
    },
    "instagram": {
        "discover_accounts", "verify_account", "open_account", "upload_reel",
        "upload_photo", "upload_carousel", "upload_story", "get_my_media",
        "get_media", "get_comments", "reply_comment", "delete_comment",
        "get_account", "get_insights",
    },
    "facebook": {
        "discover_accounts", "verify_account", "open_account", "get_pages",
        "create_post", "upload_video", "upload_reel", "upload_photo", "get_posts",
        "get_comments", "reply_comment", "delete_comment", "get_post",
        "update_post", "delete_post",
    },
}
JOB_STATES = {
    "queued", "waiting_for_browser", "switching_account", "verifying_account",
    "login_required", "awaiting_user_action", "running", "uploading",
    "processing", "completed", "failed", "cancelling", "cancelled",
}
TERMINAL_STATES = {"completed", "failed", "cancelled"}
ACTIVE_STATES = {
    "switching_account", "verifying_account", "running", "uploading", "processing",
    "cancelling", "awaiting_user_action", "login_required",
}

PROTOCOL_VERSION = "2.0"
EXPECTED_EXTENSION_ID = "ldimecocncnabobmngnkmmbihmiffkcd"
COMMANDS = frozenset({
    "navigate", "reload", "back", "forward", "get_url", "get_title",
    "new_tab", "switch_tab", "close_tab", "list_tabs", "activate_tab",
    "click", "double_click", "fill", "type", "clear", "select", "check",
    "uncheck", "exists", "wait", "extract_text", "get_attribute",
    "find_elements", "count_elements", "is_visible", "is_enabled",
    "scroll_into_view", "mouse_move", "mouse_click", "mouse_drag", "hover",
    "press", "scroll", "snapshot", "screenshot", "wait_for_navigation",
    "wait_for_element", "get_visible_text", "download", "download_status",
    "cancel_download", "upload_media", "select_file", "remove_temporary_media",
    "discover_accounts", "get_current_account", "switch_account",
    "verify_account", "get_session_status",
})
REPLAY_SAFE_COMMANDS = frozenset({
    "get_url", "get_title", "list_tabs", "exists", "extract_text",
    "get_attribute", "find_elements", "count_elements", "is_visible",
    "is_enabled", "snapshot", "get_visible_text", "download_status",
    "get_session_status", "wait", "wait_for_navigation", "wait_for_element",
})

_PARAMETERS: dict[str, tuple[set[str], set[str]]] = {
    "navigate": ({"url"}, {"timeout_ms"}),
    "reload": (set(), {"timeout_ms"}), "back": (set(), {"timeout_ms"}),
    "forward": (set(), {"timeout_ms"}), "get_url": (set(), set()),
    "get_title": (set(), set()),
    "new_tab": (set(), {"url", "active", "timeout_ms"}),
    "switch_tab": (set(), {"tab_id", "index"}),
    "close_tab": (set(), {"tab_id"}), "list_tabs": (set(), set()),
    "activate_tab": (set(), {"tab_id"}),
    "click": ({"target"}, {"timeout_ms", "button", "click_count"}),
    "double_click": ({"target"}, {"timeout_ms"}),
    "fill": ({"target", "value"}, {"timeout_ms"}),
    "type": ({"target", "value"}, {"timeout_ms", "delay_ms"}),
    "clear": ({"target"}, {"timeout_ms"}),
    "select": ({"target", "value"}, {"timeout_ms"}),
    "check": ({"target"}, {"timeout_ms"}), "uncheck": ({"target"}, {"timeout_ms"}),
    "exists": ({"target"}, {"timeout_ms"}), "wait": (set(), {"milliseconds", "target", "state", "timeout_ms"}),
    "extract_text": ({"target"}, {"timeout_ms"}),
    "get_attribute": ({"target", "attribute"}, {"timeout_ms"}),
    "find_elements": ({"target"}, {"limit", "timeout_ms"}),
    "count_elements": ({"target"}, {"timeout_ms"}),
    "is_visible": ({"target"}, {"timeout_ms"}), "is_enabled": ({"target"}, {"timeout_ms"}),
    "scroll_into_view": ({"target"}, {"timeout_ms"}),
    "mouse_move": (set(), {"target", "x", "y", "steps", "timeout_ms"}),
    "mouse_click": (set(), {"target", "x", "y", "button", "timeout_ms"}),
    "mouse_drag": (set(), {"target", "destination", "start_x", "start_y", "end_x", "end_y", "steps", "timeout_ms"}),
    "hover": ({"target"}, {"timeout_ms"}), "press": ({"key"}, {"target", "timeout_ms"}),
    "scroll": (set(), {"target", "pixels", "delta_x", "delta_y", "timeout_ms"}),
    "snapshot": (set(), {"max_elements", "max_text_chars"}),
    "screenshot": (set(), {"format", "quality", "full_page"}),
    "wait_for_navigation": (set(), {"timeout_ms", "url_contains"}),
    "wait_for_element": ({"target"}, {"timeout_ms", "state"}),
    "get_visible_text": (set(), {"max_chars"}),
    "download": ({"url"}, {"filename"}), "download_status": ({"download_id"}, set()),
    "cancel_download": ({"download_id"}, set()),
    "upload_media": ({"target"}, {"media_url", "filename"}),
    "select_file": ({"target"}, {"media_url", "filename"}),
    "remove_temporary_media": (set(), {"download_id"}),
    "discover_accounts": (set(), {"provider"}), "get_current_account": (set(), {"provider"}),
    "switch_account": ({"account_id"}, {"provider", "channel_id"}),
    "verify_account": (set(), {"provider", "account_id", "channel_id"}),
    "get_session_status": (set(), {"provider"}),
}


@dataclass
class BrowserCommand:
    payload: dict[str, Any]
    connection_id: str
    status: str = "queued"
    result: dict[str, Any] | None = None
    error: dict[str, Any] | None = None
    progress: list[dict[str, Any]] = field(default_factory=list)
    created_at: float = field(default_factory=time.monotonic)
    sent_at: float = 0.0
    completed: threading.Event = field(default_factory=threading.Event)


class PairingStore:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._items: dict[str, tuple[int, str, float]] = {}

    def issue(self, user_id: int, name: str) -> str:
        code = "-".join(
            (secrets.token_hex(2).upper(), secrets.token_hex(2).upper(), secrets.token_hex(2).upper())
        )
        with self._lock:
            self._items[code] = (user_id, name[:160], time.time() + 600)
        return code

    def consume(self, code: str) -> tuple[int, str]:
        normalized = code.strip().upper()
        with self._lock:
            item = self._items.pop(normalized, None)
        if not item or item[2] < time.time():
            raise HTTPException(422, "Pairing code is invalid or expired")
        return item[0], item[1]


pairings = PairingStore()


class AutoAuthorizationStore:
    """Short-lived, one-time handoff from an authenticated page to one extension."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._items: dict[str, tuple[int, str, str, str, float]] = {}

    def issue(self, user_id: int, installation_id: str, extension_id: str,
              page_origin: str, page_nonce: str) -> str:
        ticket = secrets.token_urlsafe(48)
        with self._lock:
            self._items[ticket] = (
                user_id, installation_id, extension_id, page_origin,
                time.time() + 60,
            )
            # Bind the browser-page nonce into the opaque lookup key without exposing it.
            self._items[f"nonce:{ticket}"] = (0, page_nonce, "", "", time.time() + 60)
        return ticket

    def consume(self, ticket: str, installation_id: str, extension_id: str,
                page_origin: str, page_nonce: str) -> int:
        with self._lock:
            item = self._items.pop(ticket, None)
            nonce_item = self._items.pop(f"nonce:{ticket}", None)
        if not item or not nonce_item or item[4] < time.time() or nonce_item[4] < time.time():
            raise HTTPException(422, "Automatic extension authorization expired; reload CLIPTORA")
        expected = (item[1], item[2], item[3], nonce_item[1])
        supplied = (installation_id, extension_id, page_origin, page_nonce)
        if any(not hmac.compare_digest(left, right) for left, right in zip(expected, supplied)):
            raise HTTPException(401, "Automatic extension authorization binding failed")
        return item[0]


auto_authorizations = AutoAuthorizationStore()
_nonces: dict[str, float] = {}
_nonce_lock = threading.RLock()
_rates: dict[str, deque[float]] = defaultdict(deque)


def _json(value: Any, maximum: int = 1_000_000) -> str:
    raw = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    if len(raw.encode("utf-8")) > maximum:
        raise ValueError("Browser Bridge payload is too large")
    return raw


def _object(raw: str | None, fallback: Any) -> Any:
    try:
        value = json.loads(raw or "")
        return value
    except (TypeError, ValueError):
        return fallback


def _audit(
    db: Session, user_id: int, event: str, *, connection_id: str | None = None,
    job_id: str | None = None, detail: dict[str, Any] | None = None,
) -> None:
    db.add(BrowserAuditLog(
        user_id=user_id, connection_id=connection_id, job_id=job_id,
        event=event[:80], detail_json=_json(detail or {}, 32_000),
    ))


def connection_view(row: BrowserConnection) -> dict[str, Any]:
    return {
        "id": row.id, "name": row.name, "status": row.status,
        "installation_id": row.installation_id,
        "extension_version": row.extension_version, "browser_name": row.browser_name,
        "last_heartbeat_at": row.last_heartbeat_at.isoformat() if row.last_heartbeat_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def account_view(row: BrowserAccount) -> dict[str, Any]:
    return {
        "id": row.id, "connection_id": row.connection_id,
        "credential_id": row.credential_id, "provider": row.provider,
        "account_id": row.external_account_id, "channel_id": row.channel_id or None,
        "account_name": row.account_name, "username": row.username,
        "avatar_url": row.avatar_url, "channel_name": row.channel_name,
        "connection_method": "browser_bridge", "connection_status": row.session_status,
        "session_status": row.session_status, "active": row.is_active,
        "last_verified_at": row.last_verified_at.isoformat() if row.last_verified_at else None,
    }


def job_view(row: BrowserJob, include_parameters: bool = False) -> dict[str, Any]:
    data = {
        "job_id": row.id, "workflow_run_id": row.workflow_run_id,
        "node_id": row.node_id, "credential_id": row.credential_id,
        "provider": row.provider, "account_id": row.account_id,
        "operation": row.operation, "state": row.state, "progress": row.progress,
        "logs": _object(row.logs_json, []), "result": _object(row.result_json, None),
        "error": row.error, "timeout_seconds": row.timeout_seconds,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }
    if include_parameters:
        data["parameters"] = _object(row.parameters_json, {})
    return data


class BrowserBridgeService:
    def __init__(self) -> None:
        self._command_lock = threading.RLock()
        self._commands: dict[str, BrowserCommand] = {}
        self._command_queues: dict[str, deque[str]] = defaultdict(deque)
        self._capabilities: dict[str, dict[str, Any]] = {}

    @staticmethod
    def validate_command(command: str, parameters: dict[str, Any]) -> dict[str, Any]:
        if command not in COMMANDS:
            raise ValueError(f"Unsupported browser command: {command}")
        if not isinstance(parameters, dict):
            raise ValueError("Browser command parameters must be an object")
        required, optional = _PARAMETERS[command]
        supplied = set(parameters)
        missing = required - supplied
        extra = supplied - required - optional
        if missing:
            raise ValueError(f"Missing browser command parameters: {', '.join(sorted(missing))}")
        if extra:
            raise ValueError(f"Unsupported browser command parameters: {', '.join(sorted(extra))}")
        raw = _json(parameters, 64_000)
        if len(raw) > 64_000:
            raise ValueError("Browser command parameters are too large")
        target = parameters.get("target")
        if target is not None and (
            not isinstance(target, (str, dict)) or len(_json(target, 4_000)) > 4_000
        ):
            raise ValueError("Invalid browser element target")
        for key in ("timeout_ms", "milliseconds"):
            value = parameters.get(key)
            if value is not None and (type(value) is not int or not 0 <= value <= 600_000):
                raise ValueError(f"{key} must be between 0 and 600000")
        for key in ("url", "media_url"):
            value = parameters.get(key)
            if value is not None and (not isinstance(value, str) or len(value) > 4096):
                raise ValueError(f"Invalid {key}")
        for key in ("value",):
            value = parameters.get(key)
            if value is not None and (not isinstance(value, (str, int, float, bool)) or len(str(value)) > 20_000):
                raise ValueError("Invalid browser command value")
        return json.loads(raw)

    def queue_command(
        self, *, connection_id: str, session_id: str, command: str,
        parameters: dict[str, Any], allowed_hosts: list[str], tab_id: int | None = None,
        job_id: str | None = None, workflow_run_id: int | None = None,
        node_id: str = "browser.extension", timeout_ms: int = 15_000,
        command_id: str | None = None,
    ) -> BrowserCommand:
        clean = self.validate_command(command, parameters)
        if not isinstance(session_id, str) or not session_id or len(session_id) > 96:
            raise ValueError("Invalid browser session_id")
        hosts = []
        for host in allowed_hosts:
            value = str(host).strip().casefold().rstrip(".")
            if not value or len(value) > 253 or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789-." for c in value):
                raise ValueError("Invalid allowed browser host")
            hosts.append(value)
        if not hosts:
            raise ValueError("At least one allowed browser host is required")
        ident = command_id or f"cmd_{uuid.uuid4().hex}"
        if len(ident) > 96:
            raise ValueError("Invalid browser command_id")
        with self._command_lock:
            existing = self._commands.get(ident)
            if existing:
                if existing.connection_id != connection_id or existing.payload.get("command") != command:
                    raise ValueError("Duplicate browser command_id has a different payload")
                return existing
            payload = {
                "type": "browser_command", "protocol_version": PROTOCOL_VERSION,
                "command_id": ident, "job_id": job_id or ident,
                "session_id": session_id, "workflow_run_id": workflow_run_id,
                "node_id": str(node_id)[:96], "command": command,
                "tab_id": tab_id, "parameters": clean,
                "allowed_hosts": hosts,
                "timeout_ms": max(100, min(int(timeout_ms), 600_000)),
            }
            item = BrowserCommand(payload=payload, connection_id=connection_id)
            self._commands[ident] = item
            self._command_queues[connection_id].append(ident)
            return item

    def queue_sequence(
        self, *, connection_id: str, session_id: str,
        commands: list[dict[str, Any]], allowed_hosts: list[str],
        workflow_run_id: int | None = None, node_id: str = "browser.extension",
        timeout_ms: int = 60_000, sequence_id: str | None = None,
    ) -> BrowserCommand:
        if not isinstance(commands, list) or not 1 <= len(commands) <= 100:
            raise ValueError("Browser command sequence requires 1 to 100 commands")
        sequence = []
        for index, row in enumerate(commands):
            if not isinstance(row, dict):
                raise ValueError("Browser command sequence entries must be objects")
            name = str(row.get("command") or "")
            sequence.append({
                "command_id": str(row.get("command_id") or f"step_{index + 1}"),
                "command": name,
                "parameters": self.validate_command(name, row.get("parameters") or {}),
                "tab_id": row.get("tab_id"),
                "timeout_ms": max(100, min(int(row.get("timeout_ms") or timeout_ms), 600_000)),
            })
        ident = sequence_id or f"seq_{uuid.uuid4().hex}"
        with self._command_lock:
            existing = self._commands.get(ident)
            if existing:
                return existing
            payload = {
                "type": "browser_command_sequence", "protocol_version": PROTOCOL_VERSION,
                "command_id": ident, "job_id": ident, "session_id": session_id,
                "workflow_run_id": workflow_run_id, "node_id": str(node_id)[:96],
                "commands": sequence, "allowed_hosts": list(allowed_hosts),
                "timeout_ms": max(100, min(int(timeout_ms), 600_000)),
            }
            item = BrowserCommand(payload=payload, connection_id=connection_id)
            self._commands[ident] = item
            self._command_queues[connection_id].append(ident)
            return item

    def pending_commands(self, connection_id: str) -> list[dict[str, Any]]:
        now_mono = time.monotonic()
        payloads: list[dict[str, Any]] = []
        with self._command_lock:
            queue = self._command_queues[connection_id]
            for ident in list(queue):
                item = self._commands.get(ident)
                if item is None or item.status in {"completed", "failed", "cancelled", "unsupported_operation", "awaiting_user_action"}:
                    try:
                        queue.remove(ident)
                    except ValueError:
                        pass
                    continue
                if item.status == "queued":
                    item.status = "sent"
                    item.sent_at = now_mono
                    payloads.append(dict(item.payload))
        return payloads[:25]

    def connection_lost(self, connection_id: str) -> None:
        """Retry only read-only commands; ambiguous mutations require reconciliation."""
        with self._command_lock:
            for ident in list(self._command_queues[connection_id]):
                item = self._commands.get(ident)
                if item is None or item.completed.is_set() or item.status == "queued":
                    continue
                command = item.payload.get("command")
                if item.payload.get("type") == "browser_command" and command in REPLAY_SAFE_COMMANDS:
                    item.status = "queued"
                    continue
                item.status = "awaiting_user_action"
                item.error = {
                    "code": "reconciliation_required",
                    "message": "Connection was lost after dispatch; reconcile browser state before retrying this command",
                }
                item.completed.set()

    def cancel_command(self, command_id: str) -> bool:
        with self._command_lock:
            item = self._commands.get(command_id)
            if item is None or item.completed.is_set():
                return False
            item.status = "cancelling"
            return True

    def cancellation_messages(self, connection_id: str) -> list[dict[str, Any]]:
        values: list[dict[str, Any]] = []
        with self._command_lock:
            for ident in self._command_queues[connection_id]:
                item = self._commands.get(ident)
                if item and item.status == "cancelling":
                    item.status = "cancel_sent"
                    values.append({"type": "cancel_browser_command", "command_id": ident,
                                   "session_id": item.payload["session_id"]})
        return values

    def apply_command_event(self, connection_id: str, payload: dict[str, Any]) -> None:
        event = str(payload.get("type") or "")
        if event == "browser_capabilities":
            version = str(payload.get("protocol_version") or "")
            commands = payload.get("commands")
            if version != PROTOCOL_VERSION or not isinstance(commands, list):
                raise ValueError("Unsupported Browser Agent protocol")
            self._capabilities[connection_id] = {
                "protocol_version": version,
                "commands": [name for name in commands if name in COMMANDS],
                "browser": str(payload.get("browser") or "")[:80],
                "limitations": payload.get("limitations") if isinstance(payload.get("limitations"), dict) else {},
            }
            return
        ident = str(payload.get("command_id") or "")
        with self._command_lock:
            item = self._commands.get(ident)
            if item is None or item.connection_id != connection_id:
                raise ValueError("Unknown browser command")
            if event in {"browser_command_ack", "browser_command_sequence_ack"}:
                if item.status not in {"completed", "failed", "cancelled"}:
                    item.status = "acknowledged"
                return
            if event in {"browser_command_progress", "browser_command_sequence_progress"}:
                item.progress.append({
                    "progress": max(0, min(int(payload.get("progress") or 0), 99)),
                    "message": str(payload.get("message") or "")[:500],
                })
                item.progress[:] = item.progress[-100:]
                return
            if event not in {"browser_command_result", "browser_command_error", "browser_command_sequence_result"}:
                raise ValueError("Unsupported browser command event")
            status = str(payload.get("status") or ("failed" if event.endswith("error") else "completed"))
            allowed = {"completed", "failed", "cancelled", "unsupported_operation", "awaiting_user_action"}
            if status not in allowed:
                raise ValueError("Invalid browser command result status")
            item.status = status
            item.result = payload.get("result") if isinstance(payload.get("result"), dict) else {}
            error = payload.get("error")
            item.error = error if isinstance(error, dict) else ({"code": status, "message": str(error)[:2000]} if error else None)
            item.completed.set()

    def wait_for_command(self, item: BrowserCommand, timeout_ms: int,
                         cancelled=None, progress=None) -> dict[str, Any]:
        deadline = time.monotonic() + max(0.1, timeout_ms / 1000)
        seen = 0
        while time.monotonic() < deadline:
            if callable(cancelled) and cancelled():
                self.cancel_command(item.payload["command_id"])
            if callable(progress) and len(item.progress) > seen:
                for update in item.progress[seen:]:
                    progress({"stage": "browser_extension", **update})
                seen = len(item.progress)
            if item.completed.wait(timeout=min(0.1, max(0.0, deadline - time.monotonic()))):
                if item.status == "completed":
                    return item.result or {}
                message = (item.error or {}).get("message") or item.status.replace("_", " ")
                error = RuntimeError(f"Browser Agent {item.status}: {message}")
                setattr(error, "code", item.status)
                raise error
        self.cancel_command(item.payload["command_id"])
        raise TimeoutError(f"Browser command {item.payload['command']} timed out")

    def capabilities(self, connection_id: str) -> dict[str, Any]:
        return dict(self._capabilities.get(connection_id) or {
            "protocol_version": PROTOCOL_VERSION, "commands": [], "browser": "",
        })

    def start_auto_authorization(self, user_id: int, installation_id: str,
                                 extension_id: str, page_origin: str,
                                 page_nonce: str) -> dict[str, Any]:
        if not hmac.compare_digest(extension_id, EXPECTED_EXTENSION_ID):
            raise HTTPException(403, "Unexpected CLIPTORA Browser Agent extension ID")
        self.rate_check(f"authorize:{user_id}:{installation_id}", limit=20)
        ticket = auto_authorizations.issue(
            user_id, installation_id, extension_id, page_origin, page_nonce
        )
        return {
            "authorization_ticket": ticket,
            "expires_in": 60,
            "page_origin": page_origin,
        }

    def start_pairing(self, user_id: int, name: str) -> dict[str, Any]:
        code = pairings.issue(user_id, name)
        return {
            "pairing_code": code, "expires_in": 600,
            "websocket_path": "/api/v1/browser-bridge/ws",
        }

    def pair(
        self, db: Session, code: str, installation_id: str, name: str,
        extension_version: str, browser_name: str,
    ) -> dict[str, Any]:
        user_id, issued_name = pairings.consume(code)
        return self._persist_connection(
            db, user_id=user_id, installation_id=installation_id,
            name=(name.strip() or issued_name), extension_version=extension_version,
            browser_name=browser_name, rotate_secret=True, event="extension.paired",
        )

    def auto_pair(
        self, db: Session, *, ticket: str, installation_id: str,
        extension_id: str, page_origin: str, page_nonce: str, name: str,
        extension_version: str, browser_name: str,
    ) -> dict[str, Any]:
        if not hmac.compare_digest(extension_id, EXPECTED_EXTENSION_ID):
            raise HTTPException(403, "Unexpected CLIPTORA Browser Agent extension ID")
        user_id = auto_authorizations.consume(
            ticket, installation_id, extension_id, page_origin, page_nonce
        )
        return self._persist_connection(
            db, user_id=user_id, installation_id=installation_id, name=name,
            extension_version=extension_version, browser_name=browser_name,
            rotate_secret=False, event="extension.auto_authorized",
        )

    def _persist_connection(
        self, db: Session, *, user_id: int, installation_id: str, name: str,
        extension_version: str, browser_name: str, rotate_secret: bool,
        event: str,
    ) -> dict[str, Any]:
        existing = db.scalar(select(BrowserConnection).where(
            BrowserConnection.installation_id == installation_id
        ))
        if existing and existing.user_id != user_id:
            raise HTTPException(409, "This extension is paired to another CLIPTORA user")
        secret = ""
        if existing and not rotate_secret:
            try:
                secret = str(decrypt(existing.encrypted_secret).get("pairing_secret") or "")
            except (TypeError, ValueError):
                secret = ""
        if len(secret) < 32:
            secret = secrets.token_urlsafe(48)
        row = existing or BrowserConnection(id=str(uuid.uuid4()), user_id=user_id,
                                             installation_id=installation_id)
        row.name = (name.strip() or "CLIPTORA Browser Bridge")[:160]
        row.encrypted_secret = encrypt({"pairing_secret": secret})
        row.extension_version = extension_version[:32]
        row.browser_name = browser_name[:32]
        row.status = "offline"
        db.add(row)
        _audit(db, user_id, event, connection_id=row.id,
               detail={"browser": row.browser_name, "version": row.extension_version})
        db.commit()
        return {"connection_id": row.id, "pairing_secret": secret,
                "websocket_path": "/api/v1/browser-bridge/ws"}

    def owned_connection(self, db: Session, user_id: int, connection_id: str) -> BrowserConnection:
        row = db.scalar(select(BrowserConnection).where(
            BrowserConnection.id == connection_id, BrowserConnection.user_id == user_id
        ))
        if row is None:
            raise HTTPException(404, "Browser Bridge connection not found")
        return row

    def authenticate(self, db: Session, connection_id: str, timestamp: int,
                     nonce: str, signature: str) -> BrowserConnection:
        if abs(int(time.time()) - timestamp) > 90:
            raise HTTPException(401, "Browser Bridge signature expired")
        if not 12 <= len(nonce) <= 120:
            raise HTTPException(401, "Invalid Browser Bridge nonce")
        row = db.get(BrowserConnection, connection_id)
        if row is None:
            raise HTTPException(401, "Unknown Browser Bridge connection")
        secret = decrypt(row.encrypted_secret).get("pairing_secret")
        if not isinstance(secret, str) or len(secret) < 32:
            raise HTTPException(401, "Invalid Browser Bridge credential")
        message = f"{connection_id}:{timestamp}:{nonce}".encode()
        expected = hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature):
            raise HTTPException(401, "Invalid Browser Bridge signature")
        replay_key = f"{connection_id}:{nonce}"
        with _nonce_lock:
            cutoff = time.time() - 180
            for key, seen_at in list(_nonces.items()):
                if seen_at < cutoff:
                    _nonces.pop(key, None)
            if replay_key in _nonces:
                raise HTTPException(409, "Browser Bridge replay rejected")
            _nonces[replay_key] = time.time()
        return row

    def rate_check(self, connection_id: str, limit: int = 240) -> None:
        values = _rates[connection_id]
        cutoff = time.time() - 60
        while values and values[0] < cutoff:
            values.popleft()
        if len(values) >= limit:
            raise ValueError("Browser Bridge rate limit exceeded")
        values.append(time.time())

    def register_accounts(self, db: Session, connection: BrowserConnection,
                          provider: str, accounts: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if provider not in PROVIDERS or provider == "google":
            raise ValueError("Unsupported account provider")
        db.execute(update(BrowserAccount).where(
            BrowserAccount.connection_id == connection.id,
            BrowserAccount.provider == provider,
        ).values(is_active=False))
        saved: list[BrowserAccount] = []
        for item in accounts[:100]:
            external_id = str(item.get("account_id") or "").strip()[:190]
            name = str(item.get("account_name") or "").strip()[:190]
            channel_id = str(item.get("channel_id") or "").strip()[:190]
            if not external_id or not name:
                continue
            row = db.scalar(select(BrowserAccount).where(
                BrowserAccount.connection_id == connection.id,
                BrowserAccount.provider == provider,
                BrowserAccount.external_account_id == external_id,
                BrowserAccount.channel_id == channel_id,
            ))
            if row is None:
                row = BrowserAccount(
                    user_id=connection.user_id, connection_id=connection.id,
                    provider=provider, external_account_id=external_id,
                    channel_id=channel_id, account_name=name,
                )
                db.add(row)
                db.flush()
            row.account_name = name
            row.username = str(item.get("username") or "")[:190] or None
            row.avatar_url = str(item.get("avatar_url") or "")[:1000] or None
            row.channel_name = str(item.get("channel_name") or "")[:190] or None
            row.session_status = str(item.get("session_status") or "available")[:32]
            row.is_active = item.get("active") is True
            row.last_verified_at = now() if item.get("verified") is True else row.last_verified_at
            row.metadata_json = _json(item.get("metadata") or {}, 32_000)
            if row.credential_id is None:
                credential = Credential(
                    user_id=connection.user_id,
                    name=(row.channel_name or row.account_name)[:160],
                    provider=provider, auth_type="browser_bridge", encrypted_data=encrypt({
                        "connection_id": connection.id, "browser_account_id": row.id,
                        "external_account_id": external_id, "channel_id": channel_id,
                    }),
                )
                db.add(credential)
                db.flush()
                row.credential_id = credential.id
            saved.append(row)
        _audit(db, connection.user_id, "accounts.registered", connection_id=connection.id,
               detail={"provider": provider, "count": len(saved)})
        db.commit()
        return [account_view(item) for item in saved]

    def create_job(
        self, db: Session, *, user_id: int, connection_id: str,
        provider: str, operation: str, parameters: dict[str, Any],
        idempotency_key: str, account_id: int | None = None,
        workflow_run_id: int | None = None, node_id: str = "browser_bridge",
        credential_id: int | None = None, timeout_seconds: int = 900,
    ) -> BrowserJob:
        if provider not in OPERATIONS or operation not in OPERATIONS[provider]:
            raise ValueError("Unsupported Browser Bridge operation")
        self.owned_connection(db, user_id, connection_id)
        existing = db.scalar(select(BrowserJob).where(
            BrowserJob.user_id == user_id, BrowserJob.idempotency_key == idempotency_key
        ))
        if existing is not None:
            return existing
        account = None
        if account_id is not None:
            account = db.scalar(select(BrowserAccount).where(
                BrowserAccount.id == account_id, BrowserAccount.user_id == user_id,
                BrowserAccount.connection_id == connection_id,
                BrowserAccount.provider == provider,
            ))
            if account is None:
                raise ValueError("Selected Browser Bridge account is unavailable")
        connection = self.owned_connection(db, user_id, connection_id)
        row = BrowserJob(
            id=str(uuid.uuid4()), user_id=user_id, connection_id=connection_id,
            account_id=account_id, workflow_run_id=workflow_run_id, node_id=node_id[:48],
            credential_id=credential_id, provider=provider, operation=operation,
            parameters_json=_json(parameters), idempotency_key=idempotency_key[:96],
            timeout_seconds=max(30, min(int(timeout_seconds), 7200)),
            state="queued" if connection.status == "online" else "waiting_for_browser",
        )
        db.add(row)
        _audit(db, user_id, "job.queued", connection_id=connection_id, job_id=row.id,
               detail={"provider": provider, "operation": operation, "account_id": account_id})
        db.commit()
        db.refresh(row)
        return row

    def next_jobs(self, db: Session, connection: BrowserConnection) -> list[BrowserJob]:
        busy = set(db.scalars(select(BrowserJob.provider).where(
            BrowserJob.connection_id == connection.id, BrowserJob.state.in_(ACTIVE_STATES)
        )).all())
        rows = db.scalars(select(BrowserJob).where(
            BrowserJob.connection_id == connection.id,
            BrowserJob.state.in_(("queued", "waiting_for_browser", "cancelling")),
        ).order_by(BrowserJob.created_at.asc()).limit(20)).all()
        selected: list[BrowserJob] = []
        for row in rows:
            if row.state == "cancelling":
                selected.append(row)
                continue
            if row.provider in busy or any(item.provider == row.provider for item in selected):
                continue
            row.state = "verifying_account" if row.account_id else "running"
            row.dispatched_at = now()
            selected.append(row)
        if selected:
            db.commit()
        return selected

    def apply_event(self, db: Session, connection: BrowserConnection,
                    payload: dict[str, Any]) -> BrowserJob | None:
        self.rate_check(connection.id)
        event = str(payload.get("type") or "")
        if event == "heartbeat":
            connection.status = "online"
            connection.last_heartbeat_at = now()
            db.commit()
            return None
        if event == "accounts":
            self.register_accounts(db, connection, str(payload.get("provider") or ""),
                                   payload.get("accounts") if isinstance(payload.get("accounts"), list) else [])
            return None
        job_id = str(payload.get("job_id") or "")
        row = db.scalar(select(BrowserJob).where(
            BrowserJob.id == job_id, BrowserJob.connection_id == connection.id,
            BrowserJob.user_id == connection.user_id,
        ))
        if row is None:
            raise ValueError("Unknown Browser Bridge job")
        if event == "job_log":
            logs = _object(row.logs_json, [])
            logs.append({"at": now().isoformat(), "level": str(payload.get("level") or "info")[:16],
                         "message": str(payload.get("message") or "")[:1000]})
            row.logs_json = _json(logs[-500:], 250_000)
        elif event == "job_progress":
            state = str(payload.get("state") or row.state)
            if state not in JOB_STATES or state in TERMINAL_STATES:
                raise ValueError("Invalid Browser Bridge job state")
            row.state = state
            row.progress = max(0, min(int(payload.get("progress") or 0), 99))
            if row.started_at is None:
                row.started_at = now()
        elif event == "job_result":
            status = str(payload.get("status") or "failed")
            if status not in TERMINAL_STATES:
                raise ValueError("Invalid Browser Bridge result status")
            row.state = status
            row.progress = 100 if status == "completed" else row.progress
            row.result_json = _json(payload.get("result") or {}, 1_000_000)
            row.error = str(payload.get("error") or "")[:4000] or None
            row.finished_at = now()
            _audit(db, row.user_id, f"job.{status}", connection_id=row.connection_id,
                   job_id=row.id, detail={"operation": row.operation})
        else:
            raise ValueError("Unsupported Browser Bridge event")
        db.commit()
        return row

    def media_token(self, job: BrowserJob, ttl: int = 900) -> str:
        expires = int(time.time()) + max(60, min(ttl, 3600))
        value = f"{job.id}:{job.user_id}:{expires}"
        sig = hmac.new(settings().secret_key.encode(), value.encode(), hashlib.sha256).hexdigest()
        return f"{expires}.{sig}"

    def validate_media_token(self, job: BrowserJob, token: str) -> None:
        try:
            expires_raw, supplied = token.split(".", 1)
            expires = int(expires_raw)
        except (ValueError, AttributeError) as exc:
            raise HTTPException(401, "Invalid media token") from exc
        if expires < int(time.time()) or expires > int(time.time()) + 3605:
            raise HTTPException(401, "Media token expired")
        value = f"{job.id}:{job.user_id}:{expires}"
        expected = hmac.new(settings().secret_key.encode(), value.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, supplied):
            raise HTTPException(401, "Invalid media token")


browser_bridge = BrowserBridgeService()


async def wait_for_job(job_id: str, timeout_seconds: int, cancelled, progress) -> dict[str, Any]:
    from app.core.Database import SessionLocal

    deadline = time.monotonic() + timeout_seconds
    last_progress = -1
    while time.monotonic() < deadline:
        with SessionLocal() as db:
            row = db.get(BrowserJob, job_id)
            if row is None:
                raise RuntimeError("Browser Bridge job disappeared")
            if callable(cancelled) and cancelled() and row.state not in TERMINAL_STATES:
                row.state = "cancelling"
                db.commit()
            if row.progress != last_progress and callable(progress):
                last_progress = row.progress
                progress({"state": "running", "stage": row.state, "progress": row.progress,
                          "message": f"Browser Bridge: {row.state.replace('_', ' ')}"})
            if row.state == "completed":
                return _object(row.result_json, {})
            if row.state in {"failed", "cancelled"}:
                raise RuntimeError(row.error or f"Browser Bridge job {row.state}")
        await asyncio.sleep(0.5)
    with SessionLocal() as db:
        row = db.get(BrowserJob, job_id)
        if row and row.state not in TERMINAL_STATES:
            row.state = "failed"
            row.error = "Browser Bridge job timed out"
            row.finished_at = now()
            db.commit()
    raise TimeoutError("Browser Bridge job timed out")
