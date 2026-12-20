"""Automatic Node Discovery & Capability Schema commands.

Consumes the existing Python Node Registry (`app.workflows.engine.Registry` and
`app.workflows.engine.Catalog`) as the Single Source of Truth shared with the
React SchemaRenderer and Workflow Engine.
"""

from __future__ import annotations

from typing import Any

from app.console.Command import (
    ArgumentSpec,
    AuthRequirement,
    Command,
    CommandContext,
    CommandResult,
    ConsoleError,
    ConsoleIO,
    ExitCode,
    OptionSpec,
    SideEffect,
)
from app.workflows.engine.Catalog import NODE_TYPES, tool_catalog
from app.workflows.engine.Schemas import node_catalog_entry


def _resolve_node_entry(node_type: str) -> dict[str, Any]:
    key = node_type.strip()
    meta = NODE_TYPES.get(key)
    if meta is None:
        raise ConsoleError(
            f"Unknown workflow node type: {node_type!r}. Run 'python workflow node:list' to see registered nodes.",
            code="not_found",
            exit_code=ExitCode.NOT_FOUND,
        )
    return node_catalog_entry(key, meta)


def _node_category(entry: dict[str, Any]) -> str:
    node_type = str(entry.get("type") or "")
    prefix = node_type.split(".", 1)[0] if "." in node_type else ""
    group = str(entry.get("group") or "")
    return prefix or group.lower()


class NodeListCommand(Command):
    name = "node:list"
    description = "List all workflow nodes automatically discovered from the Node Registry"
    group = "nodes"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY
    options = (
        OptionSpec(name="category", description="Filter by category/prefix or group (e.g. ai, audio, browser, telegram)", default=""),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        cat = (args["category"] or "").strip().lower()
        entries = tool_catalog()
        items = []
        for entry in sorted(entries, key=lambda e: str(e.get("type") or "")):
            entry_cat = _node_category(entry).lower()
            entry_group = str(entry.get("group") or "").lower()
            if cat and cat not in entry_cat and cat not in entry_group:
                continue
            items.append(
                {
                    "type": entry["type"],
                    "label": entry.get("label", entry["type"]),
                    "category": entry_cat,
                    "group": entry.get("group", ""),
                    "description": entry.get("description", ""),
                    "credentials": entry.get("credentials", []),
                    "input_types": entry.get("input_types", []),
                    "output_types": entry.get("output_types", []),
                }
            )
        return CommandResult(data=items, message=f"Discovered {len(items)} registered node(s).")

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        items = result.data or []
        if not items:
            io.info("No nodes matched the given category.")
            return
        io.table(
            ["TYPE", "LABEL", "GROUP"],
            [[n["type"], n["label"], n["group"]] for n in items],
        )
        io.info(f"\nShowing {len(items)} registered node(s).")


class NodeSearchCommand(Command):
    name = "node:search"
    description = "Search registered workflow nodes by keyword across type, label, group, and description"
    group = "nodes"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="query", description="Search keyword (e.g. transcription, gemini, telegram)", required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        q = args["query"].strip().lower()
        matches = []
        for entry in sorted(tool_catalog(), key=lambda e: str(e.get("type") or "")):
            haystack = " ".join(
                [
                    str(entry.get("type") or ""),
                    str(entry.get("label") or ""),
                    str(entry.get("group") or ""),
                    str(entry.get("description") or ""),
                ]
            ).lower()
            if q in haystack:
                matches.append(
                    {
                        "type": entry["type"],
                        "label": entry.get("label", entry["type"]),
                        "group": entry.get("group", ""),
                        "description": entry.get("description", ""),
                    }
                )
        return CommandResult(data=matches, message=f"Found {len(matches)} node(s) matching '{args['query']}'.")

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        items = result.data or []
        if not items:
            io.info(result.message)
            return
        io.table(["TYPE", "LABEL", "GROUP"], [[n["type"], n["label"], n["group"]] for n in items])


class NodeShowCommand(Command):
    name = "node:show"
    description = "Show complete metadata and capabilities for a registered workflow node"
    group = "nodes"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="node_type", description="Registered node type ID (e.g. audio.transcribe)", required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        entry = _resolve_node_entry(args["node_type"])
        return CommandResult(data=entry, message=f"Node '{entry['type']}' ({entry.get('label')})")


class NodeSchemaCommand(Command):
    name = "node:schema"
    description = "Export the full single-source-of-truth parameter/port/runtime schema for a node"
    group = "nodes"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="node_type", description="Registered node type ID", required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        entry = _resolve_node_entry(args["node_type"])
        schema = {
            "type": entry["type"],
            "label": entry.get("label"),
            "category": _node_category(entry),
            "group": entry.get("group"),
            "description": entry.get("description", ""),
            "parameters_schema": entry.get("parameters_schema", {}),
            "action_parameters": entry.get("action_parameters", {}),
            "actions": entry.get("actions", []),
            "settings": entry.get("settings", {}),
            "credentials": entry.get("credentials", []),
            "input_types": entry.get("input_types", []),
            "output_types": entry.get("output_types", []),
            "source_picker": entry.get("source_picker", False),
            "execution_modes": ["once", "for_each", "batch"],
            "backend_executor": entry.get("backend_executor"),
        }
        return CommandResult(data=schema, message=f"Schema for node '{entry['type']}'.")


class NodeInputsCommand(Command):
    name = "node:inputs"
    description = "Inspect input ports, accepted connection types, and credential requirements of a node"
    group = "nodes"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="node_type", description="Registered node type ID", required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        entry = _resolve_node_entry(args["node_type"])
        data = {
            "type": entry["type"],
            "input_types": entry.get("input_types", []),
            "source_picker": entry.get("source_picker", False),
            "credentials": entry.get("credentials", []),
            "parameters_schema": entry.get("parameters_schema", {}),
        }
        return CommandResult(data=data, message=f"Inputs for node '{entry['type']}'.")


class NodeOutputsCommand(Command):
    name = "node:outputs"
    description = "Inspect output port types and structure of a node"
    group = "nodes"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="node_type", description="Registered node type ID", required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        entry = _resolve_node_entry(args["node_type"])
        data = {
            "type": entry["type"],
            "output_types": entry.get("output_types", ["json"]),
            "actions": entry.get("actions", []),
        }
        return CommandResult(data=data, message=f"Outputs for node '{entry['type']}'.")


class NodeSettingsCommand(Command):
    name = "node:settings"
    description = "Inspect default settings and parameter definitions for a node"
    group = "nodes"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="node_type", description="Registered node type ID", required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        entry = _resolve_node_entry(args["node_type"])
        data = {
            "type": entry["type"],
            "defaults": entry.get("settings", {}),
            "parameters_schema": entry.get("parameters_schema", {}),
            "action_parameters": entry.get("action_parameters", {}),
        }
        return CommandResult(data=data, message=f"Settings for node '{entry['type']}'.")


NODE_CATALOG_COMMANDS: tuple[type[Command], ...] = (
    NodeListCommand,
    NodeSearchCommand,
    NodeShowCommand,
    NodeSchemaCommand,
    NodeInputsCommand,
    NodeOutputsCommand,
    NodeSettingsCommand,
)

__all__ = ["NODE_CATALOG_COMMANDS"]
