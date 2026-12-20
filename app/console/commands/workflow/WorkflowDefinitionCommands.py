"""Workflow definition lifecycle, validation, inspection, diff, import, and export commands."""

from __future__ import annotations

import json
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select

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
from app.models import Project, WorkflowDefinition, WorkflowVersion
from app.policies.Gate import Gate
from app.services.WorkflowService import (
    owned_definition,
    referenced_project_ids,
    snapshot,
    sync_definition_projects,
    view_definition,
)
from app.workflows.WorkflowFacade import Workflow
from app.workflows.engine.Catalog import NODE_TYPES
from app.workflows.engine.Validation import validate_workflow

_SECRET_KEYS = {
    "api_key",
    "apiKey",
    "api_token",
    "secret",
    "client_secret",
    "password",
    "access_token",
    "refresh_token",
    "bot_token",
}


def _strip_secrets(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _strip_secrets(v) for k, v in obj.items() if str(k) not in _SECRET_KEYS}
    if isinstance(obj, list):
        return [_strip_secrets(item) for item in obj]
    return obj


def _parse_nodes(row: WorkflowDefinition) -> list[dict[str, Any]]:
    try:
        parsed = json.loads(row.nodes_json or "[]")
        return parsed if isinstance(parsed, list) else []
    except (TypeError, ValueError):
        return []


def _trigger_types(nodes: list[dict[str, Any]]) -> list[str]:
    triggers = []
    for n in nodes:
        t = str(n.get("type") or "")
        if "trigger" in t:
            triggers.append(t)
    return sorted(set(triggers))


def _workflow_enabled(nodes: list[dict[str, Any]]) -> bool:
    for n in nodes:
        if "trigger" in str(n.get("type") or ""):
            cfg = n.get("settings") or {}
            if cfg.get("enabled") is False:
                return False
    return True


def _diff_node_lists(left: list[dict[str, Any]], right: list[dict[str, Any]]) -> dict[str, Any]:
    left_map = {str(n.get("id")): n for n in left if isinstance(n, dict)}
    right_map = {str(n.get("id")): n for n in right if isinstance(n, dict)}
    added = sorted(set(right_map) - set(left_map))
    removed = sorted(set(left_map) - set(right_map))
    modified = sorted(
        nid for nid in (set(left_map) & set(right_map)) if left_map[nid] != right_map[nid]
    )
    return {
        "added_nodes": added,
        "removed_nodes": removed,
        "modified_nodes": modified,
        "identical": not (added or removed or modified),
    }


class WorkflowListCommand(Command):
    name = "list"
    description = "List workflow definitions owned by the authorized user with rich filtering"
    group = "workflows"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    options = (
        OptionSpec(name="project", description="Filter by project ID", option_type=int, default=None),
        OptionSpec(name="status", description="Filter by status (enabled or disabled)", default="", choices=("", "enabled", "disabled")),
        OptionSpec(name="name", description="Filter by name substring", default=""),
        OptionSpec(name="trigger", description="Filter by trigger node type substring", default=""),
        OptionSpec(name="created-after", description="Filter created_at >= ISO date (YYYY-MM-DD)", default=""),
        OptionSpec(name="updated-after", description="Filter updated_at >= ISO date (YYYY-MM-DD)", default=""),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            stmt = select(WorkflowDefinition).where(WorkflowDefinition.user_id == user.id)
            if args["project"] is not None:
                stmt = stmt.where(WorkflowDefinition.project_id == int(args["project"]))
            rows = db.scalars(stmt.order_by(WorkflowDefinition.updated_at.desc(), WorkflowDefinition.id.desc())).all()

        name_flt = (args["name"] or "").strip().lower()
        trig_flt = (args["trigger"] or "").strip().lower()
        status_flt = (args["status"] or "").strip().lower()
        created_after = datetime.fromisoformat(args["created_after"]) if args["created_after"] else None
        updated_after = datetime.fromisoformat(args["updated_after"]) if args["updated_after"] else None

        items: list[dict[str, Any]] = []
        for row in rows:
            nodes = _parse_nodes(row)
            triggers = _trigger_types(nodes)
            enabled = _workflow_enabled(nodes)
            if name_flt and name_flt not in row.name.lower():
                continue
            if trig_flt and not any(trig_flt in t.lower() for t in triggers):
                continue
            if status_flt == "enabled" and not enabled:
                continue
            if status_flt == "disabled" and enabled:
                continue
            if created_after and row.created_at and row.created_at < created_after:
                continue
            if updated_after and row.updated_at and row.updated_at < updated_after:
                continue
            items.append(
                {
                    "id": row.id,
                    "project_id": row.project_id,
                    "name": row.name,
                    "version": row.current_version,
                    "node_count": len(nodes),
                    "triggers": triggers,
                    "enabled": enabled,
                    "created_at": row.created_at.isoformat() if row.created_at else None,
                    "updated_at": row.updated_at.isoformat() if row.updated_at else None,
                }
            )
        return CommandResult(data=items, message=f"Found {len(items)} workflow(s).")

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        items = result.data or []
        if not items:
            io.info("No workflows found.")
            return
        io.table(
            ["ID", "PROJECT", "NAME", "VER", "NODES", "STATUS", "TRIGGERS"],
            [
                [
                    w["id"],
                    w["project_id"],
                    w["name"],
                    w["version"],
                    w["node_count"],
                    "enabled" if w["enabled"] else "disabled",
                    ",".join(w["triggers"]) or "manual",
                ]
                for w in items
            ],
        )


class WorkflowShowCommand(Command):
    name = "show"
    description = "Show full workflow definition metadata and nodes"
    group = "workflows"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            data = wf.to_dict()
        return CommandResult(data=data, message=f"Workflow #{data['id']}: {data['name']} (v{data.get('current_version', 1)})")


class WorkflowCreateCommand(Command):
    name = "create"
    description = "Create a new workflow definition in an owned project"
    group = "workflows"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="project_id", description="Target project ID", arg_type=int, required=True),
        ArgumentSpec(name="name", description="Workflow name", required=True),
    )
    options = (
        OptionSpec(name="nodes", description="Optional JSON array of initial nodes", option_type=list, default=[]),
        OptionSpec(name="template", description="Optional preset template key (e.g. movie-recap)", default=""),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        project_id = int(args["project_id"])
        name = args["name"].strip()[:160]
        nodes = list(args["nodes"] or [])

        if args["template"]:
            from app.workflows.engine.Catalog import preset_templates

            match = next((t for t in preset_templates() if t["key"] == args["template"]), None)
            if match is None:
                raise ConsoleError(
                    f"Unknown preset template: {args['template']!r}",
                    code="not_found",
                    exit_code=ExitCode.NOT_FOUND,
                )
            nodes = deepcopy(match["nodes"])

        validated = validate_workflow(nodes, allow_empty=True)
        with ctx.db_session() as db:
            project = db.get(Project, project_id)
            if project is None:
                raise ConsoleError(f"Project {project_id} not found.", code="not_found", exit_code=ExitCode.NOT_FOUND)
            Gate.authorize(user, "update", project)

            if ctx.flags.dry_run:
                return CommandResult(
                    data={"project_id": project_id, "name": name, "node_count": len(validated)},
                    message=f"[dry-run] Would create workflow '{name}' in project #{project_id}.",
                    dry_run=True,
                )

            row = WorkflowDefinition(
                user_id=user.id,
                project_id=project_id,
                name=name,
                nodes_json=json.dumps(validated, ensure_ascii=False),
                current_version=1,
            )
            db.add(row)
            db.flush()
            sync_definition_projects(db, row, sorted({row.project_id} | referenced_project_ids(validated)))
            snapshot(db, row, action_label="Created workflow via CLI")
            db.commit()
            db.refresh(row)
            data = view_definition(row)
        return CommandResult(data=data, message=f"Created workflow #{data['id']}: {data['name']}")


class WorkflowUpdateCommand(Command):
    name = "update"
    description = "Update a workflow's name or replace its validated node graph"
    group = "workflows"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),)
    options = (
        OptionSpec(name="name", description="Updated workflow name", default=None),
        OptionSpec(name="nodes", description="Replacement JSON array of nodes", option_type=list, default=None),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            Gate.authorize(user, "update", wf.definition)
            new_name = args["name"].strip()[:160] if args["name"] is not None else wf.name
            new_nodes = validate_workflow(args["nodes"], allow_empty=True) if args["nodes"] is not None else wf.nodes
            if ctx.flags.dry_run:
                return CommandResult(
                    data={"id": wf.id, "name": new_name, "node_count": len(new_nodes)},
                    message=f"[dry-run] Would update workflow #{wf.id}.",
                    dry_run=True,
                )
            wf.definition.name = new_name
            data = wf.save_nodes(new_nodes, action_label="Updated workflow via CLI")
        return CommandResult(data=data, message=f"Updated workflow #{data['id']}: {data['name']}")


class WorkflowDuplicateCommand(Command):
    name = "duplicate"
    description = "Duplicate an existing workflow definition"
    group = "workflows"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (ArgumentSpec(name="workflow_id", description="Source workflow ID", arg_type=int, required=True),)
    options = (OptionSpec(name="name", description="Optional clone name", default=""),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            clone_name = (args["name"] or f"{wf.name} (copy)").strip()[:160]
            nodes = deepcopy(wf.nodes)
            if ctx.flags.dry_run:
                return CommandResult(
                    data={"source_id": wf.id, "name": clone_name, "node_count": len(nodes)},
                    message=f"[dry-run] Would duplicate workflow #{wf.id} -> '{clone_name}'.",
                    dry_run=True,
                )
            clone = WorkflowDefinition(
                user_id=user.id,
                project_id=wf.project_id,
                name=clone_name,
                nodes_json=json.dumps(nodes, ensure_ascii=False),
                current_version=1,
            )
            db.add(clone)
            db.flush()
            sync_definition_projects(db, clone, sorted({clone.project_id} | referenced_project_ids(nodes)))
            snapshot(db, clone, action_label=f"Duplicated from workflow #{wf.id}")
            db.commit()
            db.refresh(clone)
            data = view_definition(clone)
        return CommandResult(data=data, message=f"Duplicated workflow #{wf.id} -> #{data['id']}: {data['name']}")


class _WorkflowToggleCommand(Command):
    group = "workflows"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),)
    target_enabled: bool = True

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            nodes = deepcopy(wf.nodes)
            toggled = 0
            for node in nodes:
                if "trigger" in str(node.get("type") or ""):
                    cfg = dict(node.get("settings") or {})
                    cfg["enabled"] = self.target_enabled
                    node["settings"] = cfg
                    toggled += 1
            if ctx.flags.dry_run:
                return CommandResult(
                    data={"workflow_id": wf.id, "enabled": self.target_enabled, "triggers_updated": toggled},
                    message=f"[dry-run] Would {'enable' if self.target_enabled else 'disable'} {toggled} trigger(s) on workflow #{wf.id}.",
                    dry_run=True,
                )
            label = "Enabled workflow triggers via CLI" if self.target_enabled else "Disabled workflow triggers via CLI"
            wf.save_nodes(nodes, action_label=label)
        return CommandResult(
            data={"workflow_id": wf.id, "enabled": self.target_enabled, "triggers_updated": toggled},
            message=f"{'Enabled' if self.target_enabled else 'Disabled'} workflow #{wf.id} ({toggled} trigger(s) updated).",
        )


class WorkflowEnableCommand(_WorkflowToggleCommand):
    name = "enable"
    description = "Enable trigger nodes on a workflow definition"
    target_enabled = True


class WorkflowDisableCommand(_WorkflowToggleCommand):
    name = "disable"
    description = "Disable trigger nodes on a workflow definition"
    target_enabled = False


class WorkflowDeleteCommand(Command):
    name = "delete"
    description = "Permanently delete an owned workflow definition (destructive; requires confirmation)"
    group = "workflows"
    auth = AuthRequirement.USER
    side_effect = SideEffect.DESTRUCTIVE
    requires_confirmation = True
    arguments = (ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            row = wf.definition
            Gate.authorize(user, "delete", row)
            info = {"id": row.id, "name": row.name}
            if ctx.flags.dry_run:
                return CommandResult(
                    data=info,
                    message=f"[dry-run] Would delete workflow #{row.id}: {row.name}",
                    dry_run=True,
                )
            db.delete(row)
            db.commit()
        return CommandResult(data={"deleted": info["id"], "name": info["name"]}, message=f"Deleted workflow #{info['id']}.")


class WorkflowRestoreCommand(Command):
    name = "restore"
    description = "Restore a workflow definition to a previously recorded snapshot version"
    group = "workflows"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),
        ArgumentSpec(name="version", description="Snapshot version number to restore", arg_type=int, required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        target_ver = int(args["version"])
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            ver = db.scalar(
                select(WorkflowVersion).where(
                    WorkflowVersion.workflow_id == wf.id,
                    WorkflowVersion.version == target_ver,
                )
            )
            if ver is None:
                raise ConsoleError(
                    f"Version {target_ver} not found for workflow #{wf.id}.",
                    code="not_found",
                    exit_code=ExitCode.NOT_FOUND,
                )
            nodes = json.loads(ver.nodes_json or "[]")
            if ctx.flags.dry_run:
                return CommandResult(
                    data={"workflow_id": wf.id, "target_version": target_ver, "node_count": len(nodes)},
                    message=f"[dry-run] Would restore workflow #{wf.id} to version {target_ver}.",
                    dry_run=True,
                )
            wf.definition.name = ver.name
            data = wf.save_nodes(nodes, action_label=f"Restored version {target_ver} via CLI")
        return CommandResult(
            data=data,
            message=f"Restored workflow #{wf.id} from version {target_ver} (now v{data.get('current_version')}).",
        )


class WorkflowValidateCommand(Command):
    name = "validate"
    description = "Validate a workflow by ID or a local workflow JSON file against the Node Registry"
    group = "workflows"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="target", description="Workflow ID or path to workflow JSON file", required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        raw = str(args["target"]).strip()
        if raw.isdigit():
            user = ctx.require_user()
            with ctx.db_session() as db:
                wf = Workflow.find(int(raw), db=db, user=user)
                nodes = wf.nodes
                label = f"workflow #{wf.id}"
        else:
            path = Path(raw).expanduser().resolve()
            if not path.is_file():
                raise ConsoleError(f"Workflow file not found: {path}", code="not_found", exit_code=ExitCode.NOT_FOUND)
            payload = json.loads(path.read_text(encoding="utf-8"))
            nodes = payload.get("nodes", []) if isinstance(payload, dict) else payload
            label = path.name

        missing_types = sorted({str(n.get("type")) for n in nodes if isinstance(n, dict) and str(n.get("type")) not in NODE_TYPES})
        credential_refs = [
            {"node_id": n.get("id"), "credential_id": (n.get("settings") or {}).get("credential_id")}
            for n in nodes
            if isinstance(n, dict) and isinstance(n.get("settings"), dict) and n["settings"].get("credential_id") is not None
        ]
        try:
            validated = validate_workflow(nodes, allow_empty=False)
            return CommandResult(
                data={
                    "valid": True,
                    "target": label,
                    "node_count": len(validated),
                    "missing_node_types": missing_types,
                    "credential_references": credential_refs,
                },
                message=f"Workflow {label} is valid ({len(validated)} node(s)).",
            )
        except ValueError as exc:
            return CommandResult(
                data={
                    "valid": False,
                    "target": label,
                    "error": str(exc),
                    "missing_node_types": missing_types,
                    "credential_references": credential_refs,
                },
                message=f"Validation failed for {label}: {exc}",
                exit_code=ExitCode.VALIDATION_ERROR,
            )


class WorkflowInspectCommand(Command):
    name = "inspect"
    description = "Deeply inspect a workflow's topology, node types, triggers, and credential requirements"
    group = "workflows"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            nodes = wf.nodes
            versions_count = len(wf.versions())

        edges = [
            {"from": dep, "to": n["id"]}
            for n in nodes
            for dep in (n.get("depends_on") or [])
        ]
        creds = [
            {"node_id": n["id"], "node_type": n["type"], "credential_id": (n.get("settings") or {}).get("credential_id")}
            for n in nodes
            if isinstance(n.get("settings"), dict) and n["settings"].get("credential_id") is not None
        ]
        data = {
            "id": wf.id,
            "name": wf.name,
            "project_id": wf.project_id,
            "current_version": wf.definition.current_version,
            "versions_count": versions_count,
            "node_count": len(nodes),
            "edge_count": len(edges),
            "triggers": _trigger_types(nodes),
            "node_types": sorted({str(n.get("type")) for n in nodes}),
            "credentials": creds,
            "edges": edges,
        }
        return CommandResult(data=data, message=f"Inspected workflow #{wf.id}: {len(nodes)} node(s), {len(edges)} edge(s).")


class WorkflowCompareCommand(Command):
    name = "compare"
    description = "Compare two persisted workflows by ID"
    group = "workflows"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (
        ArgumentSpec(name="left_id", description="First workflow ID", arg_type=int, required=True),
        ArgumentSpec(name="right_id", description="Second workflow ID", arg_type=int, required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            left = Workflow.find(int(args["left_id"]), db=db, user=user)
            right = Workflow.find(int(args["right_id"]), db=db, user=user)
            diff = _diff_node_lists(left.nodes, right.nodes)
        data = {"left_id": left.id, "right_id": right.id, **diff}
        return CommandResult(
            data=data,
            message=f"Compared workflow #{left.id} vs #{right.id}: identical={diff['identical']}",
        )


class WorkflowImportCommand(Command):
    name = "import"
    description = "Import a workflow JSON snapshot into a project (supports --dry-run)"
    group = "workflows"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (ArgumentSpec(name="file_path", description="Path to workflow JSON file", required=True),)
    options = (
        OptionSpec(name="project", description="Target project ID", option_type=int, required=True),
        OptionSpec(name="name", description="Optional workflow name override", default=""),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        path = Path(args["file_path"]).expanduser().resolve()
        if not path.is_file():
            raise ConsoleError(f"File not found: {path}", code="not_found", exit_code=ExitCode.NOT_FOUND)
        payload = json.loads(path.read_text(encoding="utf-8"))
        nodes = payload.get("nodes", []) if isinstance(payload, dict) else payload
        wf_name = (args["name"] or (payload.get("name") if isinstance(payload, dict) else "") or path.stem).strip()[:160]
        validated = validate_workflow(nodes, allow_empty=True)
        project_id = int(args["project"])

        with ctx.db_session() as db:
            project = db.get(Project, project_id)
            if project is None:
                raise ConsoleError(f"Project {project_id} not found.", code="not_found", exit_code=ExitCode.NOT_FOUND)
            Gate.authorize(user, "update", project)
            if ctx.flags.dry_run:
                return CommandResult(
                    data={"project_id": project_id, "name": wf_name, "node_count": len(validated)},
                    message=f"[dry-run] Would import '{wf_name}' ({len(validated)} node(s)) into project #{project_id}.",
                    dry_run=True,
                )
            row = WorkflowDefinition(
                user_id=user.id,
                project_id=project_id,
                name=wf_name,
                nodes_json=json.dumps(validated, ensure_ascii=False),
                current_version=1,
            )
            db.add(row)
            db.flush()
            sync_definition_projects(db, row, sorted({row.project_id} | referenced_project_ids(validated)))
            snapshot(db, row, action_label=f"Imported from {path.name}")
            db.commit()
            db.refresh(row)
            data = view_definition(row)
        return CommandResult(data=data, message=f"Imported workflow #{data['id']}: {data['name']}")


class WorkflowExportCommand(Command):
    name = "export"
    description = "Export a workflow definition snapshot as sanitized JSON (never exports secrets)"
    group = "workflows"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_LOCAL
    arguments = (ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),)
    options = (OptionSpec(name="file", description="Optional output file path", default=""),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            exported = {
                "schema_version": 1,
                "name": wf.name,
                "version": wf.definition.current_version,
                "nodes": _strip_secrets(wf.nodes),
            }
        if args["file"] and not ctx.flags.dry_run:
            dst = Path(args["file"]).expanduser().resolve()
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(json.dumps(exported, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            return CommandResult(
                data={"workflow_id": wf.id, "file": str(dst), "node_count": len(exported["nodes"])},
                message=f"Exported workflow #{wf.id} -> {dst}",
            )
        return CommandResult(data=exported, message=f"Exported workflow #{wf.id} ({len(exported['nodes'])} node(s)).", dry_run=ctx.flags.dry_run)


class WorkflowDiffCommand(Command):
    name = "diff"
    description = "Compare two local workflow JSON files"
    group = "workflows"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY
    arguments = (
        ArgumentSpec(name="file_a", description="First workflow JSON file", required=True),
        ArgumentSpec(name="file_b", description="Second workflow JSON file", required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        pa = Path(args["file_a"]).expanduser().resolve()
        pb = Path(args["file_b"]).expanduser().resolve()
        for p in (pa, pb):
            if not p.is_file():
                raise ConsoleError(f"File not found: {p}", code="not_found", exit_code=ExitCode.NOT_FOUND)
        da = json.loads(pa.read_text(encoding="utf-8"))
        db_data = json.loads(pb.read_text(encoding="utf-8"))
        na = da.get("nodes", []) if isinstance(da, dict) else da
        nb = db_data.get("nodes", []) if isinstance(db_data, dict) else db_data
        diff = _diff_node_lists(na, nb)
        return CommandResult(
            data={"file_a": str(pa), "file_b": str(pb), **diff},
            message=f"Diff {pa.name} vs {pb.name}: identical={diff['identical']}",
        )


WORKFLOW_DEFINITION_COMMANDS: tuple[type[Command], ...] = (
    WorkflowListCommand,
    WorkflowShowCommand,
    WorkflowCreateCommand,
    WorkflowUpdateCommand,
    WorkflowDuplicateCommand,
    WorkflowEnableCommand,
    WorkflowDisableCommand,
    WorkflowDeleteCommand,
    WorkflowRestoreCommand,
    WorkflowValidateCommand,
    WorkflowInspectCommand,
    WorkflowCompareCommand,
    WorkflowImportCommand,
    WorkflowExportCommand,
    WorkflowDiffCommand,
)

__all__ = ["WORKFLOW_DEFINITION_COMMANDS"]
