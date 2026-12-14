"""Normalize independent Telegram-agent and Form trigger branches."""
from __future__ import annotations

from typing import Any

from app.workflows.engine.Node import Node


class UnifiedInputNode(Node):
    family = "unified_input"
    group = "Core"
    icon = "lucide:merge"

    operations = {
        "core.unified_input": {
            "label": "Unified Input",
            "icon": "lucide:merge",
            "description": "Normalize the active Telegram or Form branch into one input contract.",
            "settings": {},
            "input_types": ["json"],
            "output_types": ["json"],
            "output_contract": {
                "type": "object",
                "properties": {
                    "active_trigger": {"type": "string"},
                    "ready": {"type": "boolean"},
                    "confirmed": {"type": "boolean"},
                    "values": {"type": "object"},
                },
                "required": ["active_trigger", "ready", "confirmed", "values"],
            },
        }
    }

    def execute_operation(self, operation, node, outputs, source, workdir):
        if operation != "core.unified_input":
            raise ValueError(f"Unsupported Unified Input operation: {operation}")

        form: dict[str, Any] | None = None
        agent: dict[str, Any] | None = None
        for value in outputs.values():
            if not isinstance(value, dict):
                continue
            if value.get("trigger") == "form" and value.get("submitted") is True:
                form = value
            workflow_input = value.get("workflow_input")
            if isinstance(workflow_input, dict) and value.get("inactive") is not True:
                agent = value

        if form is not None and agent is not None:
            raise ValueError("Unified Input received both active triggers; OR execution requires one branch")
        if form is not None:
            data = form.get("data")
            if not isinstance(data, dict):
                raise ValueError("Form Trigger returned invalid data")
            return {
                "active_trigger": "form", "ready": True, "confirmed": True,
                "values": data, "telegram": None,
            }
        if agent is not None:
            item = agent["workflow_input"]
            values = item.get("values")
            if not isinstance(values, dict):
                raise ValueError("AI Agent workflow input values must be an object")
            return {
                "active_trigger": "telegram",
                "ready": item.get("ready") is True,
                "confirmed": item.get("confirmed") is True,
                "values": values,
                "telegram": item.get("telegram"),
                "reply": item.get("reply"),
            }
        raise ValueError("Unified Input requires one active Telegram Agent or Form Trigger branch")
