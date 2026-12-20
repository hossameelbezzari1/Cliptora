"""Workflow Artifact Storage and Version History commands."""

from __future__ import annotations

import hashlib
import json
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
from app.console.commands.workflow.NodeExecutionCommands import _sanitize
from app.console.commands.workflow.WorkflowDefinitionCommands import WorkflowRestoreCommand, _diff_node_lists
from app.models import WorkflowRun, WorkflowVersion
from app.services.storage.StorageManager import Storage
from app.workflows.WorkflowFacade import Workflow
from app.workflows.storage.WorkflowArtifactStore import WorkflowNodeArtifact


def _owned_artifact(db: Any, user: Any, artifact_id: int) -> WorkflowNodeArtifact:
    art = db.get(WorkflowNodeArtifact, artifact_id)
    if art is None or art.user_id != user.id:
        raise ConsoleError(f"Artifact #{artifact_id} not found.", code="not_found", exit_code=ExitCode.NOT_FOUND)
    return art


class ArtifactListCommand(Command):
    name = "artifact:list"
    description = "List workflow node artifacts owned by the authorized user"
    group = "artifacts"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    options = (
        OptionSpec(name="run", description="Filter by run ID", option_type=int, default=None),
        OptionSpec(name="workflow", description="Filter by workflow ID", option_type=int, default=None),
        OptionSpec(name="limit", description="Maximum artifacts", option_type=int, default=30),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            stmt = select(WorkflowNodeArtifact).where(WorkflowNodeArtifact.user_id == user.id)
            if args["run"] is not None:
                stmt = stmt.where(WorkflowNodeArtifact.run_id == int(args["run"]))
            if args["workflow"] is not None:
                stmt = stmt.where(WorkflowNodeArtifact.workflow_id == int(args["workflow"]))
            rows = db.scalars(stmt.order_by(WorkflowNodeArtifact.id.desc()).limit(max(1, int(args["limit"])))).all()
            items = [
                {
                    "id": a.id,
                    "run_id": a.run_id,
                    "workflow_id": a.workflow_id,
                    "node_id": a.node_id,
                    "node_type": a.node_type,
                    "sha256": a.payload_sha256,
                    "bytes": len((a.payload_json or "").encode("utf-8")),
                    "created_at": a.created_at.isoformat() if a.created_at else None,
                }
                for a in rows
            ]
        return CommandResult(data=items, message=f"Found {len(items)} workflow artifact(s).")

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        items = result.data or []
        if not items:
            io.info("No workflow artifacts found.")
            return
        io.table(
            ["ID", "RUN", "WORKFLOW", "NODE", "TYPE", "BYTES"],
            [[a["id"], a["run_id"], a["workflow_id"], a["node_id"], a["node_type"], a["bytes"]] for a in items],
        )


class ArtifactShowCommand(Command):
    name = "artifact:show"
    description = "Show metadata and sanitized payload for an owned workflow artifact"
    group = "artifacts"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="artifact_id", description="Artifact ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            art = _owned_artifact(db, user, int(args["artifact_id"]))
            payload = _sanitize(json.loads(art.payload_json or "{}"))
            data = {
                "id": art.id,
                "run_id": art.run_id,
                "workflow_id": art.workflow_id,
                "node_id": art.node_id,
                "node_type": art.node_type,
                "sha256": art.payload_sha256,
                "fingerprint": art.fingerprint,
                "payload": payload,
            }
        return CommandResult(data=data, message=f"Artifact #{art.id} ({art.node_id}).")


class ArtifactInspectCommand(ArtifactShowCommand):
    name = "artifact:inspect"
    description = "Inspect artifact payload structure, keys, and SHA256 digest"


class ArtifactDownloadCommand(Command):
    name = "artifact:download"
    description = "Export an owned workflow artifact's sanitized JSON payload to a local file"
    group = "artifacts"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_LOCAL
    arguments = (
        ArgumentSpec(name="artifact_id", description="Artifact ID", arg_type=int, required=True),
        ArgumentSpec(name="destination", description="Target JSON output path", required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        dst = Path(args["destination"]).expanduser().resolve()
        with ctx.db_session() as db:
            art = _owned_artifact(db, user, int(args["artifact_id"]))
            payload = _sanitize(json.loads(art.payload_json or "{}"))
        if ctx.flags.dry_run:
            return CommandResult(data={"artifact_id": art.id, "destination": str(dst)}, message=f"[dry-run] Would write artifact #{art.id} -> {dst}", dry_run=True)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
        return CommandResult(data={"artifact_id": art.id, "destination": str(dst), "bytes": dst.stat().st_size}, message=f"Exported artifact #{art.id} -> {dst}")


class ArtifactVerifyCommand(Command):
    name = "artifact:verify"
    description = "Verify SHA256 content hash integrity of an owned workflow artifact"
    group = "artifacts"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="artifact_id", description="Artifact ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            art = _owned_artifact(db, user, int(args["artifact_id"]))
            computed = hashlib.sha256((art.payload_json or "").encode("utf-8")).hexdigest()
            matches = computed == art.payload_sha256
        return CommandResult(
            data={"artifact_id": art.id, "verified": matches, "expected_sha256": art.payload_sha256, "computed_sha256": computed},
            message=f"Artifact #{art.id} hash verification: {'PASS' if matches else 'MISMATCH'}.",
            exit_code=ExitCode.OK if matches else ExitCode.ERROR,
        )


class ArtifactUsageCommand(Command):
    name = "artifact:usage"
    description = "Calculate total DB artifact payload bytes and workflow storage disk usage"
    group = "artifacts"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            rows = db.scalars(select(WorkflowNodeArtifact).where(WorkflowNodeArtifact.user_id == user.id)).all()
            db_bytes = sum(len((a.payload_json or "").encode("utf-8")) for a in rows)
        wf_disk = Storage.disk("workflows")
        disk_files = 0
        disk_bytes = 0
        for _, p in wf_disk.files():
            if p.name == ".gitkeep":
                continue
            disk_files += 1
            try:
                disk_bytes += p.stat().st_size
            except OSError:
                pass
        data = {
            "db_artifact_count": len(rows),
            "db_artifact_bytes": db_bytes,
            "workflow_disk_files": disk_files,
            "workflow_disk_bytes": disk_bytes,
        }
        return CommandResult(data=data, message=f"Artifacts: {len(rows)} DB records ({db_bytes} B), {disk_files} disk files ({disk_bytes} B).")


class ArtifactPruneCommand(Command):
    name = "artifact:prune"
    description = "Prune artifacts from completed/failed runs while protecting active runs (destructive; supports --dry-run)"
    group = "artifacts"
    auth = AuthRequirement.USER
    side_effect = SideEffect.DESTRUCTIVE
    requires_confirmation = True
    options = (OptionSpec(name="keep-latest", description="Keep artifacts from the latest N runs", option_type=int, default=10),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        keep_latest = max(1, int(args["keep_latest"]))
        with ctx.db_session() as db:
            active_run_ids = set(
                db.scalars(
                    select(WorkflowRun.id).where(
                        WorkflowRun.user_id == user.id,
                        WorkflowRun.state.in_(("queued", "running", "cancelling")),
                    )
                ).all()
            )
            recent_run_ids = set(
                db.scalars(
                    select(WorkflowRun.id)
                    .where(WorkflowRun.user_id == user.id)
                    .order_by(WorkflowRun.id.desc())
                    .limit(keep_latest)
                ).all()
            )
            protected = active_run_ids | recent_run_ids
            candidates = db.scalars(select(WorkflowNodeArtifact).where(WorkflowNodeArtifact.user_id == user.id)).all()
            to_delete = [a for a in candidates if a.run_id not in protected]
            deleted = 0
            if not ctx.flags.dry_run:
                for art in to_delete:
                    db.delete(art)
                    deleted += 1
                db.commit()
        return CommandResult(
            data={"eligible": len(to_delete), "deleted": deleted, "protected_runs": len(protected)},
            message=f"{'[dry-run] ' if ctx.flags.dry_run else ''}Pruned {deleted} of {len(to_delete)} eligible artifact(s).",
            dry_run=ctx.flags.dry_run,
        )


class VersionListCommand(Command):
    name = "version:list"
    description = "List snapshot versions recorded for an owned workflow"
    group = "versions"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),)

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            versions = wf.versions()
            items = [
                {
                    "version": v.version,
                    "name": v.name,
                    "action_label": v.action_label,
                    "created_at": v.created_at.isoformat() if v.created_at else None,
                }
                for v in versions
            ]
        return CommandResult(data=items, message=f"Workflow #{wf.id} has {len(items)} version snapshot(s).")

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        items = result.data or []
        if not items:
            io.info("No versions recorded.")
            return
        io.table(["VERSION", "NAME", "ACTION", "CREATED"], [[v["version"], v["name"], v["action_label"], v["created_at"] or ""] for v in items])


class VersionHistoryCommand(VersionListCommand):
    name = "version:history"
    description = "Display chronological version history for an owned workflow"


class VersionShowCommand(Command):
    name = "version:show"
    description = "Show full snapshot payload for a specific workflow version"
    group = "versions"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (
        ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),
        ArgumentSpec(name="version", description="Version number", arg_type=int, required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            ver = db.scalar(
                select(WorkflowVersion).where(
                    WorkflowVersion.workflow_id == wf.id,
                    WorkflowVersion.version == int(args["version"]),
                )
            )
            if ver is None:
                raise ConsoleError(f"Version {args['version']} not found.", code="not_found", exit_code=ExitCode.NOT_FOUND)
            data = {
                "workflow_id": wf.id,
                "version": ver.version,
                "name": ver.name,
                "action_label": ver.action_label,
                "nodes": json.loads(ver.nodes_json or "[]"),
                "created_at": ver.created_at.isoformat() if ver.created_at else None,
            }
        return CommandResult(data=data, message=f"Workflow #{wf.id} version {ver.version}.")


class VersionCompareCommand(Command):
    name = "version:compare"
    description = "Compare two snapshot versions of a workflow"
    group = "versions"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (
        ArgumentSpec(name="workflow_id", description="Workflow ID", arg_type=int, required=True),
        ArgumentSpec(name="from_version", description="Base version number", arg_type=int, required=True),
        ArgumentSpec(name="to_version", description="Target version number", arg_type=int, required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            wf = Workflow.find(int(args["workflow_id"]), db=db, user=user)
            v1 = db.scalar(select(WorkflowVersion).where(WorkflowVersion.workflow_id == wf.id, WorkflowVersion.version == int(args["from_version"])))
            v2 = db.scalar(select(WorkflowVersion).where(WorkflowVersion.workflow_id == wf.id, WorkflowVersion.version == int(args["to_version"])))
            if v1 is None or v2 is None:
                raise ConsoleError("One or both workflow versions were not found.", code="not_found", exit_code=ExitCode.NOT_FOUND)
            diff = _diff_node_lists(json.loads(v1.nodes_json or "[]"), json.loads(v2.nodes_json or "[]"))
        return CommandResult(
            data={"workflow_id": wf.id, "from_version": v1.version, "to_version": v2.version, **diff},
            message=f"Compared v{v1.version} -> v{v2.version}: identical={diff['identical']}",
        )


class VersionRestoreCommand(WorkflowRestoreCommand):
    name = "version:restore"
    description = "Restore a workflow to a previous snapshot version"
    group = "versions"


ARTIFACT_VERSION_COMMANDS: tuple[type[Command], ...] = (
    ArtifactListCommand,
    ArtifactShowCommand,
    ArtifactInspectCommand,
    ArtifactDownloadCommand,
    ArtifactVerifyCommand,
    ArtifactUsageCommand,
    ArtifactPruneCommand,
    VersionListCommand,
    VersionHistoryCommand,
    VersionShowCommand,
    VersionCompareCommand,
    VersionRestoreCommand,
)

__all__ = ["ARTIFACT_VERSION_COMMANDS"]
