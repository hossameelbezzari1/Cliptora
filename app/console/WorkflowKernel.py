"""Dedicated Workflow Console Kernel reusing the shared Console framework."""

from __future__ import annotations

from typing import Any

from app.console.Kernel import ConsoleKernel
from app.console.Registry import CommandRegistry


def create_workflow_registry() -> CommandRegistry:
    """Register all trusted workflow commands via direct class references."""
    from app.console.McpServer import McpServeCommand
    from app.console.commands.DiscoveryCommands import (
        CapabilitiesCommand,
        DescribeCommand,
        ListCommandsCommand,
    )
    from app.console.commands.workflow.ArtifactVersionCommands import ARTIFACT_VERSION_COMMANDS
    from app.console.commands.workflow.NodeBuilderCommands import NODE_BUILDER_COMMANDS
    from app.console.commands.workflow.NodeCatalogCommands import NODE_CATALOG_COMMANDS
    from app.console.commands.workflow.NodeExecutionCommands import NODE_EXECUTION_COMMANDS
    from app.console.commands.workflow.RuntimeCredentialCommands import RUNTIME_CREDENTIAL_COMMANDS
    from app.console.commands.workflow.SchedulerWorkerCommands import SCHEDULER_WORKER_COMMANDS
    from app.console.commands.workflow.TriggerFormCommands import TRIGGER_FORM_COMMANDS
    from app.console.commands.workflow.WorkflowDefinitionCommands import WORKFLOW_DEFINITION_COMMANDS
    from app.console.commands.workflow.WorkflowDiagnosticCommands import WORKFLOW_DIAGNOSTIC_COMMANDS
    from app.console.commands.workflow.WorkflowRunCommands import WORKFLOW_RUN_COMMANDS

    registry = CommandRegistry()
    # Discovery & MCP adapter
    registry.register(CapabilitiesCommand)
    registry.register(DescribeCommand)
    registry.register(McpServeCommand)

    for group in (
        WORKFLOW_DEFINITION_COMMANDS,
        NODE_CATALOG_COMMANDS,
        NODE_BUILDER_COMMANDS,
        NODE_EXECUTION_COMMANDS,
        WORKFLOW_RUN_COMMANDS,
        TRIGGER_FORM_COMMANDS,
        SCHEDULER_WORKER_COMMANDS,
        RUNTIME_CREDENTIAL_COMMANDS,
        ARTIFACT_VERSION_COMMANDS,
        WORKFLOW_DIAGNOSTIC_COMMANDS,
    ):
        registry.register_many(group)
    return registry


def create_workflow_kernel(**kwargs: Any) -> ConsoleKernel:
    """Build the Workflow Management Console kernel sharing the core ConsoleKernel."""
    kwargs.setdefault("prog", "python workflow")
    return ConsoleKernel(create_workflow_registry(), **kwargs)


def run_workflow_console(argv: list[str] | None = None, **kwargs: Any) -> int:
    """Entry point for `python workflow`."""
    raw = list(argv or [])
    if not raw or raw == ["--help"] or raw == ["-h"]:
        raw = ["capabilities"]
    return create_workflow_kernel(**kwargs).run(raw)


__all__ = [
    "create_workflow_kernel",
    "create_workflow_registry",
    "run_workflow_console",
]
