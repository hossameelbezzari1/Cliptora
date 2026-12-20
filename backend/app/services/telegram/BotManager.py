from __future__ import annotations

import json
import hashlib
import re
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import (
    Credential,
    Project,
    TelegramActivityLog,
    TelegramBotCommand,
    TelegramBotPermission,
    TelegramBotProfile,
    TelegramMessageTemplate,
    TelegramMenu,
    WorkflowDefinition,
)
from app.models.Timestamps import now
from app.services.CredentialService import CredentialService
from app.services.telegram.BotClient import BotClient, TelegramAPIError
from app.services.telegram.MessageParser import MessageParser
from app.services.telegram.KeyboardBuilder import KeyboardBuilder


DEFAULT_COMMANDS: tuple[tuple[str, str, str, bool], ...] = (
    ("start", "Start CLIPTORA and show available actions", "open_menu", True),
    ("help", "Show commands and capability information", "retrieve_information", True),
    ("menu", "Open the CLIPTORA main menu", "open_menu", True),
    ("recap", "Start a configured movie recap workflow", "run_workflow", False),
    ("projects", "List accessible projects", "retrieve_information", True),
    ("project", "Show the active or selected project", "retrieve_information", True),
    ("workflows", "List accessible workflows", "retrieve_information", True),
    ("workflow", "Show a workflow", "retrieve_information", True),
    ("run", "Run a configured workflow", "run_workflow", False),
    ("status", "Show an execution status", "retrieve_information", True),
    ("progress", "Show live execution progress", "retrieve_information", True),
    ("screenshot", "Capture the latest authorized workflow state", "internal_operation", True),
    ("preview", "Show an available project or publication preview", "internal_operation", False),
    ("metadata", "Show publication metadata", "retrieve_information", False),
    ("title", "Show or update the publication title", "internal_operation", False),
    ("description", "Show or update the publication description", "internal_operation", False),
    ("thumbnail", "Show or update the thumbnail", "internal_operation", False),
    ("narration", "Retrieve generated narration", "retrieve_information", False),
    ("files", "List project media files", "retrieve_information", True),
    ("download", "Download an authorized media file", "internal_operation", False),
    ("publish", "Review or publish approved content", "internal_operation", False),
    ("schedule", "Schedule an approved publication", "internal_operation", False),
    ("history", "Show recent workflow executions", "retrieve_information", True),
    ("accounts", "List configured publication accounts", "retrieve_information", False),
    ("logs", "Show execution logs", "retrieve_information", False),
    ("errors", "Show execution errors", "retrieve_information", True),
    ("diagnose", "Diagnose a real execution failure", "assistant_tool", False),
    ("pause", "Pause a supported execution", "internal_operation", False),
    ("resume", "Resume a completed, failed, or cancelled execution", "internal_operation", True),
    ("retry", "Retry a failed or cancelled execution", "internal_operation", True),
    ("cancel", "Cancel an active execution", "internal_operation", True),
    ("skip", "Skip the current Telegram input when supported", "internal_operation", True),
    ("approve", "Approve a pending publication", "internal_operation", False),
    ("reject", "Reject a pending publication", "internal_operation", False),
    ("ask", "Ask the authorized CLIPTORA assistant", "assistant_tool", False),
    ("memory", "Show or reset conversation context", "retrieve_information", True),
    ("templates", "Browse saved message templates", "retrieve_information", True),
    ("settings", "Show Telegram assistant settings", "retrieve_information", True),
    ("system", "Show worker and resource status", "retrieve_information", True),
)

SUPPORTED_ACTIONS = {
    "open_menu", "retrieve_information", "send_saved_message", "run_workflow", "internal_operation",
}


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _load(value: str, fallback: Any):
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return fallback


class BotManager:
    def owned_bot(self, db: Session, user_id: int, bot_id: int) -> TelegramBotProfile:
        row = db.scalar(select(TelegramBotProfile).where(
            TelegramBotProfile.id == bot_id, TelegramBotProfile.user_id == user_id,
        ))
        if row is None:
            raise HTTPException(404, "Telegram bot profile not found")
        return row

    def _client(self, db: Session, user_id: int, bot: TelegramBotProfile) -> BotClient:
        secret = CredentialService().resolve(db, user_id, bot.credential_id, "telegram")
        return BotClient(str(secret.get("bot_token") or ""))

    @staticmethod
    def _audit(db: Session, user_id: int, action: str, status: str, bot_id: int | None = None, details=None):
        db.add(TelegramActivityLog(
            user_id=user_id, bot_id=bot_id, action=action, status=status,
            details_json=_json(details or {}),
        ))

    @staticmethod
    def view_bot(row: TelegramBotProfile) -> dict:
        return {
            "id": row.id, "credential_id": row.credential_id, "name": row.name,
            "enabled": row.enabled, "delivery_mode": row.delivery_mode,
            "assistant_enabled": row.assistant_enabled,
            "memory_retention_days": row.memory_retention_days,
            "default_language": row.default_language,
            "notifications": _load(row.notifications_json, {}), "config": _load(row.config_json, {}),
            "connection_status": row.connection_status, "bot_username": row.bot_username,
            "telegram_bot_id": row.telegram_bot_id,
            "last_connected_at": row.last_connected_at.isoformat() if row.last_connected_at else None,
            "created_at": row.created_at.isoformat(), "updated_at": row.updated_at.isoformat(),
        }

    @staticmethod
    def view_command(row: TelegramBotCommand) -> dict:
        return {
            "id": row.id, "bot_id": row.bot_id, "command": row.command,
            "description": row.description, "enabled": row.enabled, "action_type": row.action_type,
            "target_workflow_id": row.target_workflow_id, "target_project_id": row.target_project_id,
            "target_template_id": row.target_template_id,
            "allowed_user_ids": _load(row.allowed_user_ids_json, []),
            "default_parameters": _load(row.default_parameters_json, {}),
            "input_mapping": _load(row.input_mapping_json, {}),
            "required_parameters": _load(row.required_parameters_json, []),
            "optional_parameters": _load(row.optional_parameters_json, []),
            "confirmation_required": row.confirmation_required,
            "success_response": row.success_response, "error_response": row.error_response,
            "scope_type": row.scope_type, "scope_chat_id": row.scope_chat_id,
            "language_code": row.language_code, "is_default": row.is_default,
            "created_at": row.created_at.isoformat(), "updated_at": row.updated_at.isoformat(),
        }

    @staticmethod
    def view_template(row: TelegramMessageTemplate) -> dict:
        return {
            "id": row.id, "bot_id": row.bot_id, "name": row.name, "category": row.category,
            "body": row.body, "favorite": row.favorite, "enabled": row.enabled,
            "variables": _load(row.variables_json, []), "defaults": _load(row.defaults_json, {}),
            "workflow_id": row.workflow_id, "created_at": row.created_at.isoformat(),
            "updated_at": row.updated_at.isoformat(),
        }

    @staticmethod
    def view_menu(row: TelegramMenu) -> dict:
        return {
            "id": row.id, "bot_id": row.bot_id, "parent_id": row.parent_id,
            "name": row.name, "message": row.message, "keyboard_type": row.keyboard_type,
            "enabled": row.enabled, "favorite": row.favorite, "page_size": row.page_size,
            "items": _load(row.items_json, []), "advanced": _load(row.advanced_json, {}),
            "created_at": row.created_at.isoformat(), "updated_at": row.updated_at.isoformat(),
        }

    def list_bots(self, db: Session, user_id: int) -> list[dict]:
        rows = db.scalars(select(TelegramBotProfile).where(
            TelegramBotProfile.user_id == user_id,
        ).order_by(TelegramBotProfile.id)).all()
        return [self.view_bot(row) for row in rows]

    def create_bot(self, db: Session, user_id: int, body) -> dict:
        credential = CredentialService().get_owned(db, user_id, body.credential_id)
        if credential.provider != "telegram":
            raise HTTPException(422, "Selected credential is not a Telegram bot credential")
        if db.scalar(select(TelegramBotProfile.id).where(
            TelegramBotProfile.user_id == user_id,
            TelegramBotProfile.credential_id == body.credential_id,
        )):
            raise HTTPException(409, "This Telegram credential already has a bot profile")
        row = TelegramBotProfile(
            user_id=user_id, credential_id=body.credential_id, name=body.name.strip(),
            enabled=body.enabled, delivery_mode=body.delivery_mode,
            assistant_enabled=body.assistant_enabled, memory_retention_days=body.memory_retention_days,
            default_language=body.default_language.lower(), notifications_json=_json(body.notifications),
            config_json=_json(body.config),
        )
        db.add(row); db.flush()
        self._audit(db, user_id, "bot.create", "completed", row.id)
        db.commit(); db.refresh(row)
        return self.view_bot(row)

    def update_bot(self, db: Session, user_id: int, bot_id: int, body) -> dict:
        row = self.owned_bot(db, user_id, bot_id)
        changes = body.model_dump(exclude_unset=True)
        for key in ("name", "enabled", "delivery_mode", "assistant_enabled", "memory_retention_days", "default_language"):
            if key in changes:
                setattr(row, key, changes[key].strip() if key == "name" else changes[key])
        if "notifications" in changes:
            row.notifications_json = _json(changes["notifications"])
        if "config" in changes:
            row.config_json = _json(changes["config"])
        self._audit(db, user_id, "bot.update", "completed", row.id, {"fields": sorted(changes)})
        db.commit(); db.refresh(row)
        return self.view_bot(row)

    def test_bot(self, db: Session, user_id: int, bot_id: int) -> dict:
        row = self.owned_bot(db, user_id, bot_id)
        try:
            identity = self._client(db, user_id, row).call("getMe")
        except (TelegramAPIError, ValueError):
            row.connection_status = "error"
            self._audit(db, user_id, "bot.test", "failed", row.id)
            db.commit()
            raise HTTPException(502, "Telegram rejected the credential or could not be reached") from None
        if not isinstance(identity, dict) or identity.get("is_bot") is not True:
            raise HTTPException(502, "Telegram returned an invalid bot identity")
        row.connection_status = "connected"
        row.bot_username = str(identity.get("username") or "")[:64] or None
        row.telegram_bot_id = identity.get("id") if type(identity.get("id")) is int else None
        row.last_connected_at = now()
        self._audit(db, user_id, "bot.test", "completed", row.id)
        db.commit(); db.refresh(row)
        return {"connected": True, "bot": self.view_bot(row)}

    def update_identity(self, db: Session, user_id: int, bot_id: int, body) -> dict:
        row = self.owned_bot(db, user_id, bot_id)
        client = self._client(db, user_id, row)
        language = body.language_code or None
        calls = (("setMyName", "name"), ("setMyDescription", "description"),
                 ("setMyShortDescription", "short_description"))
        changed = []
        for method, field in calls:
            value = getattr(body, field)
            if value is not None:
                client.call(method, {field: value, "language_code": language})
                changed.append(field)
        self._audit(db, user_id, "bot.identity.update", "completed", row.id, {"fields": changed})
        db.commit()
        return {"updated": changed}

    @staticmethod
    def command_scope(row: TelegramBotCommand) -> dict:
        scope: dict[str, Any] = {"type": row.scope_type}
        if row.scope_type in {"chat", "chat_administrators", "chat_member"}:
            try:
                scope["chat_id"] = int(row.scope_chat_id)
            except ValueError:
                scope["chat_id"] = row.scope_chat_id
        if row.scope_type == "chat_member":
            allowed = _load(row.allowed_user_ids_json, [])
            if not allowed:
                raise HTTPException(422, "chat_member scope requires an allowed Telegram user")
            scope["user_id"] = allowed[0]
        return scope

    def sync_scope(self, db: Session, user_id: int, bot: TelegramBotProfile, scope_type: str, scope_chat_id: str, language_code: str):
        rows = db.scalars(select(TelegramBotCommand).where(
            TelegramBotCommand.user_id == user_id, TelegramBotCommand.bot_id == bot.id,
            TelegramBotCommand.scope_type == scope_type,
            TelegramBotCommand.scope_chat_id == scope_chat_id,
            TelegramBotCommand.language_code == language_code,
            TelegramBotCommand.enabled.is_(True),
        ).order_by(TelegramBotCommand.command)).all()
        client = self._client(db, user_id, bot)
        sample = rows[0] if rows else TelegramBotCommand(
            scope_type=scope_type, scope_chat_id=scope_chat_id,
            allowed_user_ids_json="[]", language_code=language_code,
        )
        params = {"scope": self.command_scope(sample), "language_code": language_code or None}
        if rows:
            params["commands"] = [{"command": row.command, "description": row.description} for row in rows]
            client.call("setMyCommands", params)
        else:
            client.call("deleteMyCommands", params)

    def sync_commands(self, db: Session, user_id: int, bot_id: int) -> dict:
        bot = self.owned_bot(db, user_id, bot_id)
        rows = db.scalars(select(TelegramBotCommand).where(
            TelegramBotCommand.user_id == user_id, TelegramBotCommand.bot_id == bot.id,
        )).all()
        scopes = sorted({(r.scope_type, r.scope_chat_id, r.language_code) for r in rows})
        for scope in scopes:
            self.sync_scope(db, user_id, bot, *scope)
        self._audit(db, user_id, "commands.sync", "completed", bot.id, {"scopes": len(scopes)})
        db.commit()
        return {"synchronized": True, "commands": sum(row.enabled for row in rows), "scopes": len(scopes)}

    def list_commands(self, db: Session, user_id: int, bot_id: int) -> list[dict]:
        self.owned_bot(db, user_id, bot_id)
        rows = db.scalars(select(TelegramBotCommand).where(
            TelegramBotCommand.user_id == user_id, TelegramBotCommand.bot_id == bot_id,
        ).order_by(TelegramBotCommand.command)).all()
        return [self.view_command(row) for row in rows]

    def _validate_targets(self, db: Session, user_id: int, body):
        if body.target_project_id and db.scalar(select(Project.id).where(
            Project.id == body.target_project_id, Project.owner_id == user_id,
        )) is None:
            raise HTTPException(404, "Target project not found")
        if body.target_workflow_id and db.scalar(select(WorkflowDefinition.id).where(
            WorkflowDefinition.id == body.target_workflow_id, WorkflowDefinition.user_id == user_id,
        )) is None:
            raise HTTPException(404, "Target workflow not found")
        if body.target_template_id and db.scalar(select(TelegramMessageTemplate.id).where(
            TelegramMessageTemplate.id == body.target_template_id,
            TelegramMessageTemplate.user_id == user_id,
        )) is None:
            raise HTTPException(404, "Target template not found")

    def save_command(self, db: Session, user_id: int, bot_id: int, body, command_id: int | None = None):
        bot = self.owned_bot(db, user_id, bot_id)
        self._validate_targets(db, user_id, body)
        row = None if command_id is None else db.scalar(select(TelegramBotCommand).where(
            TelegramBotCommand.id == command_id, TelegramBotCommand.bot_id == bot_id,
            TelegramBotCommand.user_id == user_id,
        ))
        if command_id is not None and row is None:
            raise HTTPException(404, "Telegram command not found")
        old_scope = (row.scope_type, row.scope_chat_id, row.language_code) if row else None
        if row is None:
            row = TelegramBotCommand(user_id=user_id, bot_id=bot_id, is_default=False)
            db.add(row)
        for key in ("command", "description", "enabled", "action_type", "target_workflow_id",
                    "target_project_id", "target_template_id", "confirmation_required", "success_response",
                    "error_response", "scope_type", "scope_chat_id", "language_code"):
            setattr(row, key, getattr(body, key))
        row.allowed_user_ids_json = _json(body.allowed_user_ids)
        row.default_parameters_json = _json(body.default_parameters)
        row.input_mapping_json = _json(body.input_mapping)
        row.required_parameters_json = _json(body.required_parameters)
        row.optional_parameters_json = _json(body.optional_parameters)
        try:
            db.flush()
        except Exception:
            db.rollback()
            raise HTTPException(409, "A command with this name and scope already exists") from None
        scopes = {(row.scope_type, row.scope_chat_id, row.language_code)}
        if old_scope:
            scopes.add(old_scope)
        for scope in scopes:
            self.sync_scope(db, user_id, bot, *scope)
        self._audit(db, user_id, "command.save", "completed", bot.id, {"command": row.command})
        db.commit(); db.refresh(row)
        return self.view_command(row)

    def preview_command(self, db: Session, user_id: int, bot_id: int, command_id: int, message: str) -> dict:
        self.owned_bot(db, user_id, bot_id)
        row = db.scalar(select(TelegramBotCommand).where(
            TelegramBotCommand.id == command_id,
            TelegramBotCommand.bot_id == bot_id,
            TelegramBotCommand.user_id == user_id,
        ))
        if row is None:
            raise HTTPException(404, "Telegram command not found")
        parsed = MessageParser.parse(message, {"input_format": "text"})
        supplied = parsed.get("values") if isinstance(parsed.get("values"), dict) else {}
        mapping = _load(row.input_mapping_json, {})
        mapped = {
            mapping.get(source, source): value
            for source, value in supplied.items()
        }
        parameters = {**_load(row.default_parameters_json, {}), **mapped}
        required = _load(row.required_parameters_json, [])
        missing = [name for name in required if parameters.get(name) in (None, "")]
        return {
            "command": row.command,
            "parsed": parsed,
            "input_mapping": mapping,
            "parameters": parameters,
            "missing_required": missing,
            "complete": not missing,
            "target": {
                "workflow_id": row.target_workflow_id,
                "project_id": row.target_project_id,
            },
        }

    def delete_command(self, db: Session, user_id: int, bot_id: int, command_id: int):
        bot = self.owned_bot(db, user_id, bot_id)
        row = db.scalar(select(TelegramBotCommand).where(
            TelegramBotCommand.id == command_id, TelegramBotCommand.bot_id == bot_id,
            TelegramBotCommand.user_id == user_id,
        ))
        if row is None:
            raise HTTPException(404, "Telegram command not found")
        scope = (row.scope_type, row.scope_chat_id, row.language_code)
        command = row.command
        db.delete(row); db.flush()
        self.sync_scope(db, user_id, bot, *scope)
        self._audit(db, user_id, "command.delete", "completed", bot.id, {"command": command})
        db.commit()

    def import_defaults(self, db: Session, user_id: int, bot_id: int) -> dict:
        bot = self.owned_bot(db, user_id, bot_id)
        existing = set(db.scalars(select(TelegramBotCommand.command).where(
            TelegramBotCommand.bot_id == bot_id,
            TelegramBotCommand.scope_type == "default", TelegramBotCommand.language_code == "",
        )).all())
        created = 0
        for command, description, action, available in DEFAULT_COMMANDS:
            if command in existing:
                continue
            db.add(TelegramBotCommand(
                user_id=user_id, bot_id=bot_id, command=command, description=description,
                enabled=available, action_type=action, is_default=True,
            ))
            created += 1
        db.flush()
        self.sync_scope(db, user_id, bot, "default", "", "")
        self._audit(db, user_id, "commands.import_defaults", "completed", bot.id, {"created": created})
        db.commit()
        return {"created": created, "total": len(DEFAULT_COMMANDS)}

    @staticmethod
    def capability_catalog() -> list[dict]:
        return [{"command": name, "description": description, "action_type": action,
                 "available": available} for name, description, action, available in DEFAULT_COMMANDS]

    def list_templates(self, db: Session, user_id: int, query: str = "") -> list[dict]:
        statement = select(TelegramMessageTemplate).where(TelegramMessageTemplate.user_id == user_id)
        if query.strip():
            pattern = f"%{query.strip()[:100]}%"
            statement = statement.where(or_(TelegramMessageTemplate.name.like(pattern),
                                             TelegramMessageTemplate.category.like(pattern)))
        rows = db.scalars(statement.order_by(TelegramMessageTemplate.favorite.desc(),
                                              TelegramMessageTemplate.name)).all()
        return [self.view_template(row) for row in rows]

    @staticmethod
    def template_variables(body: str) -> list[str]:
        return list(dict.fromkeys(re.findall(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]{0,79})\s*\}\}", body)))

    def save_template(self, db: Session, user_id: int, body, template_id: int | None = None) -> dict:
        row = None if template_id is None else db.scalar(select(TelegramMessageTemplate).where(
            TelegramMessageTemplate.id == template_id, TelegramMessageTemplate.user_id == user_id,
        ))
        if template_id is not None and row is None:
            raise HTTPException(404, "Message template not found")
        if body.bot_id is not None:
            self.owned_bot(db, user_id, body.bot_id)
        variables = list(dict.fromkeys([*body.variables, *self.template_variables(body.body)]))
        if set(body.defaults) - set(variables):
            raise HTTPException(422, "Template defaults must refer to declared variables")
        if row is None:
            row = TelegramMessageTemplate(user_id=user_id)
            db.add(row)
        for key in ("bot_id", "name", "category", "body", "favorite", "enabled", "workflow_id"):
            setattr(row, key, getattr(body, key))
        row.variables_json = _json(variables); row.defaults_json = _json(body.defaults)
        try:
            db.commit(); db.refresh(row)
        except Exception:
            db.rollback()
            raise HTTPException(409, "A template with this name already exists") from None
        return self.view_template(row)

    def duplicate_template(self, db: Session, user_id: int, template_id: int) -> dict:
        source = db.scalar(select(TelegramMessageTemplate).where(
            TelegramMessageTemplate.id == template_id, TelegramMessageTemplate.user_id == user_id,
        ))
        if source is None:
            raise HTTPException(404, "Message template not found")
        base = f"{source.name} copy"[:150]
        name = base
        suffix = 2
        while db.scalar(select(TelegramMessageTemplate.id).where(
            TelegramMessageTemplate.user_id == user_id, TelegramMessageTemplate.name == name,
        )):
            name = f"{base[:145]} {suffix}"; suffix += 1
        row = TelegramMessageTemplate(
            user_id=user_id, bot_id=source.bot_id, name=name, category=source.category,
            body=source.body, favorite=False, enabled=source.enabled,
            variables_json=source.variables_json, defaults_json=source.defaults_json,
            workflow_id=source.workflow_id,
        )
        db.add(row); db.commit(); db.refresh(row)
        return self.view_template(row)

    def delete_template(self, db: Session, user_id: int, template_id: int):
        row = db.scalar(select(TelegramMessageTemplate).where(
            TelegramMessageTemplate.id == template_id, TelegramMessageTemplate.user_id == user_id,
        ))
        if row is None:
            raise HTTPException(404, "Message template not found")
        if db.scalar(select(TelegramBotCommand.id).where(
            TelegramBotCommand.user_id == user_id, TelegramBotCommand.target_template_id == row.id,
        )):
            raise HTTPException(409, "Detach this template from Telegram commands before deleting it")
        db.delete(row); db.commit()

    def list_menus(self, db: Session, user_id: int, bot_id: int | None = None) -> list[dict]:
        statement = select(TelegramMenu).where(TelegramMenu.user_id == user_id)
        if bot_id is not None:
            self.owned_bot(db, user_id, bot_id)
            statement = statement.where(TelegramMenu.bot_id == bot_id)
        rows = db.scalars(statement.order_by(TelegramMenu.favorite.desc(), TelegramMenu.name)).all()
        return [self.view_menu(row) for row in rows]

    def save_menu(self, db: Session, user_id: int, body, menu_id: int | None = None) -> dict:
        self.owned_bot(db, user_id, body.bot_id)
        row = None if menu_id is None else db.scalar(select(TelegramMenu).where(
            TelegramMenu.id == menu_id, TelegramMenu.user_id == user_id,
        ))
        if menu_id is not None and row is None:
            raise HTTPException(404, "Telegram menu not found")
        if body.parent_id is not None:
            parent = db.scalar(select(TelegramMenu).where(
                TelegramMenu.id == body.parent_id, TelegramMenu.user_id == user_id,
                TelegramMenu.bot_id == body.bot_id,
            ))
            if parent is None or parent.id == menu_id:
                raise HTTPException(422, "Parent menu is invalid")
        target_ids = {
            int(item["target_menu_id"])
            for item in body.items
            if item.get("action") == "menu" and str(item.get("target_menu_id") or "").isdigit()
        }
        if target_ids:
            found = set(db.scalars(select(TelegramMenu.id).where(
                TelegramMenu.id.in_(target_ids), TelegramMenu.user_id == user_id,
                TelegramMenu.bot_id == body.bot_id,
            )).all())
            if found != target_ids:
                raise HTTPException(422, "A nested target menu is unavailable")
        if row is None:
            row = TelegramMenu(user_id=user_id)
            db.add(row)
        for field in ("bot_id", "parent_id", "name", "message", "keyboard_type", "enabled", "favorite", "page_size"):
            setattr(row, field, getattr(body, field))
        row.items_json = _json(body.items)
        row.advanced_json = _json(body.advanced)
        try:
            db.commit(); db.refresh(row)
        except Exception:
            db.rollback()
            raise HTTPException(409, "A menu with this name already exists") from None
        return self.view_menu(row)

    def duplicate_menu(self, db: Session, user_id: int, menu_id: int) -> dict:
        source = db.scalar(select(TelegramMenu).where(
            TelegramMenu.id == menu_id, TelegramMenu.user_id == user_id,
        ))
        if source is None:
            raise HTTPException(404, "Telegram menu not found")
        base = f"{source.name} copy"[:150]
        name, suffix = base, 2
        while db.scalar(select(TelegramMenu.id).where(TelegramMenu.user_id == user_id, TelegramMenu.name == name)):
            name = f"{base[:145]} {suffix}"; suffix += 1
        row = TelegramMenu(
            user_id=user_id, bot_id=source.bot_id, parent_id=source.parent_id, name=name,
            message=source.message, keyboard_type=source.keyboard_type, enabled=False,
            favorite=False, page_size=source.page_size, items_json=source.items_json,
            advanced_json=source.advanced_json,
        )
        db.add(row); db.commit(); db.refresh(row)
        return self.view_menu(row)

    @staticmethod
    def render_menu_row(row: TelegramMenu, values: dict[str, Any] | None = None, page: int = 1) -> dict:
        advanced = _load(row.advanced_json, {})
        configured_values = advanced.get("values") if isinstance(advanced.get("values"), dict) else {}
        values = {**configured_values, **(values if isinstance(values, dict) else {})}
        substitute = lambda text: re.sub(
            r"\{\{\s*([A-Za-z_][A-Za-z0-9_]{0,79})\s*\}\}",
            lambda match: str(values.get(match.group(1), match.group(0))), str(text),
        )
        items = _load(row.items_json, [])
        page_count = max(1, (len(items) + row.page_size - 1) // row.page_size)
        page = max(1, min(int(page), page_count))
        visible = items[(page - 1) * row.page_size:page * row.page_size]
        buttons = [{
            **item, "label": substitute(item["label"]),
            "value": substitute(item.get("value") or item["label"]),
        } for item in visible]
        buttons.sort(key=lambda item: (item.get("row", 1), item.get("column", 1)))
        if row.keyboard_type == "reply":
            markup = KeyboardBuilder.reply(buttons, **{
                "resize": advanced.get("resize", True),
                "one_time": advanced.get("one_time", False),
            })
        else:
            normalized = KeyboardBuilder.normalize(buttons)
            rows: dict[int, list[dict]] = {}
            offset = (page - 1) * row.page_size
            version = hashlib.sha256(row.items_json.encode("utf-8")).hexdigest()[:8]
            for index, item in enumerate(normalized):
                rows.setdefault(item["row"], []).append({
                    "text": item["label"], "callback_data": f"mn:{row.id}:{version}:{offset + index}:{page}",
                })
            navigation = []
            if page > 1:
                navigation.append({"text": "‹", "callback_data": f"mn:{row.id}:{version}:page:{page - 1}"})
            if page < page_count:
                navigation.append({"text": "›", "callback_data": f"mn:{row.id}:{version}:page:{page + 1}"})
            markup = {"inline_keyboard": [rows[key] for key in sorted(rows)] + ([navigation] if navigation else [])}
        return {"text": substitute(row.message), "reply_markup": markup, "page": page, "pages": page_count}

    def preview_menu(self, db: Session, user_id: int, menu_id: int, values: dict, page: int = 1) -> dict:
        row = db.scalar(select(TelegramMenu).where(TelegramMenu.id == menu_id, TelegramMenu.user_id == user_id))
        if row is None:
            raise HTTPException(404, "Telegram menu not found")
        return self.render_menu_row(row, values, page)

    def delete_menu(self, db: Session, user_id: int, menu_id: int) -> None:
        row = db.scalar(select(TelegramMenu).where(TelegramMenu.id == menu_id, TelegramMenu.user_id == user_id))
        if row is None:
            raise HTTPException(404, "Telegram menu not found")
        if db.scalar(select(TelegramMenu.id).where(TelegramMenu.parent_id == menu_id)):
            raise HTTPException(409, "Move or delete nested menus first")
        db.delete(row); db.commit()

    def render_template(self, db: Session, user_id: int, template_id: int, values: dict) -> dict:
        row = db.scalar(select(TelegramMessageTemplate).where(
            TelegramMessageTemplate.id == template_id, TelegramMessageTemplate.user_id == user_id,
        ))
        if row is None:
            raise HTTPException(404, "Message template not found")
        allowed = set(_load(row.variables_json, [])); defaults = _load(row.defaults_json, {})
        unknown = set(values) - allowed
        if unknown:
            raise HTTPException(422, f"Unknown template variables: {', '.join(sorted(unknown))}")
        merged = {**defaults, **values}
        missing = [name for name in allowed if name not in merged]
        text = row.body
        for name, value in merged.items():
            text = re.sub(r"\{\{\s*" + re.escape(name) + r"\s*\}\}", str(value), text)
        return {"text": text, "missing": missing, "complete": not missing}

    def activity(self, db: Session, user_id: int, bot_id: int | None, limit: int = 100) -> list[dict]:
        statement = select(TelegramActivityLog).where(TelegramActivityLog.user_id == user_id)
        if bot_id is not None:
            self.owned_bot(db, user_id, bot_id)
            statement = statement.where(TelegramActivityLog.bot_id == bot_id)
        rows = db.scalars(statement.order_by(TelegramActivityLog.id.desc()).limit(min(limit, 200))).all()
        return [{"id": row.id, "bot_id": row.bot_id, "action": row.action, "status": row.status,
                 "details": _load(row.details_json, {}), "created_at": row.created_at.isoformat()} for row in rows]

    def list_permissions(self, db: Session, user_id: int, bot_id: int) -> list[dict]:
        self.owned_bot(db, user_id, bot_id)
        rows = db.scalars(select(TelegramBotPermission).where(
            TelegramBotPermission.user_id == user_id,
            TelegramBotPermission.bot_id == bot_id,
        ).order_by(TelegramBotPermission.telegram_user_id)).all()
        return [{
            "id": row.id, "bot_id": row.bot_id, "telegram_user_id": row.telegram_user_id,
            "role": row.role, "permissions": _load(row.permissions_json, []), "enabled": row.enabled,
            "created_at": row.created_at.isoformat(), "updated_at": row.updated_at.isoformat(),
        } for row in rows]

    def save_permission(self, db: Session, user_id: int, bot_id: int, body) -> dict:
        bot = self.owned_bot(db, user_id, bot_id)
        if body.telegram_user_id <= 0:
            raise HTTPException(422, "Telegram user ID must be positive")
        allowed_permissions = {
            "projects.read", "workflows.read", "workflows.run", "workflows.cancel",
            "workflows.retry", "templates.read", "files.read", "system.read", "publish.approve",
        }
        if set(body.permissions) - allowed_permissions:
            raise HTTPException(422, "Permission list contains unsupported operations")
        row = db.scalar(select(TelegramBotPermission).where(
            TelegramBotPermission.bot_id == bot_id,
            TelegramBotPermission.telegram_user_id == body.telegram_user_id,
        ))
        if row is None:
            row = TelegramBotPermission(user_id=user_id, bot_id=bot_id,
                                        telegram_user_id=body.telegram_user_id)
            db.add(row)
        row.role = body.role; row.permissions_json = _json(body.permissions); row.enabled = body.enabled
        self._audit(db, user_id, "permission.save", "completed", bot.id,
                    {"telegram_user_id": body.telegram_user_id, "role": body.role})
        db.commit(); db.refresh(row)
        return {
            "id": row.id, "bot_id": row.bot_id, "telegram_user_id": row.telegram_user_id,
            "role": row.role, "permissions": _load(row.permissions_json, []), "enabled": row.enabled,
            "created_at": row.created_at.isoformat(), "updated_at": row.updated_at.isoformat(),
        }

    def delete_permission(self, db: Session, user_id: int, bot_id: int, permission_id: int):
        bot = self.owned_bot(db, user_id, bot_id)
        row = db.scalar(select(TelegramBotPermission).where(
            TelegramBotPermission.id == permission_id, TelegramBotPermission.bot_id == bot_id,
            TelegramBotPermission.user_id == user_id,
        ))
        if row is None:
            raise HTTPException(404, "Telegram permission not found")
        telegram_user_id = row.telegram_user_id
        db.delete(row)
        self._audit(db, user_id, "permission.delete", "completed", bot.id,
                    {"telegram_user_id": telegram_user_id})
        db.commit()
