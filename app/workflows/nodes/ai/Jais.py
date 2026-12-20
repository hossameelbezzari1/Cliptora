
from __future__ import annotations

from app.workflows.engine.Node import Node
from app.services.GeneralAIModels import (
    execute_ai,
    general_settings,
    general_fields,
)


class JaisNode(Node):
    family = "jais"
    group = "AI"
    icon = "brand:jais"

    operations = {
        "ai.jais_local": {
            "label": "Jais",
            "icon": "brand:jais",
            "settings": general_settings(),
            "input_types": ["text", "json"],
            "output_types": ["json"],
        }
    }

    parameter_fields = {
        "ai.jais_local": general_fields()
    }

    def execute_operation(
        self,
        operation,
        node,
        outputs,
        source,
        workdir,
    ):
        return execute_ai(
            provider="jais",
            settings=node.get("settings") or {},
            outputs=outputs,
        )
