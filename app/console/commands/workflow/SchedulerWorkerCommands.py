"""Scheduler, Celery Worker, and Queue management commands.

Integrates directly with `app.workers.ScheduleRunner`, `app.workers.ScheduleRules`,
and `app.jobs.CeleryApp` without creating duplicate scheduler or queue engines.
"""

from __future__ import annotations

import json
import subprocess
import sys
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import inspect, select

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
from app.core.Config import PROJECT_ROOT
from app.jobs.CeleryApp import broker_url, celery_app
from app.models import WorkflowDefinition, WorkflowRun
from app.services.WorkflowService import process_run
from app.workers.ScheduleRules import matches_rule
from app.workers.ScheduleRunner import ScheduleCursor, ScheduleFire
from app.workflows.WorkflowFacade import Workflow


def _extract_schedules(row: WorkflowDefinition) -> list[dict[str, Any]]:
    try:
        nodes = json.loads(row.nodes_json or "[]")
    except (TypeError, ValueError):
        return []
    found = []
    for n in nodes:
        if isinstance(n, dict) and n.get("type") == "core.schedule_trigger":
            cfg = n.get("settings") or {}
            found.append(
                {
                    "workflow_id": row.id,
                    "workflow_name": row.name,
                    "node_id": n.get("id"),
                    "enabled": cfg.get("enabled") is True,
                    "timezone": cfg.get("timezone") or "UTC",
                    "rule": cfg.get("rule") or {},
                }
            )
    return found


def _celery_inspect(timeout: float = 2.0) -> tuple[bool, Any, str | None]:
    try:
        insp = celery_app.control.inspect(timeout=timeout)
        ping = insp.ping() or {}
        return True, {"inspect": insp, "ping": ping}, None
    except Exception as exc:
        return False, None, str(exc)


class ScheduleListCommand(Command):
    name = "schedule:list"
    description = "List all schedule triggers configured across owned workflows"
    group = "scheduler"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            rows = db.scalars(
                select(WorkflowDefinition).where(WorkflowDefinition.user_id == user.id).order_by(WorkflowDefinition.id.desc())
            ).all()
        items = [s for row in rows for s in _extract_schedules(row)]
        return CommandResult(data=items, message=f"Found {len(items)} schedule trigger(s).")

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        items = result.data or []
        if not items:
            io.info("No schedule triggers found.")
            return
        io.table(
            ["WORKFLOW", "NODE", "ENABLED", "TIMEZONE"],
            [[s["workflow_id"], s["node_id"], "YES" if s["enabled"] else "NO", s["timezone"]] for s in items],
        )


class ScheduleShowCommand(Command):
    name = "schedule:show"
    description = "Show schedule trigger configuration for a workflow"
    group = "scheduler"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            schedules = _extract_schedules(wf.definition)
        return CommandResult(data=schedules, message=f"Workflow #{wf.id} has {len(schedules)} schedule trigger(s).")


class ScheduleNextCommand(Command):
    name = "schedule:next"
    description = "Compute upcoming schedule fire timestamp(s) using ScheduleRules"
    group = "scheduler"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),)
    options = (OptionSpec(name="horizon-minutes", description="Minutes ahead to scan (default: 1440)", option_type=int, default=1440),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        horizon = max(1, min(int(args["horizon_minutes"]), 10080))
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            schedules = _extract_schedules(wf.definition)

        now_utc = datetime.now(timezone.utc).replace(second=0, microsecond=0)
        next_times: list[dict[str, Any]] = []
        for sched in schedules:
            rules = (sched.get("rule") or {}).get("interval") or []
            found_at = None
            if sched["enabled"] and isinstance(rules, list) and rules:
                for offset in range(1, horizon + 1):
                    candidate = now_utc + timedelta(minutes=offset)
                    if any(matches_rule(rule, candidate, sched["timezone"]) for rule in rules if isinstance(rule, dict)):
                        found_at = candidate.isoformat()
                        break
            next_times.append({"node_id": sched["node_id"], "enabled": sched["enabled"], "next_fire_utc": found_at})
        return CommandResult(data={"workflow_id": wf.id, "schedules": next_times}, message=f"Computed next schedule window for workflow #{wf.id}.")


class _ScheduleToggleCommand(Command):
    group = "scheduler"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),)
    enable_schedule: bool = True

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            nodes = deepcopy(wf.nodes)
            updated = 0
            for n in nodes:
                if n.get("type") == "core.schedule_trigger":
                    cfg = dict(n.get("settings") or {})
                    cfg["enabled"] = self.enable_schedule
                    n["settings"] = cfg
                    updated += 1
            if not updated:
                raise ConsoleError("Workflow has no schedule trigger node.", code="not_found", exit_code=ExitCode.NOT_FOUND)
            if ctx.flags.dry_run:
                return CommandResult(
                    data={"workflow_id": wf.id, "enabled": self.enable_schedule, "updated": updated},
                    message=f"[dry-run] Would {'enable' if self.enable_schedule else 'disable'} {updated} schedule(s).",
                    dry_run=True,
                )
            wf.save_nodes(nodes, action_label=f"{'Enabled' if self.enable_schedule else 'Disabled'} schedule via CLI")
        return CommandResult(
            data={"workflow_id": wf.id, "enabled": self.enable_schedule, "updated": updated},
            message=f"{'Enabled' if self.enable_schedule else 'Disabled'} schedule on workflow #{wf.id}.",
        )


class ScheduleEnableCommand(_ScheduleToggleCommand):
    name = "schedule:enable"
    description = "Enable schedule trigger(s) on a workflow"
    enable_schedule = True


class ScheduleDisableCommand(_ScheduleToggleCommand):
    name = "schedule:disable"
    description = "Disable schedule trigger(s) on a workflow"
    enable_schedule = False


class ScheduleHistoryCommand(Command):
    name = "schedule:history"
    description = "Inspect recorded ScheduleFire deduplication entries for a workflow"
    group = "scheduler"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),)
    options = (OptionSpec(name="limit", description="Maximum entries", option_type=int, default=20),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            tables = set(inspect(db.get_bind()).get_table_names())
            if "workflow_schedule_fires" not in tables:
                return CommandResult(data=[], message="No schedule fire history table initialized yet.")
            rows = db.scalars(
                select(ScheduleFire)
                .where(ScheduleFire.workflow_id == wf.id)
                .order_by(ScheduleFire.utc_second.desc())
                .limit(max(1, int(args["limit"])))
            ).all()
            items = [
                {
                    "id": r.id,
                    "utc_second": r.utc_second,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in rows
            ]
        return CommandResult(data=items, message=f"Found {len(items)} schedule fire record(s).")


class SchedulerStartCommand(Command):
    name = "scheduler:start"
    description = "Start the dedicated ScheduleRunner process (deduplicated via workflow_schedule_fires)"
    group = "scheduler"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.WRITE_EXTERNAL

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        cmd = [sys.executable, "-m", "app.workers.ScheduleRunner"]
        if ctx.flags.dry_run:
            return CommandResult(
                data={"command": cmd},
                message="[dry-run] Would launch `python -m app.workers.ScheduleRunner`.",
                dry_run=True,
            )
        proc = subprocess.run(cmd, cwd=str(PROJECT_ROOT), check=False)
        return CommandResult(
            data={"returncode": proc.returncode},
            message=f"ScheduleRunner exited with code {proc.returncode}.",
            exit_code=ExitCode.OK if proc.returncode == 0 else ExitCode.ERROR,
        )


class SchedulerStatusCommand(Command):
    name = "scheduler:status"
    description = "Inspect ScheduleRunner cursor state and tracked scheduled workflows"
    group = "scheduler"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        with ctx.db_session() as db:
            tables = set(inspect(db.get_bind()).get_table_names())
            cursors = (
                [
                    {"workflow_id": c.workflow_id, "last_checked_second": c.last_checked_second}
                    for c in db.scalars(select(ScheduleCursor)).all()
                ]
                if "workflow_schedule_cursors" in tables
                else []
            )
        return CommandResult(
            data={"deduplication_table": "workflow_schedule_fires" in tables, "cursors": cursors},
            message=f"Scheduler tracks {len(cursors)} workflow cursor(s).",
        )


class SchedulerStopCommand(Command):
    name = "scheduler:stop"
    description = "Report safe shutdown instructions for externally supervised ScheduleRunner processes"
    group = "scheduler"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        return CommandResult(
            data={"supported": False, "guidance": "Send SIGTERM/SIGINT to the running `python -m app.workers.ScheduleRunner` process or stop its container/service."},
            message="ScheduleRunner is an external foreground process; send SIGTERM/SIGINT to stop it cleanly.",
        )


class SchedulerDiagnoseCommand(Command):
    name = "scheduler:diagnose"
    description = "Diagnose schedule trigger rules, deduplication tables, and cursor health"
    group = "scheduler"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        with ctx.db_session() as db:
            tables = set(inspect(db.get_bind()).get_table_names())
            defs = db.scalars(select(WorkflowDefinition)).all()
        scheduled = [s for d in defs for s in _extract_schedules(d)]
        active = [s for s in scheduled if s["enabled"]]
        data = {
            "tables_ready": {"workflow_schedule_fires", "workflow_schedule_cursors"} <= tables,
            "total_schedule_triggers": len(scheduled),
            "enabled_schedule_triggers": len(active),
        }
        return CommandResult(data=data, message=f"Scheduler diagnostics: {len(active)}/{len(scheduled)} schedule trigger(s) enabled.")


class WorkerListCommand(Command):
    name = "worker:list"
    description = "List active Celery workers connected to the configured Redis broker"
    group = "workers"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        ok, payload, err = _celery_inspect()
        workers = sorted((payload or {}).get("ping", {}).keys()) if ok else []
        return CommandResult(
            data={"broker_reachable": ok, "workers": workers, "error": err},
            message=f"Found {len(workers)} active Celery worker(s)." if ok else f"Broker unreachable: {err}",
        )


class WorkerStartCommand(Command):
    name = "worker:start"
    description = "Start a Celery workflow worker process using app.jobs.CeleryApp"
    group = "workers"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.WRITE_EXTERNAL
    options = (
        OptionSpec(name="concurrency", description="Worker concurrency", option_type=int, default=2),
        OptionSpec(name="loglevel", description="Log level", default="info"),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        cmd = [
            sys.executable,
            "-m",
            "celery",
            "-A",
            "app.jobs.CeleryApp:celery_app",
            "worker",
            "--loglevel",
            str(args["loglevel"]),
            "--concurrency",
            str(max(1, int(args["concurrency"]))),
        ]
        if ctx.flags.dry_run:
            return CommandResult(data={"command": cmd}, message="[dry-run] Would launch Celery worker.", dry_run=True)
        proc = subprocess.run(cmd, cwd=str(PROJECT_ROOT), check=False)
        return CommandResult(
            data={"returncode": proc.returncode},
            message=f"Celery worker exited with code {proc.returncode}.",
            exit_code=ExitCode.OK if proc.returncode == 0 else ExitCode.ERROR,
        )


class WorkerStatusCommand(Command):
    name = "worker:status"
    description = "Inspect active tasks and stats of connected Celery workers"
    group = "workers"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        ok, payload, err = _celery_inspect()
        if not ok:
            return CommandResult(data={"broker_reachable": False, "error": err}, message=f"Broker unreachable: {err}")
        insp = payload["inspect"]
        data = {
            "broker_reachable": True,
            "ping": payload["ping"],
            "active": insp.active() or {},
            "reserved": insp.reserved() or {},
        }
        return CommandResult(data=data, message=f"{len(payload['ping'])} worker(s) online.")


class WorkerStopCommand(Command):
    name = "worker:stop"
    description = "Broadcast graceful shutdown to connected Celery workers (destructive; requires confirmation)"
    group = "workers"
    auth = AuthRequirement.ADMIN
    side_effect = SideEffect.DESTRUCTIVE
    requires_confirmation = True

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        if ctx.flags.dry_run:
            return CommandResult(data={"broadcast": "shutdown"}, message="[dry-run] Would broadcast Celery worker shutdown.", dry_run=True)
        celery_app.control.broadcast("shutdown")
        return CommandResult(data={"broadcast": "shutdown"}, message="Broadcasted graceful shutdown to Celery workers.")


class WorkerHealthCommand(Command):
    name = "worker:health"
    description = "Check Celery broker connectivity and worker heartbeat"
    group = "workers"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        ok, payload, err = _celery_inspect()
        workers = sorted((payload or {}).get("ping", {}).keys()) if ok else []
        return CommandResult(
            data={"healthy": ok and bool(workers), "broker_reachable": ok, "workers": workers, "error": err},
            message=f"Worker health: {'OK' if (ok and workers) else 'DEGRADED'} ({len(workers)} worker(s)).",
        )


class QueueListCommand(Command):
    name = "queue:list"
    description = "List configured Celery queues and database-queued workflow runs"
    group = "queues"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        with ctx.db_session() as db:
            queued = db.scalars(select(WorkflowRun).where(WorkflowRun.state == "queued")).all()
        return CommandResult(
            data={"default_queue": "celery", "db_queued_runs": len(queued)},
            message=f"Queue 'celery': {len(queued)} queued workflow run(s).",
        )


class QueueStatusCommand(Command):
    name = "queue:status"
    description = "Inspect queue state across queued, running, and failed workflow runs"
    group = "queues"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        with ctx.db_session() as db:
            rows = db.scalars(select(WorkflowRun)).all()
        counts: dict[str, int] = {}
        for r in rows:
            counts[r.state] = counts.get(r.state, 0) + 1
        return CommandResult(data={"counts": counts, "total": len(rows)}, message=f"Queue status across {len(rows)} run(s).")


class QueueStatsCommand(QueueStatusCommand):
    name = "queue:stats"
    description = "Display aggregate queue and run state statistics"


class QueueFailedCommand(Command):
    name = "queue:failed"
    description = "List failed workflow runs owned by the authorized user"
    group = "queues"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    options = (OptionSpec(name="limit", description="Maximum failed runs", option_type=int, default=20),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            rows = db.scalars(
                select(WorkflowRun)
                .where(WorkflowRun.user_id == user.id, WorkflowRun.state == "failed")
                .order_by(WorkflowRun.id.desc())
                .limit(max(1, int(args["limit"])))
            ).all()
            items = [
                {"run_id": r.id, "workflow_id": r.workflow_id, "error": r.error, "finished_at": r.finished_at.isoformat() if r.finished_at else None}
                for r in rows
            ]
        return CommandResult(data=items, message=f"Found {len(items)} failed run(s).")


class QueueRetryCommand(Command):
    name = "queue:retry"
    description = "Re-execute a failed workflow run using retry_failed mode"
    group = "queues"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_EXTERNAL
    arguments = (ArgumentSpec(name="run_id", description="Failed run ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        from app.console.commands.workflow.WorkflowRunCommands import RunRetryCommand

        return RunRetryCommand().handle(ctx, {"run_id": args["run_id"], "mode": "retry_failed"})


class QueuePauseCommand(Command):
    name = "queue:pause"
    description = "Cancel Celery queue consumption on connected workers"
    group = "queues"
    auth = AuthRequirement.ADMIN
    side_effect = SideEffect.WRITE_EXTERNAL
    options = (OptionSpec(name="queue", description="Queue name", default="celery"),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        q = args["queue"]
        if ctx.flags.dry_run:
            return CommandResult(data={"queue": q, "action": "cancel_consumer"}, message=f"[dry-run] Would pause queue '{q}'.", dry_run=True)
        celery_app.control.cancel_consumer(q)
        return CommandResult(data={"queue": q, "paused": True}, message=f"Paused consumption on queue '{q}'.")


class QueueResumeCommand(Command):
    name = "queue:resume"
    description = "Resume Celery queue consumption on connected workers"
    group = "queues"
    auth = AuthRequirement.ADMIN
    side_effect = SideEffect.WRITE_EXTERNAL
    options = (OptionSpec(name="queue", description="Queue name", default="celery"),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        q = args["queue"]
        if ctx.flags.dry_run:
            return CommandResult(data={"queue": q, "action": "add_consumer"}, message=f"[dry-run] Would resume queue '{q}'.", dry_run=True)
        celery_app.control.add_consumer(q)
        return CommandResult(data={"queue": q, "resumed": True}, message=f"Resumed consumption on queue '{q}'.")


SCHEDULER_WORKER_COMMANDS: tuple[type[Command], ...] = (
    ScheduleListCommand,
    ScheduleShowCommand,
    ScheduleNextCommand,
    ScheduleEnableCommand,
    ScheduleDisableCommand,
    ScheduleHistoryCommand,
    SchedulerStartCommand,
    SchedulerStatusCommand,
    SchedulerStopCommand,
    SchedulerDiagnoseCommand,
    WorkerListCommand,
    WorkerStartCommand,
    WorkerStatusCommand,
    WorkerStopCommand,
    WorkerHealthCommand,
    QueueListCommand,
    QueueStatusCommand,
    QueueStatsCommand,
    QueueFailedCommand,
    QueueRetryCommand,
    QueuePauseCommand,
    QueueResumeCommand,
)

__all__ = ["SCHEDULER_WORKER_COMMANDS"]
