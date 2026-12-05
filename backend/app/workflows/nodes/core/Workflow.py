"""Execute another saved workflow as a bounded sub-workflow."""
from __future__ import annotations

import json
from contextvars import ContextVar
from pathlib import Path
from typing import Any

from sqlalchemy import select

from app.core.Database import SessionLocal
from app.models import WorkflowDefinition
from app.workflows.engine.Node import Node
from app.workflows.nodes.core.Project import workspace_identity


_stack: ContextVar[tuple[int, ...]] = ContextVar("cliptora_subworkflow_stack", default=())


class WorkflowNode(Node):
    family = "workflow"
    group = "Core"
    icon = "lucide:workflow"
    operations = {
        "core.workflow": {
            "label": "Workflow",
            "icon": "lucide:workflow",
            "description": "Execute another saved workflow with the same source and project context.",
            "settings": {"workflow_id": 0},
            "input_types": ["json", "media"],
            "output_types": ["json"],
        }
    }
    parameter_fields = {
        "core.workflow": {
            "workflow_id": {
                "type": "integer",
                "title": "Workflow",
                "default": 0,
                "description": "Choose another workflow to execute.",
            }
        }
    }

    def execute_operation(self, operation, node, outputs, source, workdir):
        workflow_id = (node.get("settings") or {}).get("workflow_id")
        if type(workflow_id) is not int or workflow_id < 1:
            raise ValueError("Select a workflow to execute")

        owner_id, _project_id = workspace_identity(workdir)
        stack = _stack.get()
        if workflow_id in stack:
            raise ValueError("Recursive workflow execution is not allowed")
        if len(stack) >= 5:
            raise ValueError("Sub-workflow nesting is limited to 5 levels")

        with SessionLocal() as db:
            definition = db.scalar(select(WorkflowDefinition).where(
                WorkflowDefinition.id == workflow_id,
                WorkflowDefinition.user_id == owner_id,
            ))
            if definition is None:
                raise ValueError("Selected workflow was not found")
            child_nodes = json.loads(definition.nodes_json)

        child_workspace = (
            Path(workdir) / "subworkflows" / str(workflow_id) / Path(workdir).name
        )
        cancelled = node.get("_cancelled_callback")
        if not callable(cancelled):
            cancelled = lambda: False

        from app.workflows.engine.Engine import run_graph
        token = _stack.set((*stack, workflow_id))
        try:
            result = run_graph(
                child_nodes,
                source,
                child_workspace,
                lambda _progress, _current, _results: None,
                cancelled,
            )
        finally:
            _stack.reset(token)

        return {
            "workflow_id": workflow_id,
            "workflow_name": definition.name,
            "status": result["status"],
            "nodes": result.get("nodes", {}),
        }
