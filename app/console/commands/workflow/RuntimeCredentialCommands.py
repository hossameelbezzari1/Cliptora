"""AI Runtime, Model, Agent, and Workflow Credential management commands."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select

from app.console.Command import (
    ArgumentSpec,
    AuthRequirement,
    Command,
    CommandContext,
    CommandResult,
    ConsoleIO,
    OptionSpec,
    SideEffect,
)
from app.console.commands.CredentialCommands import CredentialListCommand, CredentialTestCommand
from app.console.commands.workflow.NodeExecutionCommands import NodeExecuteCommand
from app.models import WorkflowDefinition
from app.policies.Gate import Gate
from app.services.CredentialService import API_PROVIDERS, BROWSER_PROVIDERS, MODEL_PROVIDERS, CredentialService
from app.workflows.engine.Catalog import NODE_TYPES
from app.workflows.runtime.RuntimeRegistry import runtime_registry
from app.workflows.runtime.ai.ModelRuntime import MODEL_RUNTIMES
from app.workflows.utils.ModelConstants import (
    GEMINI_IMAGE_MODELS,
    GEMINI_TEXT_MODELS,
    OPENAI_IMAGE_MODELS,
    OPENAI_TEXT_MODELS,
)


class ModelListCommand(Command):
    name = "model:list"
    description = "List supported AI model providers, registered runtimes, and known model IDs"
    group = "ai"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY
    options = (OptionSpec(name="provider", description="Optional provider filter (openai, gemini, ollama, qwen, jais)", default=""),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        flt = (args["provider"] or "").strip().lower()
        catalog = {
            "openai": {"runtime": "OpenAINode", "text_models": list(OPENAI_TEXT_MODELS), "image_models": list(OPENAI_IMAGE_MODELS)},
            "gemini": {"runtime": "GeminiNode", "text_models": list(GEMINI_TEXT_MODELS), "image_models": list(GEMINI_IMAGE_MODELS)},
            "ollama": {"runtime": "OllamaNode", "text_models": ["local-ollama-models"]},
            "qwen": {"runtime": "QwenNode", "text_models": [k for k in NODE_TYPES if "qwen" in k.lower()]},
            "jais": {"runtime": "JaisNode", "text_models": [k for k in NODE_TYPES if "jais" in k.lower()]},
            "translategemma": {"runtime": "TranslateGemmaNode", "text_models": [k for k in NODE_TYPES if "translate" in k.lower()]},
        }
        if flt:
            catalog = {k: v for k, v in catalog.items() if flt in k}
        data = {
            "registered_runtimes": sorted(MODEL_RUNTIMES.keys()),
            "providers": catalog,
        }
        return CommandResult(data=data, message=f"Listed {len(catalog)} AI model provider(s).")


class ModelTestCommand(Command):
    name = "model:test"
    description = "Test an owned AI model credential against its provider without exposing API keys"
    group = "ai"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="credential_id", description="Owned AI credential ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        return CredentialTestCommand().handle(ctx, args)


class AgentListCommand(Command):
    name = "agent:list"
    description = "List registered AI agent, tool, and memory node types and runtimes"
    group = "ai"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        agents = sorted(k for k in NODE_TYPES if "agent" in k.lower())
        tools = sorted(k for k in NODE_TYPES if "tool" in k.lower())
        memory = sorted(k for k in NODE_TYPES if "memory" in k.lower() or "context" in k.lower())
        data = {
            "registered_runtimes": list(runtime_registry.names()),
            "agent_nodes": agents,
            "tool_nodes": tools,
            "memory_nodes": memory,
        }
        return CommandResult(data=data, message=f"Discovered {len(agents)} agent, {len(tools)} tool, and {len(memory)} memory node(s).")


class AgentToolsCommand(Command):
    name = "agent:tools"
    description = "List registered AI agent tool nodes and their parameter schemas"
    group = "ai"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        tools = [
            {"type": k, "label": v.get("label", k), "group": v.get("group", ""), "settings": v.get("settings", {})}
            for k, v in sorted(NODE_TYPES.items())
            if "tool" in k.lower()
        ]
        return CommandResult(data=tools, message=f"Found {len(tools)} registered agent tool node(s).")


class AgentExecuteCommand(Command):
    name = "agent:execute"
    description = "Execute an AI agent node in a workflow or standalone with authorized user context"
    group = "ai"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_EXTERNAL
    arguments = (
        ArgumentSpec(name="target", description="Agent node type OR workflow ID", required=True),
        ArgumentSpec(name="node_id", description="Node ID when targeting a workflow", required=False, default=""),
    )
    options = (
        OptionSpec(name="settings", description="JSON object or file path of settings", default=""),
        OptionSpec(name="input", description="JSON object or file path of inputs", default=""),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        return NodeExecuteCommand().handle(
            ctx,
            {
                "target": args["target"],
                "node_id": args["node_id"],
                "settings": args["settings"],
                "input": args["input"],
                "run": None,
                "source": "",
            },
        )


class AgentMemoryCommand(Command):
    name = "agent:memory"
    description = "Inspect registered agent memory nodes configured in owned workflows (redacted)"
    group = "ai"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    options = (OptionSpec(name="workflow", description="Optional workflow ID filter", option_type=int, default=None),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            stmt = select(WorkflowDefinition).where(WorkflowDefinition.user_id == user.id)
            if args["workflow"] is not None:
                stmt = stmt.where(WorkflowDefinition.id == int(args["workflow"]))
            rows = db.scalars(stmt).all()
        configs = []
        for row in rows:
            for n in json.loads(row.nodes_json or "[]"):
                if isinstance(n, dict) and ("memory" in str(n.get("type") or "").lower()):
                    configs.append({"workflow_id": row.id, "node_id": n.get("id"), "type": n.get("type")})
        return CommandResult(data=configs, message=f"Found {len(configs)} configured agent memory node(s).")


class CredentialProvidersCommand(Command):
    name = "credential:providers"
    description = "List supported API, AI model, and browser credential providers"
    group = "credentials"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        data = {
            "api_providers": sorted(API_PROVIDERS),
            "model_providers": sorted(MODEL_PROVIDERS),
            "browser_providers": sorted(BROWSER_PROVIDERS),
        }
        return CommandResult(data=data, message=f"{len(API_PROVIDERS)} API and {len(BROWSER_PROVIDERS)} browser provider(s).")


class CredentialUsageCommand(Command):
    name = "credential:usage"
    description = "Show which owned workflows reference a specific credential ID"
    group = "credentials"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="credential_id", description="Owned credential ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        cred_id = int(args["credential_id"])
        service = CredentialService()
        with ctx.db_session() as db:
            row = service.get_owned(db, user.id, cred_id)
            Gate.authorize(user, "view", row)
            workflows = db.scalars(select(WorkflowDefinition).where(WorkflowDefinition.user_id == user.id)).all()
        refs = []
        for wf in workflows:
            for n in json.loads(wf.nodes_json or "[]"):
                if isinstance(n, dict) and (n.get("settings") or {}).get("credential_id") in (cred_id, str(cred_id)):
                    refs.append({"workflow_id": wf.id, "workflow_name": wf.name, "node_id": n.get("id"), "node_type": n.get("type")})
        return CommandResult(
            data={"credential_id": cred_id, "provider": row.provider, "references": refs},
            message=f"Credential #{cred_id} is referenced by {len(refs)} workflow node(s).",
        )


class CredentialValidateCommand(Command):
    name = "credential:validate"
    description = "Validate owned credential record integrity without revealing secret contents"
    group = "credentials"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="credential_id", description="Owned credential ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        service = CredentialService()
        with ctx.db_session() as db:
            row = service.get_owned(db, user.id, int(args["credential_id"]))
            Gate.authorize(user, "view", row)
            meta = service.view(row)
            has_blob = bool(row.encrypted_data)
        return CommandResult(
            data={"valid": has_blob, "credential": meta},
            message=f"Credential #{row.id} ({row.provider}) integrity: {'VALID' if has_blob else 'INVALID'}.",
        )


RUNTIME_CREDENTIAL_COMMANDS: tuple[type[Command], ...] = (
    ModelListCommand,
    ModelTestCommand,
    AgentListCommand,
    AgentToolsCommand,
    AgentExecuteCommand,
    AgentMemoryCommand,
    CredentialListCommand,
    CredentialTestCommand,
    CredentialProvidersCommand,
    CredentialUsageCommand,
    CredentialValidateCommand,
)

__all__ = ["RUNTIME_CREDENTIAL_COMMANDS"]
