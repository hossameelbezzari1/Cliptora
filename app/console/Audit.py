"""Structured, secret-safe audit trail for Console, Workflow CLI, and MCP executions."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.services.storage.StorageManager import Storage


class ConsoleAuditLogger:
    """Appends JSON-Lines audit records to `storage/logs/console-audit.jsonl`."""

    def __init__(self, log_path: Path | None = None) -> None:
        self._explicit_path = log_path

    def path(self) -> Path:
        if self._explicit_path is not None:
            return self._explicit_path
        return Storage.disk("logs").path("console-audit.jsonl")

    def record(
        self,
        *,
        surface: str,
        command: str,
        side_effect: str,
        actor_id: int | None,
        actor_email: str | None,
        dry_run: bool,
        exit_code: int,
        error_type: str | None = None,
    ) -> None:
        entry: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "surface": surface,
            "command": command,
            "side_effect": side_effect,
            "actor_id": actor_id,
            "actor_email": actor_email,
            "dry_run": bool(dry_run),
            "exit_code": int(exit_code),
        }
        if error_type:
            entry["error_type"] = error_type
        try:
            target = self.path()
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            # Never fail a command solely because a read-only environment blocked audit file append
            pass


__all__ = ["ConsoleAuditLogger"]
