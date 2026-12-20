"""Headless Workflow Graph Builder commands compatible with the React workflow editor.

All mutations preserve the exact persisted workflow graph structure, validate
through `validate_workflow()`, and snapshot version history via `Workflow.save_nodes()`.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from app.console.Command import (
    ArgumentSpec,
    AuthRequirement,
    Command,
    CommandContext,
    CommandResult,
    ConsoleError,
    ExitCode,
    OptionSpec,
    SideEffect,
)
from app.workflows.WorkflowFacade import Workflow
from app.workflows.engine.Catalog import NODE_TYPES


def _find_node(nodes: list[dict[str, Any]], node_id: str) -> dict[str, Any]:
    for node in nodes:
        if node.get("id") == node_id:
            return node
    raise ConsoleError(f"Node '{node_id}' not found in workflow.", code="not_found", exit_code=ExitCode.NOT_FOUND)


class NodeAddCommand(Command):
    name = "node:add"
    description = "Add a registered workflow node to a workflow graph"
    group = "builder"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),
        ArgumentSpec(name="node_id", description="Unique node ID (alphanumeric/underscore/dash)", required=True),
        ArgumentSpec(name="node_type", description="Registered node type ID (e.g. media.probe)", required=True),
    )
    options = (
        OptionSpec(name="after", description="Upstream node ID to depend on", multiple=True, default=[]),
        OptionSpec(name="settings", description="JSON object of node settings", option_type=dict, default={}),
        OptionSpec(name="when", description="Execution condition (default: always)", default="always"),
        OptionSpec(name="x", description="Optional canvas X coordinate", option_type=float, default=None),
        OptionSpec(name="y", description="Optional canvas Y coordinate", option_type=float, default=None),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        node_type = args["node_type"].strip()
        if node_type not in NODE_TYPES:
            raise ConsoleError(f"Unknown node type: {node_type!r}", code="validation_error", exit_code=ExitCode.VALIDATION_ERROR)

        merged_settings = deepcopy(NODE_TYPES[node_type].get("settings", {}))
        merged_settings.update(args["settings"] or {})
        new_node: dict[str, Any] = {
            "id": args["node_id"].strip(),
            "type": node_type,
            "depends_on": list(dict.fromkeys(args["after"] or [])),
            "when": args["when"] or "always",
            "retry_limit": 1,
            "cache": True,
            "settings": merged_settings,
        }
        if args["x"] is not None or args["y"] is not None:
            new_node["position"] = {"x": float(args["x"] or 0.0), "y": float(args["y"] or 0.0)}

        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            nodes = deepcopy(wf.nodes)
            nodes.append(new_node)
            if ctx.flags.dry_run:
                from app.workflows.engine.Validation import validate_workflow

                validate_workflow(nodes, allow_empty=True)
                return CommandResult(data=new_node, message=f"[dry-run] Would add node '{new_node['id']}'.", dry_run=True)
            saved = wf.save_nodes(nodes, action_label=f"Added node {new_node['id']}")
        return CommandResult(
            data={"node": new_node, "version": saved.get("current_version")},
            message=f"Added node '{new_node['id']}' ({node_type}) to workflow #{wf.id}.",
        )


class NodeConfigureCommand(Command):
    name = "node:configure"
    description = "Merge or update settings on an existing workflow node"
    group = "builder"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),
        ArgumentSpec(name="node_id", description="Node ID", required=True),
    )
    options = (
        OptionSpec(name="settings", description="JSON object of settings to merge", option_type=dict, required=True),
        OptionSpec(name="replace", description="Replace settings instead of merging", is_flag=True, default=False),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            nodes = deepcopy(wf.nodes)
            node = _find_node(nodes, args["node_id"])
            if args["replace"]:
                node["settings"] = dict(args["settings"])
            else:
                cfg = dict(node.get("settings") or {})
                cfg.update(args["settings"])
                node["settings"] = cfg
            if ctx.flags.dry_run:
                from app.workflows.engine.Validation import validate_workflow

                validate_workflow(nodes, allow_empty=True)
                return CommandResult(data=node, message=f"[dry-run] Would configure node '{node['id']}'.", dry_run=True)
            saved = wf.save_nodes(nodes, action_label=f"Configured node {node['id']}")
        return CommandResult(
            data={"node": node, "version": saved.get("current_version")},
            message=f"Updated settings for node '{node['id']}'.",
        )


class NodeRenameCommand(Command):
    name = "node:rename"
    description = "Rename a node ID and update all downstream dependency references"
    group = "builder"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),
        ArgumentSpec(name="node_id", description="Current node ID", required=True),
        ArgumentSpec(name="new_id", description="New node ID", required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        old_id = args["node_id"].strip()
        new_id = args["new_id"].strip()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            nodes = deepcopy(wf.nodes)
            target = _find_node(nodes, old_id)
            target["id"] = new_id
            for n in nodes:
                deps = n.get("depends_on") or []
                if old_id in deps:
                    n["depends_on"] = [new_id if d == old_id else d for d in deps]
            if ctx.flags.dry_run:
                from app.workflows.engine.Validation import validate_workflow

                validate_workflow(nodes, allow_empty=True)
                return CommandResult(data={"old_id": old_id, "new_id": new_id}, message=f"[dry-run] Would rename '{old_id}' -> '{new_id}'.", dry_run=True)
            saved = wf.save_nodes(nodes, action_label=f"Renamed node {old_id} to {new_id}")
        return CommandResult(
            data={"old_id": old_id, "new_id": new_id, "version": saved.get("current_version")},
            message=f"Renamed node '{old_id}' -> '{new_id}'.",
        )


class NodeDuplicateCommand(Command):
    name = "node:duplicate"
    description = "Duplicate a node within a workflow with a new node ID"
    group = "builder"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),
        ArgumentSpec(name="node_id", description="Source node ID", required=True),
        ArgumentSpec(name="new_id", description="Clone node ID", required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            nodes = deepcopy(wf.nodes)
            src = _find_node(nodes, args["node_id"])
            clone = deepcopy(src)
            clone["id"] = args["new_id"].strip()
            nodes.append(clone)
            if ctx.flags.dry_run:
                from app.workflows.engine.Validation import validate_workflow

                validate_workflow(nodes, allow_empty=True)
                return CommandResult(data=clone, message=f"[dry-run] Would duplicate '{src['id']}' -> '{clone['id']}'.", dry_run=True)
            saved = wf.save_nodes(nodes, action_label=f"Duplicated node {src['id']} to {clone['id']}")
        return CommandResult(data={"node": clone, "version": saved.get("current_version")}, message=f"Duplicated node '{src['id']}' -> '{clone['id']}'.")


class NodeReplaceCommand(Command):
    name = "node:replace"
    description = "Replace a node's registered type while preserving its ID and connections"
    group = "builder"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),
        ArgumentSpec(name="node_id", description="Node ID", required=True),
        ArgumentSpec(name="new_type", description="Replacement registered node type ID", required=True),
    )
    options = (OptionSpec(name="settings", description="Optional JSON settings override", option_type=dict, default={}),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        new_type = args["new_type"].strip()
        if new_type not in NODE_TYPES:
            raise ConsoleError(f"Unknown node type: {new_type!r}", code="validation_error", exit_code=ExitCode.VALIDATION_ERROR)
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            nodes = deepcopy(wf.nodes)
            node = _find_node(nodes, args["node_id"])
            node["type"] = new_type
            merged = deepcopy(NODE_TYPES[new_type].get("settings", {}))
            merged.update(args["settings"] or {})
            node["settings"] = merged
            if ctx.flags.dry_run:
                from app.workflows.engine.Validation import validate_workflow

                validate_workflow(nodes, allow_empty=True)
                return CommandResult(data=node, message=f"[dry-run] Would replace '{node['id']}' with '{new_type}'.", dry_run=True)
            saved = wf.save_nodes(nodes, action_label=f"Replaced node {node['id']} with {new_type}")
        return CommandResult(data={"node": node, "version": saved.get("current_version")}, message=f"Replaced node '{node['id']}' with '{new_type}'.")


class NodeRemoveCommand(Command):
    name = "node:remove"
    description = "Remove a node and detach references to it (destructive; requires confirmation)"
    group = "builder"
    auth = AuthRequirement.USER
    side_effect = SideEffect.DESTRUCTIVE
    requires_confirmation = True
    arguments = (
        ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),
        ArgumentSpec(name="node_id", description="Node ID to remove", required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        target_id = args["node_id"].strip()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            nodes = deepcopy(wf.nodes)
            _find_node(nodes, target_id)
            remaining = [n for n in nodes if n.get("id") != target_id]
            for n in remaining:
                n["depends_on"] = [d for d in (n.get("depends_on") or []) if d != target_id]
            if ctx.flags.dry_run:
                return CommandResult(data={"removed": target_id}, message=f"[dry-run] Would remove node '{target_id}'.", dry_run=True)
            saved = wf.save_nodes(remaining, action_label=f"Removed node {target_id}")
        return CommandResult(data={"removed": target_id, "version": saved.get("current_version")}, message=f"Removed node '{target_id}'.")


class NodeConnectCommand(Command):
    name = "node:connect"
    description = "Connect an upstream source node to a downstream target node (supports typed ports)"
    group = "builder"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),
        ArgumentSpec(name="source_id", description="Upstream node ID", required=True),
        ArgumentSpec(name="target_id", description="Downstream node ID", required=True),
    )
    options = (
        OptionSpec(name="port", description="Optional typed port role (main, model, memory, tool)", default="main"),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        src_id = args["source_id"].strip()
        dst_id = args["target_id"].strip()
        port = (args["port"] or "main").strip().lower()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            nodes = deepcopy(wf.nodes)
            _find_node(nodes, src_id)
            dst = _find_node(nodes, dst_id)
            deps = list(dst.get("depends_on") or [])
            if src_id not in deps:
                deps.append(src_id)
            dst["depends_on"] = deps
            if port != "main":
                conns = dict(dst.get("connections") or {})
                role_list = list(conns.get(port) or [])
                if src_id not in role_list:
                    role_list.append(src_id)
                conns[port] = role_list
                dst["connections"] = conns
            if ctx.flags.dry_run:
                from app.workflows.engine.Validation import validate_workflow

                validate_workflow(nodes, allow_empty=True)
                return CommandResult(data={"from": src_id, "to": dst_id, "port": port}, message=f"[dry-run] Would connect {src_id} -> {dst_id}.", dry_run=True)
            saved = wf.save_nodes(nodes, action_label=f"Connected {src_id} -> {dst_id}")
        return CommandResult(
            data={"from": src_id, "to": dst_id, "port": port, "version": saved.get("current_version")},
            message=f"Connected '{src_id}' -> '{dst_id}' (port={port}).",
        )


class NodeDisconnectCommand(Command):
    name = "node:disconnect"
    description = "Disconnect an upstream source node from a downstream target node"
    group = "builder"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),
        ArgumentSpec(name="source_id", description="Upstream node ID", required=True),
        ArgumentSpec(name="target_id", description="Downstream node ID", required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        src_id = args["source_id"].strip()
        dst_id = args["target_id"].strip()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            nodes = deepcopy(wf.nodes)
            dst = _find_node(nodes, dst_id)
            dst["depends_on"] = [d for d in (dst.get("depends_on") or []) if d != src_id]
            if isinstance(dst.get("connections"), dict):
                for role, items in list(dst["connections"].items()):
                    if isinstance(items, list):
                        dst["connections"][role] = [x for x in items if x != src_id]
            if ctx.flags.dry_run:
                return CommandResult(data={"from": src_id, "to": dst_id}, message=f"[dry-run] Would disconnect {src_id} -> {dst_id}.", dry_run=True)
            saved = wf.save_nodes(nodes, action_label=f"Disconnected {src_id} -> {dst_id}")
        return CommandResult(
            data={"from": src_id, "to": dst_id, "version": saved.get("current_version")},
            message=f"Disconnected '{src_id}' -> '{dst_id}'.",
        )


class NodeMoveCommand(Command):
    name = "node:move"
    description = "Update a node's visual canvas X/Y position"
    group = "builder"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),
        ArgumentSpec(name="node_id", description="Node ID", required=True),
    )
    options = (
        OptionSpec(name="x", description="Canvas X coordinate", option_type=float, required=True),
        OptionSpec(name="y", description="Canvas Y coordinate", option_type=float, required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            nodes = deepcopy(wf.nodes)
            node = _find_node(nodes, args["node_id"])
            node["position"] = {"x": float(args["x"]), "y": float(args["y"])}
            if ctx.flags.dry_run:
                return CommandResult(data={"node_id": node["id"], "position": node["position"]}, message=f"[dry-run] Would move node '{node['id']}'.", dry_run=True)
            saved = wf.save_nodes(nodes, action_label=f"Moved node {node['id']}")
        return CommandResult(
            data={"node_id": node["id"], "position": node["position"], "version": saved.get("current_version")},
            message=f"Moved node '{node['id']}' to ({node['position']['x']}, {node['position']['y']}).",
        )


class _NodeToggleCommand(Command):
    group = "builder"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),
        ArgumentSpec(name="node_id", description="Node ID", required=True),
    )
    enable_node: bool = True

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            nodes = deepcopy(wf.nodes)
            node = _find_node(nodes, args["node_id"])
            node["disabled"] = not self.enable_node
            if ctx.flags.dry_run:
                return CommandResult(data={"node_id": node["id"], "disabled": node["disabled"]}, message=f"[dry-run] Would toggle node '{node['id']}'.", dry_run=True)
            saved = wf.save_nodes(nodes, action_label=f"{'Enabled' if self.enable_node else 'Disabled'} node {node['id']}")
        return CommandResult(
            data={"node_id": node["id"], "disabled": node["disabled"], "version": saved.get("current_version")},
            message=f"{'Enabled' if self.enable_node else 'Disabled'} node '{node['id']}'.",
        )


class NodeEnableCommand(_NodeToggleCommand):
    name = "node:enable"
    description = "Enable a disabled node in a workflow"
    enable_node = True


class NodeDisableCommand(_NodeToggleCommand):
    name = "node:disable"
    description = "Disable a node in a workflow without removing it"
    enable_node = False


class NodePinCommand(Command):
    name = "node:pin"
    description = "Pin deterministic JSON output data on a node for testing/replay"
    group = "builder"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),
        ArgumentSpec(name="node_id", description="Node ID", required=True),
    )
    options = (
        OptionSpec(name="data", description="JSON object to pin as node output", option_type=dict, required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            nodes = deepcopy(wf.nodes)
            node = _find_node(nodes, args["node_id"])
            cfg = dict(node.get("settings") or {})
            cfg["__pinned_output"] = args["data"]
            node["settings"] = cfg
            if ctx.flags.dry_run:
                return CommandResult(data={"node_id": node["id"], "pinned": True}, message=f"[dry-run] Would pin data on '{node['id']}'.", dry_run=True)
            saved = wf.save_nodes(nodes, action_label=f"Pinned output on {node['id']}")
        return CommandResult(
            data={"node_id": node["id"], "pinned": True, "version": saved.get("current_version")},
            message=f"Pinned output data on node '{node['id']}'.",
        )


class NodeUnpinCommand(Command):
    name = "node:unpin"
    description = "Remove pinned output data from a workflow node"
    group = "builder"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),
        ArgumentSpec(name="node_id", description="Node ID", required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            nodes = deepcopy(wf.nodes)
            node = _find_node(nodes, args["node_id"])
            cfg = dict(node.get("settings") or {})
            cfg.pop("__pinned_output", None)
            node["settings"] = cfg
            if ctx.flags.dry_run:
                return CommandResult(data={"node_id": node["id"], "pinned": False}, message=f"[dry-run] Would unpin '{node['id']}'.", dry_run=True)
            saved = wf.save_nodes(nodes, action_label=f"Unpinned output on {node['id']}")
        return CommandResult(
            data={"node_id": node["id"], "pinned": False, "version": saved.get("current_version")},
            message=f"Unpinned node '{node['id']}'.",
        )


class NodeConditionCommand(Command):
    name = "node:condition"
    description = "Set the execution routing condition (`when`) on a workflow node"
    group = "builder"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),
        ArgumentSpec(name="node_id", description="Node ID", required=True),
        ArgumentSpec(
            name="when",
            description="Condition identifier",
            required=True,
            choices=(
                "always",
                "has_video",
                "has_transcript",
                "ai_enabled",
                "condition_true",
                "condition_false",
                "input_ready",
                "telegram_active",
                "route_0",
                "route_1",
                "route_2",
                "route_3",
                "route_4",
                "route_fallback",
            ),
        ),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            nodes = deepcopy(wf.nodes)
            node = _find_node(nodes, args["node_id"])
            node["when"] = args["when"]
            if ctx.flags.dry_run:
                return CommandResult(data={"node_id": node["id"], "when": node["when"]}, message=f"[dry-run] Would set condition on '{node['id']}'.", dry_run=True)
            saved = wf.save_nodes(nodes, action_label=f"Updated condition on {node['id']}")
        return CommandResult(
            data={"node_id": node["id"], "when": node["when"], "version": saved.get("current_version")},
            message=f"Set condition '{node['when']}' on node '{node['id']}'.",
        )


NODE_BUILDER_COMMANDS: tuple[type[Command], ...] = (
    NodeAddCommand,
    NodeConfigureCommand,
    NodeRenameCommand,
    NodeDuplicateCommand,
    NodeReplaceCommand,
    NodeRemoveCommand,
    NodeConnectCommand,
    NodeDisconnectCommand,
    NodeMoveCommand,
    NodeEnableCommand,
    NodeDisableCommand,
    NodePinCommand,
    NodeUnpinCommand,
    NodeConditionCommand,
)

__all__ = ["NODE_BUILDER_COMMANDS"]
