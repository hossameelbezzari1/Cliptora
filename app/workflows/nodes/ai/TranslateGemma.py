
from __future__ import annotations

from app.workflows.engine.Node import Node
from app.services.GeneralAIModels import (
    execute_ai,
    general_settings,
    general_fields,
)


class TranslateGemmaNode(Node):
    family = "translategemma"
    group = "AI"
    icon = "brand:translategemma"

    operations = {
        "ai.translategemma_local": {
            "label": "TranslateGemma",
            "icon": "brand:translategemma",
            "settings": general_settings(),
            "input_types": ["text", "json"],
            "output_types": ["json"],
        }
    }

    parameter_fields = {
        "ai.translategemma_local": general_fields()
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
            provider="translategemma",
            settings=node.get("settings") or {},
            outputs=outputs,
        )
