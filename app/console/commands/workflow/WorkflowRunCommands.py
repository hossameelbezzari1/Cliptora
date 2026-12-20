"""Workflow execution, live monitoring (--watch / --events=ndjson), and run lifecycle commands."""

from __future__ import annotations

import json
import time
from typing import Any

from sqlalchemy import select

from app.console.Command import (
    ArgumentSpec,
    AuthRequirement,
    Command,
    CommandContext,
    CommandResult,
    ConsoleIO,
    ExitCode,
    OptionSpec,
    SideEffect,
)
from app.console.Events import (
    EventStreamEmitter,
    RunProgressObserver,
    TerminalProgressRenderer,
    classify_error,
)
from app.console.commands.workflow.NodeExecutionCommands import _load_json_or_file, _owned_run, _sanitize
from app.models import WorkflowRun
from app.policies.Gate import Gate
from app.services.WorkflowService import view_run
from app.workflows.WorkflowFacade import ExecutionOptions, Workflow
from app.workflows.storage.WorkflowArtifactStore import WorkflowNodeArtifact


class WorkflowRunCommand(Command):
    name = "run"
    description = "Execute a workflow definition (supports --dry-run, --queue, --watch, and --events=ndjson)"
    group = "runs"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_EXTERNAL
    supports_progress = True
    execution_modes = ("sync", "queue", "watch", "ndjson")
    arguments = (ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),)
    options = (
        OptionSpec(name="input", description="JSON object or file path of runtime inputs", default=""),
        OptionSpec(name="no-cache", description="Disable node output caching for this run", is_flag=True, default=False),
        OptionSpec(name="queue", description="Queue the run without blocking for completion", is_flag=True, default=False),
        OptionSpec(name="watch", description="Render live terminal progress bars while running", is_flag=True, default=False),
        OptionSpec(name="source-id", description="Optional WorkflowSource ID", option_type=int, default=None),
        OptionSpec(name="mode", description="Execution mode", default="fresh", choices=("fresh", "resume", "retry_failed", "from_node", "step")),
        OptionSpec(name="parent-run", description="Parent run ID for resume/retry_failed/from_node", option_type=int, default=None),
        OptionSpec(name="target-node", description="Target node ID for from_node/step modes", default=None),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        inputs = _load_json_or_file(args["input"])
        synchronous = not bool(args["queue"])
        opts = ExecutionOptions(
            use_cache=not bool(args["no_cache"]),
            debug=ctx.flags.debug,
            dry_run=ctx.flags.dry_run,
            mode=args["mode"],
            source_id=args["source_id"],
            parent_run_id=args["parent_run"],
            target_node_id=args["target_node"],
            inputs=inputs,
            synchronous=synchronous,
        )
        started = time.monotonic()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            wf_nodes = wf.nodes
            wf_name = wf.name
            result = wf.run(options=opts)

        state = str(result.get("state") or ("dry_run" if ctx.flags.dry_run else "unknown"))
        run_id = result.get("id")
        results_summary = result.get("results") if isinstance(result.get("results"), dict) else {}

        if ctx.flags.events_mode == "ndjson":
            emitter = EventStreamEmitter(ctx.io.stdout)
            observer = RunProgressObserver(run_id=run_id, workflow_id=wf.id)
            for ev in observer.observe(
                run_state=state,
                global_progress=result.get("progress"),
                current_node=result.get("current_node"),
                results_summary=results_summary,
                error_text=result.get("error"),
            ):
                emitter.emit(ev)
        elif args["watch"] and not ctx.flags.quiet and not ctx.flags.dry_run:
            snapshot = TerminalProgressRenderer.format_snapshot(
                workflow_label=f"Workflow #{wf.id}: {wf_name}",
                run_id=run_id,
                run_state=state,
                global_progress=result.get("progress"),
                nodes=wf_nodes,
                results_summary=results_summary,
                elapsed_seconds=round(time.monotonic() - started, 1),
            )
            print(snapshot, file=ctx.io.stderr if ctx.flags.json_mode else ctx.io.stdout, flush=True)

        sanitized = _sanitize(result)
        if not synchronous and not ctx.flags.dry_run:
            sanitized["queued"] = True
            return CommandResult(
                data=sanitized,
                message=f"Workflow #{wf.id} queued as run #{run_id} (state='queued').",
                exit_code=ExitCode.OK,
            )

        exit_code = ExitCode.ERROR if state == "failed" else ExitCode.OK
        return CommandResult(
            data=sanitized,
            message=f"Workflow #{wf.id} run finished with state='{state}'.",
            exit_code=exit_code,
            dry_run=ctx.flags.dry_run,
        )


class RunListCommand(Command):
    name = "run:list"
    description = "List workflow execution runs owned by the authorized user"
    group = "runs"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    options = (
        OptionSpec(name="workflow", description="Filter by workflow ID", option_type=int, default=None),
        OptionSpec(name="state", description="Filter by state (queued, running, completed, failed, cancelled)", default=""),
        OptionSpec(name="limit", description="Maximum runs to return", option_type=int, default=25),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            stmt = select(WorkflowRun).where(WorkflowRun.user_id == user.id)
            if args["workflow"] is not None:
                stmt = stmt.where(WorkflowRun.workflow_id == int(args["workflow"]))
            if args["state"]:
                stmt = stmt.where(WorkflowRun.state == args["state"].strip().lower())
            rows = db.scalars(stmt.order_by(WorkflowRun.id.desc()).limit(max(1, int(args["limit"])))).all()
            items = [
                {
                    "id": r.id,
                    "workflow_id": r.workflow_id,
                    "project_id": r.project_id,
                    "state": r.state,
                    "progress": r.progress,
                    "mode": r.execution_mode,
                    "error": r.error,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                    "finished_at": r.finished_at.isoformat() if r.finished_at else None,
                }
                for r in rows
            ]
        return CommandResult(data=items, message=f"Found {len(items)} run(s).")

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        items = result.data or []
        if not items:
            io.info("No workflow runs found.")
            return
        io.table(
            ["RUN ID", "WORKFLOW", "STATE", "PROGRESS", "MODE", "CREATED"],
            [[r["id"], r["workflow_id"], r["state"], f"{r['progress']}%", r["mode"], r["created_at"] or ""] for r in items],
        )


class RunShowCommand(Command):
    name = "run:show"
    description = "Show full details of a workflow run"
    group = "runs"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="run_id", description="Workflow run ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            row = _owned_run(db, user, int(args["run_id"]))
            data = _sanitize(view_run(row))
        return CommandResult(data=data, message=f"Run #{row.id}: state={row.state}, progress={row.progress}%")


class RunStatusCommand(Command):
    name = "run:status"
    description = "Show concise execution status and current node for a workflow run"
    group = "runs"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="run_id", description="Workflow run ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            row = _owned_run(db, user, int(args["run_id"]))
            data = {
                "id": row.id,
                "workflow_id": row.workflow_id,
                "state": row.state,
                "progress": row.progress,
                "current_node": row.current_node,
                "error": row.error,
                "created_at": row.created_at.isoformat() if row.created_at else None,
                "finished_at": row.finished_at.isoformat() if row.finished_at else None,
            }
        return CommandResult(data=data, message=f"Run #{row.id}: {row.state} ({row.progress}%)")


class RunCancelCommand(Command):
    name = "run:cancel"
    description = "Explicitly request cancellation of an active workflow run"
    group = "runs"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (ArgumentSpec(name="run_id", description="Workflow run ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            row = _owned_run(db, user, int(args["run_id"]))
            Gate.authorize(user, "update", row)
            if row.state in ("completed", "failed", "cancelled"):
                return CommandResult(
                    data={"id": row.id, "state": row.state, "cancelled": False},
                    message=f"Run #{row.id} is already in terminal state '{row.state}'.",
                )
            if ctx.flags.dry_run:
                return CommandResult(
                    data={"id": row.id, "state": row.state},
                    message=f"[dry-run] Would request cancellation of run #{row.id}.",
                    dry_run=True,
                )
            row.state = "cancelling"
            db.commit()
            return CommandResult(
                data={"id": row.id, "state": row.state, "cancelled": True},
                message=f"Cancellation requested for run #{row.id}.",
            )


class RunRetryCommand(Command):
    name = "run:retry"
    description = "Retry failed nodes from a previous workflow run using verified artifact recovery"
    group = "runs"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_EXTERNAL
    arguments = (ArgumentSpec(name="run_id", description="Parent workflow run ID", arg_type=int, required=True),)
    options = (
        OptionSpec(name="mode", description="Recovery mode (retry_failed or resume)", default="retry_failed", choices=("retry_failed", "resume")),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            parent = _owned_run(db, user, int(args["run_id"]))
            wf = Workflow.find(parent.workflow_id, db=db, user=user)
            opts = ExecutionOptions(
                mode=args["mode"],
                parent_run_id=parent.id,
                source_id=parent.source_id,
                dry_run=ctx.flags.dry_run,
            )
            result = wf.run(options=opts)
        return CommandResult(
            data=_sanitize(result),
            message=f"Retried run #{parent.id} in mode={args['mode']}.",
            dry_run=ctx.flags.dry_run,
        )


class RunLogsCommand(Command):
    name = "run:logs"
    description = "Inspect node execution records and status timeline for a workflow run"
    group = "runs"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="run_id", description="Workflow run ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            row = _owned_run(db, user, int(args["run_id"]))
            artifacts = db.scalars(
                select(WorkflowNodeArtifact)
                .where(WorkflowNodeArtifact.run_id == row.id)
                .order_by(WorkflowNodeArtifact.created_at.asc())
            ).all()
            entries = [
                {
                    "node_id": a.node_id,
                    "node_type": a.node_type,
                    "sha256": a.payload_sha256,
                    "created_at": a.created_at.isoformat() if a.created_at else None,
                }
                for a in artifacts
            ]
        return CommandResult(
            data={"run_id": row.id, "state": row.state, "error": row.error, "entries": entries},
            message=f"Run #{row.id}: {len(entries)} recorded node execution(s).",
        )


class RunWatchCommand(Command):
    name = "run:watch"
    description = "Monitor a workflow run live with terminal progress bars or --events=ndjson (detaching never cancels the run)"
    group = "runs"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    supports_progress = True
    execution_modes = ("watch", "ndjson")
    arguments = (ArgumentSpec(name="run_id", description="Workflow run ID", arg_type=int, required=True),)
    options = (
        OptionSpec(name="interval", description="Poll interval in seconds", option_type=float, default=1.0),
        OptionSpec(name="timeout", description="Maximum watch duration in seconds", option_type=float, default=60.0),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        run_id = int(args["run_id"])
        interval = max(0.1, float(args["interval"]))
        deadline = time.monotonic() + max(0.2, float(args["timeout"]))
        ndjson = ctx.flags.events_mode == "ndjson"
        emitter = EventStreamEmitter(ctx.io.stdout) if ndjson else None
        observer = RunProgressObserver(run_id=run_id)
        started_clock = time.monotonic()
        last_rendered = ""
        snapshot_data: dict[str, Any] = {"id": run_id, "state": "unknown"}

        try:
            while True:
                with ctx.db_session() as db:
                    row = _owned_run(db, user, run_id)
                    nodes = json.loads(row.workflow_json or "[]")
                    results = json.loads(row.results_json or "{}")
                    snapshot_data = {
                        "id": row.id,
                        "workflow_id": row.workflow_id,
                        "state": row.state,
                        "progress": row.progress,
                        "current_node": row.current_node,
                        "error": row.error,
                    }

                events = observer.observe(
                    run_state=snapshot_data["state"],
                    global_progress=snapshot_data["progress"],
                    current_node=snapshot_data["current_node"],
                    results_summary=results,
                    error_text=snapshot_data["error"],
                )
                if emitter is not None:
                    for ev in events:
                        emitter.emit(ev)
                elif not ctx.flags.json_mode and not ctx.flags.quiet:
                    rendered = TerminalProgressRenderer.format_snapshot(
                        workflow_label=f"Workflow #{snapshot_data['workflow_id']}",
                        run_id=run_id,
                        run_state=snapshot_data["state"],
                        global_progress=snapshot_data["progress"],
                        nodes=nodes,
                        results_summary=results,
                        elapsed_seconds=round(time.monotonic() - started_clock, 1),
                    )
                    if rendered != last_rendered:
                        print(rendered + "\n", file=ctx.io.stdout, flush=True)
                        last_rendered = rendered

                if snapshot_data["state"] in ("completed", "failed", "cancelled") or time.monotonic() >= deadline:
                    return CommandResult(
                        data=snapshot_data,
                        message=f"Run #{run_id}: {snapshot_data['state']} ({snapshot_data['progress']}%)",
                        exit_code=ExitCode.ERROR if snapshot_data["state"] == "failed" else ExitCode.OK,
                    )
                time.sleep(interval)
        except KeyboardInterrupt:
            # Detaching a watcher MUST NOT cancel the underlying workflow run.
            snapshot_data["detached"] = True
            return CommandResult(
                data=snapshot_data,
                message=f"Detached watcher from run #{run_id}; execution continues in background.",
                exit_code=ExitCode.OK,
            )


class RunInputsCommand(Command):
    name = "run:inputs"
    description = "Inspect trigger and node input configurations for a workflow run"
    group = "runs"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="run_id", description="Workflow run ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            row = _owned_run(db, user, int(args["run_id"]))
            nodes = json.loads(row.workflow_json or "[]")
        inputs = {
            n["id"]: _sanitize(n.get("settings") or {})
            for n in nodes
            if isinstance(n, dict) and n.get("id")
        }
        return CommandResult(data={"run_id": row.id, "inputs": inputs}, message=f"Inputs for run #{row.id}.")


class RunOutputsCommand(Command):
    name = "run:outputs"
    description = "Inspect all sanitized node outputs recorded for a workflow run"
    group = "runs"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="run_id", description="Workflow run ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            row = _owned_run(db, user, int(args["run_id"]))
            results = json.loads(row.results_json or "{}")
        return CommandResult(data={"run_id": row.id, "outputs": _sanitize(results)}, message=f"Outputs for run #{row.id}.")


class RunErrorsCommand(Command):
    name = "run:errors"
    description = "Inspect structured top-level and node-level errors for a workflow run"
    group = "runs"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="run_id", description="Workflow run ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            row = _owned_run(db, user, int(args["run_id"]))
            results = json.loads(row.results_json or "{}")
        node_errors = {}
        for nid, val in results.items():
            if isinstance(val, dict) and val.get("error"):
                node_errors[nid] = classify_error(
                    str(val["error"]),
                    run_id=row.id,
                    node_id=nid,
                    attempt=val.get("attempt"),
                ).to_dict()
        top_error = classify_error(row.error, run_id=row.id, node_id=row.current_node).to_dict() if row.error else None
        return CommandResult(
            data={"run_id": row.id, "status": row.state, "error": top_error, "node_errors": node_errors},
            message=f"Run #{row.id} error: {row.error or 'none'}",
        )


class RunTimelineCommand(Command):
    name = "run:timeline"
    description = "Display ordered node execution timeline for a workflow run"
    group = "runs"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="run_id", description="Workflow run ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            row = _owned_run(db, user, int(args["run_id"]))
            artifacts = db.scalars(
                select(WorkflowNodeArtifact)
                .where(WorkflowNodeArtifact.run_id == row.id)
                .order_by(WorkflowNodeArtifact.created_at.asc())
            ).all()
            steps = [
                {
                    "node_id": a.node_id,
                    "node_type": a.node_type,
                    "timestamp": a.created_at.isoformat() if a.created_at else None,
                }
                for a in artifacts
            ]
        return CommandResult(
            data={
                "run_id": row.id,
                "started_at": row.created_at.isoformat() if row.created_at else None,
                "finished_at": row.finished_at.isoformat() if row.finished_at else None,
                "steps": steps,
            },
            message=f"Timeline for run #{row.id}: {len(steps)} step(s).",
        )


class RunMetricsCommand(Command):
    name = "run:metrics"
    description = "Compute duration and node completion metrics for a workflow run"
    group = "runs"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="run_id", description="Workflow run ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            row = _owned_run(db, user, int(args["run_id"]))
            nodes = json.loads(row.workflow_json or "[]")
            results = json.loads(row.results_json or "{}")
        duration_sec = (
            round((row.finished_at - row.created_at).total_seconds(), 3)
            if (row.created_at and row.finished_at)
            else None
        )
        data = {
            "run_id": row.id,
            "state": row.state,
            "total_nodes": len(nodes),
            "completed_nodes": len(results),
            "progress": row.progress,
            "duration_seconds": duration_sec,
        }
        return CommandResult(data=data, message=f"Run #{row.id}: {len(results)}/{len(nodes)} nodes, duration={duration_sec}s")


WORKFLOW_RUN_COMMANDS: tuple[type[Command], ...] = (
    WorkflowRunCommand,
    RunListCommand,
    RunShowCommand,
    RunStatusCommand,
    RunCancelCommand,
    RunRetryCommand,
    RunLogsCommand,
    RunWatchCommand,
    RunInputsCommand,
    RunOutputsCommand,
    RunErrorsCommand,
    RunTimelineCommand,
    RunMetricsCommand,
)

__all__ = ["WORKFLOW_RUN_COMMANDS"]
