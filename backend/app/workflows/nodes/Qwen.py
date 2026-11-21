
from __future__ import annotations

from app.workflows.Node import Node
from app.services.GeneralAIModels import (
    execute_ai,
    general_settings,
    general_fields,
)


class QwenNode(Node):
    family = "qwen"
    group = "AI"
    icon = "brand:qwen"

    operations = {
        "ai.qwen_local": {
            "label": "Qwen",
            "icon": "brand:qwen",
            "settings": general_settings(),
            "input_types": ["text", "json"],
            "output_types": ["json"],
        }
    }

    parameter_fields = {
        "ai.qwen_local": general_fields()
    }

    def execute_operation(
        self,
        operation,
        node,
        outputs,
        source,
        workdir,
    ):
        if operation != "ai.qwen_local":
            raise ValueError(
                f"Unsupported Qwen operation: {operation}"
            )

        return execute_ai(
            provider="qwen",
            settings=node.get("settings") or {},
            outputs=outputs,
            progress=node.get("_progress_callback"),
            cancelled=node.get("_cancelled_callback"),
        )
