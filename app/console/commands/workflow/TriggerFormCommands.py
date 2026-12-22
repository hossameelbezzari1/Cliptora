"""Trigger management and Form trigger schema/validation/submission commands."""

from __future__ import annotations

import json
from copy import deepcopy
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
from app.console.commands.workflow.NodeExecutionCommands import _load_json_or_file, _sanitize
from app.models import WorkflowDefinition, WorkflowFormDraft, WorkflowRun
from app.services.WorkflowFormOptions import validate_run_form
from app.workflows.WorkflowFacade import ExecutionOptions, Workflow
from app.workflows.nodes.FormTrigger import FORM_TYPE, validate_submission


def _workflow_triggers(row: WorkflowDefinition) -> list[dict[str, Any]]:
    try:
        nodes = json.loads(row.nodes_json or "[]")
    except (TypeError, ValueError):
        return []
    out = []
    for n in nodes:
        if not isinstance(n, dict):
            continue
        ntype = str(n.get("type") or "")
        if "trigger" in ntype:
            cfg = n.get("settings") or {}
            out.append(
                {
                    "workflow_id": row.id,
                    "workflow_name": row.name,
                    "node_id": n.get("id"),
                    "type": ntype,
                    "enabled": cfg.get("enabled", True) is not False,
                    "settings": _sanitize(cfg),
                }
            )
    return out


class TriggerListCommand(Command):
    name = "trigger:list"
    description = "List all triggers configured across owned workflows"
    group = "triggers"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    options = (OptionSpec(name="workflow", description="Optional workflow ID filter", option_type=int, default=None),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            stmt = select(WorkflowDefinition).where(WorkflowDefinition.user_id == user.id)
            if args["workflow"] is not None:
                stmt = stmt.where(WorkflowDefinition.id == int(args["workflow"]))
            rows = db.scalars(stmt.order_by(WorkflowDefinition.id.desc())).all()
        items = [t for row in rows for t in _workflow_triggers(row)]
        return CommandResult(data=items, message=f"Found {len(items)} trigger(s).")

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        items = result.data or []
        if not items:
            io.info("No triggers found.")
            return
        io.table(
            ["WORKFLOW", "NODE", "TYPE", "ENABLED"],
            [[t["workflow_id"], t["node_id"], t["type"], "YES" if t["enabled"] else "NO"] for t in items],
        )


class TriggerShowCommand(Command):
    name = "trigger:show"
    description = "Show configuration of trigger node(s) on a workflow"
    group = "triggers"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            triggers = _workflow_triggers(wf.definition)
        return CommandResult(data=triggers, message=f"Workflow #{wf.id} has {len(triggers)} trigger(s).")


class _TriggerToggleCommand(Command):
    group = "triggers"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),
        ArgumentSpec(name="node_id", description="Optional trigger node ID (defaults to all triggers)", required=False, default=""),
    )
    target_enabled: bool = True

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        node_flt = (args["node_id"] or "").strip()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            nodes = deepcopy(wf.nodes)
            updated = []
            for n in nodes:
                if "trigger" not in str(n.get("type") or ""):
                    continue
                if node_flt and n.get("id") != node_flt:
                    continue
                cfg = dict(n.get("settings") or {})
                cfg["enabled"] = self.target_enabled
                n["settings"] = cfg
                updated.append(n.get("id"))
            if not updated:
                raise ConsoleError("No matching trigger node found.", code="not_found", exit_code=ExitCode.NOT_FOUND)
            if ctx.flags.dry_run:
                return CommandResult(
                    data={"workflow_id": wf.id, "updated_nodes": updated, "enabled": self.target_enabled},
                    message=f"[dry-run] Would update {len(updated)} trigger(s).",
                    dry_run=True,
                )
            wf.save_nodes(nodes, action_label=f"{'Enabled' if self.target_enabled else 'Disabled'} triggers via CLI")
        return CommandResult(
            data={"workflow_id": wf.id, "updated_nodes": updated, "enabled": self.target_enabled},
            message=f"{'Enabled' if self.target_enabled else 'Disabled'} {len(updated)} trigger(s) on workflow #{wf.id}.",
        )


class TriggerEnableCommand(_TriggerToggleCommand):
    name = "trigger:enable"
    description = "Enable trigger node(s) on a workflow"
    target_enabled = True


class TriggerDisableCommand(_TriggerToggleCommand):
    name = "trigger:disable"
    description = "Disable trigger node(s) on a workflow"
    target_enabled = False


class TriggerTestCommand(Command):
    name = "trigger:test"
    description = "Dry-run or test-trigger a workflow with optional JSON payload"
    group = "triggers"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_EXTERNAL
    arguments = (ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),)
    options = (OptionSpec(name="payload", description="JSON object or file path of test payload", default=""),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        payload = _load_json_or_file(args["payload"])
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            result = wf.run(options=ExecutionOptions(dry_run=ctx.flags.dry_run, inputs=payload))
        return CommandResult(
            data=_sanitize(result),
            message=f"Trigger test completed for workflow #{wf.id}.",
            dry_run=ctx.flags.dry_run,
        )


class TriggerStatusCommand(Command):
    name = "trigger:status"
    description = "Show active trigger state and last run summary for a workflow"
    group = "triggers"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            triggers = _workflow_triggers(wf.definition)
            last_run = db.scalar(
                select(WorkflowRun)
                .where(WorkflowRun.workflow_id == wf.id, WorkflowRun.user_id == user.id)
                .order_by(WorkflowRun.id.desc())
                .limit(1)
            )
            data = {
                "workflow_id": wf.id,
                "triggers": triggers,
                "last_run": (
                    {"id": last_run.id, "state": last_run.state, "created_at": last_run.created_at.isoformat()}
                    if last_run is not None
                    else None
                ),
            }
        return CommandResult(data=data, message=f"Trigger status for workflow #{wf.id}.")


class TriggerLogsCommand(Command):
    name = "trigger:logs"
    description = "List recent triggered runs for a workflow"
    group = "triggers"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),)
    options = (OptionSpec(name="limit", description="Maximum entries", option_type=int, default=20),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            runs = db.scalars(
                select(WorkflowRun)
                .where(WorkflowRun.workflow_id == wf.id, WorkflowRun.user_id == user.id)
                .order_by(WorkflowRun.id.desc())
                .limit(max(1, int(args["limit"])))
            ).all()
            entries = [
                {
                    "run_id": r.id,
                    "state": r.state,
                    "mode": r.execution_mode,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in runs
            ]
        return CommandResult(data=entries, message=f"Found {len(entries)} trigger execution log(s).")


def _find_form_node(wf: Workflow) -> dict[str, Any]:
    node = next((n for n in wf.nodes if isinstance(n, dict) and n.get("type") == FORM_TYPE), None)
    if node is None:
        raise ConsoleError(
            f"Workflow #{wf.id} does not contain a '{FORM_TYPE}' node.",
            code="not_found",
            exit_code=ExitCode.NOT_FOUND,
        )
    return node


class FormSchemaCommand(Command):
    name = "form:schema"
    description = "Inspect the FormTrigger field schema of a workflow (same schema as the web form)"
    group = "forms"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            node = _find_form_node(wf)
            cfg = node.get("settings") or {}
            data = {
                "workflow_id": wf.id,
                "node_id": node.get("id"),
                "title": cfg.get("title") or wf.name,
                "description": cfg.get("description") or "",
                "fields": cfg.get("fields") or [],
            }
        return CommandResult(data=data, message=f"Form schema for workflow #{wf.id} ({len(data['fields'])} field(s)).")


class FormValidateCommand(Command):
    name = "form:validate"
    description = "Validate form submission values against the workflow's FormTrigger schema"
    group = "forms"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),)
    options = (OptionSpec(name="values", description="JSON object or file path of form values", required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        values = _load_json_or_file(args["values"])
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            node = _find_form_node(wf)
            fields = deepcopy((node.get("settings") or {}).get("fields") or [])
            validated = validate_run_form(
                fields, values, db, user.id, project_id=wf.definition.project_id
            )
        return CommandResult(data={"valid": True, "values": validated}, message="Form submission is valid.")


class FormSubmitCommand(Command):
    name = "form:submit"
    description = "Validate and submit form values to execute a FormTrigger workflow"
    group = "forms"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_EXTERNAL
    arguments = (ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),)
    options = (OptionSpec(name="values", description="JSON object or file path of form values", required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        values = _load_json_or_file(args["values"])
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            wf_id = wf.id
            node = _find_form_node(wf)
            fields = deepcopy((node.get("settings") or {}).get("fields") or [])
            validated = validate_run_form(
                fields, values, db, user.id, project_id=wf.definition.project_id
            )
            result = wf.run(options=ExecutionOptions(dry_run=ctx.flags.dry_run, inputs=validated))
        return CommandResult(
            data=_sanitize(result),
            message=f"Submitted form for workflow #{wf_id}.",
            dry_run=ctx.flags.dry_run,
        )


class FormSubmissionsCommand(Command):
    name = "form:submissions"
    description = "List recent form drafts and executions for a workflow"
    group = "forms"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            drafts = db.scalars(
                select(WorkflowFormDraft).where(
                    WorkflowFormDraft.workflow_id == wf.id,
                    WorkflowFormDraft.user_id == user.id,
                )
            ).all()
            items = [
                {
                    "id": d.id,
                    "workflow_id": d.workflow_id,
                    "updated_at": d.updated_at.isoformat() if d.updated_at else None,
                }
                for d in drafts
            ]
        return CommandResult(data=items, message=f"Found {len(items)} saved form draft/submission record(s).")


TRIGGER_FORM_COMMANDS: tuple[type[Command], ...] = (
    TriggerListCommand,
    TriggerShowCommand,
    TriggerEnableCommand,
    TriggerDisableCommand,
    TriggerTestCommand,
    TriggerStatusCommand,
    TriggerLogsCommand,
    FormSchemaCommand,
    FormValidateCommand,
    FormSubmitCommand,
    FormSubmissionsCommand,
)

__all__ = ["TRIGGER_FORM_COMMANDS"]
