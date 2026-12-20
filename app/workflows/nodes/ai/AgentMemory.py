"""Agent window memory with optional persistent conversation scope."""

from __future__ import annotations

from app.workflows.engine.Node import Node


class AgentMemoryNode(Node):

    family = "agent_memory"
    group = "AI"
    icon = "lucide:database"

    operations = {
        "ai.window_memory": {
            "label": "Window Memory",
            "icon": "lucide:database",

            "credentials": ["telegram"],

            "credential_required": True,

            "credential_visible_if": {
                "scope": "telegram_conversation",
            },

            "settings": {
                "max_messages": 8,
                "scope": "workflow_run",
                "credential_id": None,
                "session_key": "cliptora-agent",
                "retention_days": 30,
            },

            "input_types": ["json"],
            "output_types": ["json"],
        },
    }

    parameter_fields = {
        "ai.window_memory": {
            "max_messages": {
                "type": "integer",
                "title": "Recent Steps to Remember",
                "minimum": 1,
                "maximum": 30,
                "default": 8,
            },

            "scope": {
                "type": "string",
                "title": "Memory Scope",
                "enum": [
                    "workflow_run",
                    "telegram_conversation",
                ],
                "default": "workflow_run",
            },

            "credential_id": {
                "type": "integer",
                "title": "Telegram Credential",
                "minimum": 1,
                "visible_if": {
                    "scope": "telegram_conversation",
                },
            },

            "session_key": {
                "type": "string",
                "title": "Session Key",
                "visible_if": {
                    "scope": "telegram_conversation",
                },
            },

            "retention_days": {
                "type": "integer",
                "title": "Retention Days",
                "minimum": 1,
                "maximum": 30,
                "visible_if": {
                    "scope": "telegram_conversation",
                },
            },
        },
    }

    def execute_operation(
        self,
        operation,
        node,
        outputs,
        source,
        workdir,
    ):
        cfg = node.get("settings") or {}

        count = cfg.get("max_messages", 8)

        if type(count) is not int or not 1 <= count <= 30:
            raise ValueError(
                "Window Memory must remember "
                "1 to 30 recent steps"
            )

        scope = str(
            cfg.get("scope") or "workflow_run"
        )

        if scope == "workflow_run":
            return {
                "agent_memory": {
                    "max_messages": count,
                    "scope": scope,
                    "values": {},
                },
            }

        if scope != "telegram_conversation":
            raise ValueError(
                "Unsupported Agent Memory scope"
            )

        trigger = next(
            (
                value
                for value in outputs.values()
                if isinstance(value, dict)
                and isinstance(value.get("trigger"), dict)
                and value["trigger"].get("type") == "telegram"
            ),
            None,
        )

        if trigger is None or trigger.get("inactive") is True:
            return {
                "agent_memory": {
                    "max_messages": count,
                    "scope": scope,
                    "inactive": True,
                    "values": {},
                },
            }

        chat_id = trigger.get("chat_id")

        if type(chat_id) is not int:
            raise ValueError(
                "Persistent Agent Memory requires "
                "a Telegram chat ID"
            )

        credential_id = cfg.get("credential_id")

        if type(credential_id) is not int or credential_id < 1:
            raise ValueError(
                "Persistent Agent Memory requires "
                "a Telegram credential"
            )

        from app.services.telegram.SessionManager import (
            SessionManager,
        )

        session_key = str(
            cfg.get("session_key") or "cliptora-agent"
        )

        retention_days = int(
            cfg.get("retention_days", 30)
        )

        result = SessionManager.execute(
            {
                "settings": {
                    "credential_id": credential_id,
                },
            },
            chat_id,
            "get",
            session_key,
            ttl_seconds=retention_days * 86400,
        )

        return {
            "agent_memory": {
                "max_messages": count,
                "scope": scope,
                "values": result.get("values") or {},
                "session_key": session_key,
                "credential_id": credential_id,
                "chat_id": chat_id,
                "retention_days": retention_days,
            },
        }