"""Workflow Engine Diagnostics, Graph Topology, Dependency, Health, and Stats commands."""

from __future__ import annotations

import shutil
from typing import Any

from sqlalchemy import func, select, text

from app.console.Command import (
    ArgumentSpec,
    AuthRequirement,
    Command,
    CommandContext,
    CommandResult,
    ConsoleIO,
    ExitCode,
    SideEffect,
)
from app.models import WorkflowDefinition, WorkflowRun
from app.services.storage.StorageManager import Storage
from app.workflows.WorkflowFacade import Workflow
from app.workflows.engine.Catalog import NODE_TYPES
from app.workflows.engine.Registry import discovered
from app.workflows.runtime.RuntimeRegistry import runtime_registry
from app.workflows.runtime.ai.ModelRuntime import MODEL_RUNTIMES
from app.workflows.storage.WorkflowArtifactStore import WorkflowNodeArtifact


class WorkflowDoctorCommand(Command):
    name = "doctor"
    description = "Diagnose Workflow Engine health: DB, storage, Node Registry, RuntimeRegistry, FFmpeg, and models"
    group = "diagnostics"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        checks: list[dict[str, str]] = []

        def record(name: str, status: str, detail: str) -> None:
            checks.append({"check": name, "status": status, "detail": detail})

        try:
            with ctx.db_session() as db:
                db.execute(text("SELECT 1"))
            record("database", "ok", "Connected")
        except Exception as exc:
            record("database", "error", str(exc))

        nodes = discovered()
        record("node_registry", "ok" if nodes else "error", f"{len(nodes)} executable node types registered")
        record("runtime_registry", "ok", f"{len(runtime_registry.names())} runtime handler(s); {len(MODEL_RUNTIMES)} model runtime(s)")

        storage_root = Storage.root()
        record("storage", "ok" if storage_root.exists() else "warning", str(storage_root))

        for binary in ("ffmpeg", "ffprobe"):
            found = shutil.which(binary)
            record(binary, "ok" if found else "warning", found or "Not found on PATH")

        has_error = any(c["status"] == "error" for c in checks)
        return CommandResult(
            data={"healthy": not has_error, "checks": checks},
            message="Workflow doctor completed." if not has_error else "Workflow doctor found errors.",
            exit_code=ExitCode.ERROR if has_error else ExitCode.OK,
        )

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        rows = [[c["check"], c["status"].upper(), c["detail"]] for c in (result.data or {}).get("checks", [])]
        io.table(["CHECK", "STATUS", "DETAIL"], rows)


class WorkflowHealthCommand(Command):
    name = "health"
    description = "Run a quick health check for the Workflow Engine and Node Registry"
    group = "diagnostics"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        db_ok = True
        try:
            with ctx.db_session() as db:
                db.execute(text("SELECT 1"))
        except Exception:
            db_ok = False
        node_count = len(NODE_TYPES)
        healthy = db_ok and node_count > 0
        return CommandResult(
            data={"status": "ok" if healthy else "degraded", "database": db_ok, "registered_nodes": node_count},
            message=f"Workflow engine health: {'ok' if healthy else 'degraded'} ({node_count} nodes).",
            exit_code=ExitCode.OK if healthy else ExitCode.ERROR,
        )


class WorkflowGraphCommand(Command):
    name = "graph"
    description = "Inspect the directed dependency graph (nodes and edges) of a workflow"
    group = "diagnostics"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            nodes = wf.nodes
        edges = [{"from": dep, "to": n["id"], "when": n.get("when", "always")} for n in nodes for dep in (n.get("depends_on") or [])]
        data = {
            "workflow_id": wf.id,
            "name": wf.name,
            "nodes": [{"id": n["id"], "type": n["type"], "disabled": bool(n.get("disabled", False))} for n in nodes],
            "edges": edges,
        }
        return CommandResult(data=data, message=f"Graph for workflow #{wf.id}: {len(nodes)} node(s), {len(edges)} edge(s).")


class WorkflowDependenciesCommand(Command):
    name = "dependencies"
    description = "Inspect upstream/downstream dependencies, credentials, and node contracts of a workflow"
    group = "diagnostics"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            nodes = wf.nodes
        deps = []
        for n in nodes:
            ntype = str(n.get("type") or "")
            meta = NODE_TYPES.get(ntype, {})
            deps.append(
                {
                    "node_id": n.get("id"),
                    "type": ntype,
                    "registered": ntype in NODE_TYPES,
                    "depends_on": n.get("depends_on") or [],
                    "required_credentials": meta.get("credentials", []),
                    "configured_credential_id": (n.get("settings") or {}).get("credential_id"),
                }
            )
        return CommandResult(data={"workflow_id": wf.id, "dependencies": deps}, message=f"Analyzed {len(deps)} node(s) in workflow #{wf.id}.")


class WorkflowStatsCommand(Command):
    name = "stats"
    description = "Display aggregate workflow, run, artifact, and node registry statistics"
    group = "diagnostics"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf_count = db.scalar(select(func.count(WorkflowDefinition.id)).where(WorkflowDefinition.user_id == user.id)) or 0
            run_count = db.scalar(select(func.count(WorkflowRun.id)).where(WorkflowRun.user_id == user.id)) or 0
            art_count = db.scalar(select(func.count(WorkflowNodeArtifact.id)).where(WorkflowNodeArtifact.user_id == user.id)) or 0
        data = {
            "workflows": int(wf_count),
            "runs": int(run_count),
            "artifacts": int(art_count),
            "registered_node_types": len(NODE_TYPES),
        }
        return CommandResult(data=data, message=f"Workflows={wf_count}, Runs={run_count}, Artifacts={art_count}, NodeTypes={len(NODE_TYPES)}")


WORKFLOW_DIAGNOSTIC_COMMANDS: tuple[type[Command], ...] = (
    WorkflowDoctorCommand,
    WorkflowHealthCommand,
    WorkflowGraphCommand,
    WorkflowDependenciesCommand,
    WorkflowStatsCommand,
)

__all__ = ["WORKFLOW_DIAGNOSTIC_COMMANDS"]
