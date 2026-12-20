"""Authorized tool bundle consumed by the reusable AI Agent node."""
from __future__ import annotations

from app.workflows.engine.Node import Node


TOOLS = (
    "reply_message", "get_progress", "get_screenshot", "get_result",
    "cancel_execution", "retry_failed_node", "send_video",
)


class AgentToolsNode(Node):
    family = "agent_tools"
    group = "AI Agents"
    icon = "lucide:wrench"
    operations = {
        "ai.agent_tools": {
            "label": "Workflow Agent Tools", "icon": "lucide:wrench",
            "credentials": ["telegram"],
            "settings": {
                "credential_id": None, "allowed_chat_ids": [],
                "enabled_tools": list(TOOLS), "require_confirmation": True,
            },
            "input_types": ["json"], "output_types": ["json"],
        }
    }
    parameter_fields = {
        "ai.agent_tools": {
            "credential_id": {"type": "integer", "title": "Telegram Credential", "minimum": 1},
            "allowed_chat_ids": {"type": "array", "title": "Authorized Chat IDs", "items": {"type": "integer"}},
            "enabled_tools": {"type": "array", "title": "Enabled Tools", "items": {"type": "string", "enum": list(TOOLS)}},
            "require_confirmation": {"type": "boolean", "title": "Confirm Consequential Actions"},
        }
    }

    def execute_operation(self, operation, node, outputs, source, workdir):
        if operation != "ai.agent_tools":
            raise ValueError(f"Unsupported Agent Tools operation: {operation}")
        cfg = node.get("settings") or {}
        enabled = cfg.get("enabled_tools") or list(TOOLS)
        if not isinstance(enabled, list) or any(item not in TOOLS for item in enabled):
            raise ValueError("Agent Tools contains an unsupported tool")
        return {
            "agent_tools": {
                "enabled": list(dict.fromkeys(enabled)),
                "confirmation_required": cfg.get("require_confirmation") is not False,
                "credential_id": cfg.get("credential_id"),
                "allowed_chat_ids": cfg.get("allowed_chat_ids") or [],
            }
        }
