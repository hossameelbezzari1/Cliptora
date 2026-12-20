"""Command discovery and machine-readable capability introspection commands."""

from __future__ import annotations

from typing import Any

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


class ListCommandsCommand(Command):
    name = "list"
    description = "List all registered console commands grouped by namespace"
    group = "discovery"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY
    arguments = (
        ArgumentSpec(
            name="namespace",
            description="Optional command group or prefix filter (e.g. project, timeline, route)",
            required=False,
            default="",
        ),
    )
    output_schema = {
        "type": "object",
        "properties": {
            "count": {"type": "integer"},
            "groups": {"type": "object"},
        },
    }

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        flt = (args.get("namespace") or "").strip().lower()
        grouped: dict[str, list[dict[str, Any]]] = {}
        total = 0
        for group_name, commands in ctx.registry.groups().items():
            matched = []
            for cmd_cls in commands:
                if flt and flt not in cmd_cls.name.lower() and flt not in group_name.lower():
                    continue
                matched.append(
                    {
                        "name": cmd_cls.name,
                        "description": cmd_cls.description,
                        "auth": cmd_cls.auth.value,
                        "side_effect": cmd_cls.side_effect.value,
                    }
                )
            if matched:
                grouped[group_name] = matched
                total += len(matched)
        return CommandResult(
            data={"count": total, "groups": grouped},
            message=f"{total} command(s) available.",
        )

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        data = result.data or {}
        groups = data.get("groups", {})
        if not groups:
            io.info("No commands matched the filter.")
            return
        io.info("Application Console")
        io.info("Usage: python console <command> [arguments] [options]\n")
        for group_name, entries in groups.items():
            io.info(f"[{group_name}]")
            for entry in entries:
                io.info(f"  {entry['name']:<28} {entry['description']}")
            io.info("")


class CapabilitiesCommand(Command):
    name = "capabilities"
    description = "Export machine-readable command capability schemas for operators and AI agents"
    group = "discovery"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY
    options = (
        OptionSpec(
            name="group",
            description="Filter capabilities by command group",
            default="",
        ),
    )
    output_schema = {
        "type": "object",
        "properties": {
            "count": {"type": "integer"},
            "groups": {"type": "array", "items": {"type": "string"}},
            "commands": {"type": "array", "items": {"type": "object"}},
        },
    }

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        caps = ctx.registry.capabilities()
        group_filter = (args.get("group") or "").strip().lower()
        if group_filter:
            filtered = [c for c in caps["commands"] if c["group"].lower() == group_filter]
            caps = {
                "count": len(filtered),
                "groups": sorted({c["group"] for c in filtered}),
                "commands": filtered,
            }
        return CommandResult(
            data=caps,
            message=f"Discovered {caps['count']} command capability definitions.",
        )

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        data = result.data or {}
        rows = [
            [c["name"], c["group"], c["auth"], c["side_effect"], c["description"]]
            for c in data.get("commands", [])
        ]
        if not rows:
            io.info("No capabilities matched.")
            return
        io.table(["COMMAND", "GROUP", "AUTH", "SIDE EFFECT", "DESCRIPTION"], rows)
        io.info(f"\nTotal: {len(rows)} command(s). Pass --json for full input/output schemas.")


class DescribeCommand(Command):
    name = "command:describe"
    description = "Inspect the full typed input/output schema and metadata of a single command"
    group = "discovery"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY
    arguments = (
        ArgumentSpec(
            name="command_name",
            description="Registered command name (e.g. project:create)",
            required=True,
        ),
    )
    output_schema = {"type": "object"}

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        cmd_cls = ctx.registry.resolve(args["command_name"])
        return CommandResult(
            data=cmd_cls.describe(),
            message=f"Schema for '{cmd_cls.name}'.",
        )

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        data = result.data or {}
        io.info(f"Command:      {data.get('name')}")
        io.info(f"Description:  {data.get('description')}")
        io.info(f"Group:        {data.get('group')}")
        io.info(f"Auth:         {data.get('auth')}")
        io.info(f"Side Effect:  {data.get('side_effect')}")
        io.info(f"Confirmation: {data.get('requires_confirmation')}")
        if data.get("arguments"):
            io.info("\nArguments:")
            for arg in data["arguments"]:
                io.info(f"  - {arg['name']} ({arg['type']}, required={arg['required']}): {arg['description']}")
        if data.get("options"):
            io.info("\nOptions:")
            for opt in data["options"]:
                io.info(f"  - {opt['flag']} ({opt['type']}, required={opt['required']}): {opt['description']}")


DISCOVERY_COMMANDS: tuple[type[Command], ...] = (
    ListCommandsCommand,
    CapabilitiesCommand,
    DescribeCommand,
)

__all__ = [
    "CapabilitiesCommand",
    "DISCOVERY_COMMANDS",
    "DescribeCommand",
    "ListCommandsCommand",
]
