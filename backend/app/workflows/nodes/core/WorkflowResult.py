"""Terminal workflow result contract with optional Telegram notification."""
from __future__ import annotations

from typing import Any

from app.workflows.engine.Node import Node


def _find(value: Any, names: tuple[str, ...], depth: int = 0):
    if depth > 8:
        return None
    if isinstance(value, dict):
        for name in names:
            if value.get(name) not in (None, ""):
                return value[name]
        for nested in value.values():
            found = _find(nested, names, depth + 1)
            if found is not None:
                return found
    elif isinstance(value, list):
        for nested in value[:200]:
            found = _find(nested, names, depth + 1)
            if found is not None:
                return found
    return None


class WorkflowResultNode(Node):
    family = "workflow_result"
    group = "Output"
    icon = "lucide:badge-check"
    operations = {
        "core.workflow_result": {
            "label": "Workflow Result", "icon": "lucide:badge-check",
            "settings": {"notify_telegram": True},
            "input_types": ["json"], "output_types": ["json"],
        }
    }
    parameter_fields = {
        "core.workflow_result": {
            "notify_telegram": {"type": "boolean", "title": "Notify Telegram on Completion"},
        }
    }

    def execute_operation(self, operation, node, outputs, source, workdir):
        if operation != "core.workflow_result":
            raise ValueError(f"Unsupported Workflow Result operation: {operation}")
        unified = next((value for value in outputs.values() if isinstance(value, dict)
                        and value.get("active_trigger") in {"telegram", "form"}), {})
        url = _find(outputs, ("youtube_video_url", "video_url", "published_url"))
        video_path = _find(outputs, ("video_path",))
        result = {
            "status": "completed", "active_trigger": unified.get("active_trigger"),
            "video_url": url, "video_path": video_path,
        }
        telegram = unified.get("telegram") if isinstance(unified, dict) else None
        tools = next((value.get("agent_tools") for value in outputs.values()
                      if isinstance(value, dict) and isinstance(value.get("agent_tools"), dict)), None)
        if (node.get("settings") or {}).get("notify_telegram") is True and isinstance(telegram, dict) and isinstance(tools, dict):
            chat_id = telegram.get("chat_id")
            if type(chat_id) is int:
                from app.services.telegram.AgentWorkflowTools import AgentWorkflowTools
                message = "✅ سالينا Workflow بنجاح."
                if url:
                    message += f"\n{url}"
                AgentWorkflowTools.execute(
                    "reply_message", {"text": message}, cfg=tools,
                    chat_id=chat_id, workdir=workdir, confirmed=True,
                )
                result["telegram_notified"] = True
        return result
