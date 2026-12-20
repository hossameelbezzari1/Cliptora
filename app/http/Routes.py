"""Backward-compatible alias for routes.api."""

from routes.api import (
    WorkflowTypeCompatibilityRequest,
    available_ai_models,
    router,
    workflow_node_families,
    workflow_node_list,
    workflow_type_catalog,
    workflow_type_compatibility,
)

__all__ = [
    "WorkflowTypeCompatibilityRequest",
    "available_ai_models",
    "router",
    "workflow_node_families",
    "workflow_node_list",
    "workflow_type_catalog",
    "workflow_type_compatibility",
]
