
"""Project Timeline and Telegram entry points for CLIPTORA.

Both are regular Node subclasses; Registry.py discovers them automatically.
The trusted dispatcher injects __cliptora_trigger_event into a RUN snapshot,
never into the saved workflow definition. A trigger does not itself poll APIs.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from app.workflows.engine.Node import Node
from app.services.telegram.MessageParser import MessageParser


def _event(node: dict[str, Any], origin: str) -> dict[str, Any]:
    settings = node.get("settings") or {}
    payload = settings.get("__cliptora_trigger_event")
    if not isinstance(payload, dict) or payload.get("origin") != origin:
        raise ValueError(
            f"{origin} trigger requires a real event from the CLIPTORA dispatcher; "
            "running the node manually does not manufacture an event"
        )
    return payload


class TimelineTriggerNode(Node):
    family = "timeline_trigger"
    group = "Triggers"
    icon = "lucide:film"
    operations = {
        "core.timeline_trigger": {
            "label": "Timeline Video Trigger",
            "icon": "lucide:film",
            "settings": {"enabled": True},
            "input_types": [],
            "output_types": ["json", "media"],
        }
    }
    parameter_fields = {
        "core.timeline_trigger": {
            "enabled": {"type": "boolean", "title": "Enabled", "default": True},
        }
    }

    def execute_operation(self, operation, node, outputs, source, workdir):
        payload = _event(node, "timeline")
        if (node.get("settings") or {}).get("enabled") is not True:
            raise ValueError("Timeline trigger is disabled")
        if not isinstance(source, Path) or not source.is_file():
            raise ValueError("Timeline trigger needs a project-owned video media asset")
        media_id = payload.get("media_id")
        if type(media_id) is not int or media_id < 1:
            raise ValueError("Timeline trigger event is missing media_id")
        return {
            "trigger": {"type": "timeline", "status": "received"},
            "media_id": media_id,
            "source_id": payload.get("source_id"),
            "target_clip_client_id": payload.get("target_clip_client_id"),
            "video": str(source),
            "source_path": str(source),
            "filename": source.name,
        }


class TelegramTriggerNode(Node):
    family = "telegram_trigger"
    group = "Triggers"
    icon = "lucide:send"
    operations = {
        "core.telegram_trigger": {
            "label": "Telegram Message Trigger",
            "icon": "lucide:send",
            "settings": {
                "enabled": False,
                "allowed_chat_ids": [],
                "command": "/recap",
                "match_mode": "command",
                "test_chat_id": 0,
                "test_message": "CLIPTORA bot is connected.",
                "input_format": "text",
                "dynamic_inputs": [],
                "manual_test_message": "Hello CLIPTORA",
                "start_message": "Workflow started. Choose an option:",
                "menu_items": [],
                "credential_id": None,
                "download_attachments": False,
                "or_trigger": False,
            },
            "credentials": ["telegram"],
            "input_types": [],
            "output_types": ["json", "text"],
        }
    }
    parameter_fields = {
        "core.telegram_trigger": {
            "enabled": {"type": "boolean", "title": "Enabled", "default": False},
            "or_trigger": {"type": "boolean", "title": "Independent OR Trigger", "default": False},
            "allowed_chat_ids": {
                "type": "array", "title": "Allowed Telegram Chat IDs",
                "items": {"type": "integer"},
                "description": "Only messages from these chat IDs start this workflow.",
            },
            "command": {
                "type": "string", "title": "Command", "default": "/recap",
                "description": "Example: /recap Film Title",
                "visible_if": {"match_mode": "command"},
            },
            "match_mode": {
                "type": "string", "title": "Message matching", "default": "command",
                "enum": ["command", "any"],
                "description": "Command requires /recap. Any starts on every allowed text message.",
            },
            "test_chat_id": {"type": "integer", "title": "Test Chat ID", "default": 0},
            "test_message": {"type": "string", "title": "Test Message", "default": "CLIPTORA bot is connected."},
            "input_format": {
                "type": "string",
                "title": "Input Format",
                "default": "text",
                "enum": ["text", "key_value", "json"],
            },
            "dynamic_inputs": {
                "type": "array",
                "title": "Dynamic Inputs",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {
                            "type": "string",
                            "title": "Variable Name",
                        },
                        "type": {
                            "type": "string",
                            "title": "Data Type",
                            "enum": [
                                "string", "integer", "number",
                                "boolean", "url", "json",
                                "array", "object"
                            ],
                            "default": "string",
                        },
                        "required": {
                            "type": "boolean",
                            "title": "Required",
                            "default": True,
                        },
                        "default": {
                            "type": "string",
                            "title": "Default Value",
                        },
                    },
                    "additionalProperties": False,
                },
            },
            "manual_test_message": {
                "type": "string",
                "title": "Manual Test Input",
                "default": "Hello CLIPTORA",
                "description": "Used only when you execute this trigger manually in the editor.",
            },
            "start_message": {"type": "string", "title": "Reply when workflow starts", "default": "Workflow started. Choose an option:"},
            "download_attachments": {
                "type": "boolean", "title": "Download Authorized Attachments", "default": False,
                "description": "Store validated Telegram files in the selected CLIPTORA project before execution.",
            },
            "menu_items": {
                "type": "array", "title": "Dynamic Menu",
                "items": {
                    "type": "object",
                    "properties": {
                        "label": {"type": "string", "title": "Button label"},
                        "value": {"type": "string", "title": "Message / command"},
                        "row": {"type": "integer", "title": "Menu row", "default": 0},
                    },
                    "additionalProperties": False,
                },
                "description": "Add buttons dynamically. Buttons on the same row number appear side by side.",
            },
        }
    }

    def execute_operation(self, operation, node, outputs, source, workdir):
        settings = node.get("settings") or {}
        if settings.get("enabled") is not True:
            raise ValueError("Telegram trigger is disabled")
        allowed = settings.get("allowed_chat_ids")
        if not isinstance(allowed, list) or not allowed or any(type(x) is not int for x in allowed):
            raise ValueError("Telegram trigger needs an explicit chat ID allowlist")
        match_mode = str(settings.get("match_mode") or "command")
        command = str(settings.get("command") or "").strip()
        if match_mode == "command" and not re.fullmatch(r"/[A-Za-z][A-Za-z0-9_]{0,31}", command):
            raise ValueError("Telegram command must look like /recap")
        payload = settings.get("__cliptora_trigger_event")
        if (
            settings.get("or_trigger") is True
            and (
                not isinstance(payload, dict)
                or payload.get("origin") != "telegram"
            )
        ):
            return {
                "inactive": True,
                "trigger": {"type": "telegram", "status": "inactive"},
                "values": {}, "attachments": [],
            }
        simulated = not isinstance(payload, dict) or payload.get("origin") != "telegram"
        if simulated:
            test_chat_id = settings.get("test_chat_id")
            if type(test_chat_id) is not int or test_chat_id not in allowed:
                raise ValueError(
                    "Manual Telegram execution requires Test Chat ID to be in Allowed Telegram Chat IDs"
                )
            manual_text = str(
                settings.get("manual_test_message") or (f"{command} Test" if command else "Hello CLIPTORA")
            ).strip()
            if (
                match_mode != "any"
                and not re.match(
                    rf"^{re.escape(command)}(?:@[A-Za-z0-9_]+)?(?:\s+.*)?$",
                    manual_text,
                    re.IGNORECASE | re.DOTALL,
                )
            ):
                manual_text = f"{command} {manual_text or 'Test'}"
            payload = {
                "origin": "telegram",
                "chat_id": test_chat_id,
                "message_id": None,
                "update_id": None,
                "text": manual_text,
            }
        chat_id = payload.get("chat_id")
        if type(chat_id) is not int or chat_id not in allowed:
            raise ValueError("Telegram chat is not allowed")
        text = str(payload.get("text") or "").strip()
        if match_mode == "any":
            film_name = text
        else:
            match = re.fullmatch(rf"{re.escape(command)}(?:@[A-Za-z0-9_]+)?(?:\s+(.+))?", text, flags=re.IGNORECASE | re.DOTALL)
            if not match:
                raise ValueError(f"Send {command} followed by an optional message")
            film_name = str(match.group(1) or command).strip()
        if len(text) > 4096:
            raise ValueError("Telegram message is too long")

        parsed = MessageParser.parse(text, settings)

        values = parsed["values"]

        legacy_title = values.get("title") or film_name
        return {
            "trigger": {
                "type": "telegram",
                "status": "test" if simulated else "received",
            },
            "chat_id": chat_id,
            "message_id": payload.get("message_id"),
            "update_id": payload.get("update_id"),
            "film_name": legacy_title,
            "text": film_name,
            "original_message": text,
            "command": parsed["command"],
            "arguments": parsed["arguments"],
            "args": parsed["args"],
            "values": values,
            "parameters": payload.get("parameters", {}),
            "attachments": payload.get("attachments", []),
            "attachments_count": payload.get("attachments_count", 0),
            "caption": payload.get("caption"),
            "sender": payload.get("sender", {}),
            "chat_type": payload.get("chat_type"),
            "is_manual": simulated,
        }
