from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import TelegramBotCommand, TelegramBotPermission, TelegramBotProfile


class CommandRouter:
    """Resolve a Telegram command through one owner-scoped registry and allowlist."""

    @staticmethod
    def resolve(db: Session, profile_ids: list[int], event: dict) -> dict | None:
        command = str(event.get("command") or "").removeprefix("/").lower()
        sender_id = event.get("sender_id")
        if not command or type(sender_id) is not int or not profile_ids:
            return None
        rows = db.scalars(select(TelegramBotCommand).join(
            TelegramBotProfile, TelegramBotProfile.id == TelegramBotCommand.bot_id,
        ).where(
            TelegramBotCommand.bot_id.in_(profile_ids),
            TelegramBotCommand.command == command,
            TelegramBotCommand.enabled.is_(True),
            TelegramBotProfile.enabled.is_(True),
        ).order_by(TelegramBotCommand.id)).all()
        matches = []
        for row in rows:
            permission = db.scalar(select(TelegramBotPermission).where(
                TelegramBotPermission.bot_id == row.bot_id,
                TelegramBotPermission.telegram_user_id == sender_id,
                TelegramBotPermission.enabled.is_(True),
            ))
            if permission is None:
                continue
            try:
                allowed = json.loads(row.allowed_user_ids_json or "[]")
                grants = json.loads(permission.permissions_json or "[]")
                defaults = json.loads(row.default_parameters_json or "{}")
                input_mapping = json.loads(row.input_mapping_json or "{}")
            except (TypeError, ValueError):
                continue
            if allowed and sender_id not in allowed:
                continue
            matches.append({
                "id": row.id, "bot_id": row.bot_id, "user_id": row.user_id,
                "command": row.command, "action_type": row.action_type,
                "target_workflow_id": row.target_workflow_id,
                "target_project_id": row.target_project_id,
                "target_template_id": row.target_template_id,
                "confirmation_required": row.confirmation_required,
                "success_response": row.success_response, "error_response": row.error_response,
                "default_parameters": defaults, "input_mapping": input_mapping,
                "role": permission.role, "permissions": grants,
            })
        if len(matches) != 1:
            return None
        return matches[0]

    @staticmethod
    def permits(resolved: dict, permission: str) -> bool:
        if resolved.get("role") == "admin":
            return True
        return permission in (resolved.get("permissions") or [])
