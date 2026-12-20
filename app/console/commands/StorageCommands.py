"""Storage inspection, usage, safe cleanup, and layout commands.

Integrates with StorageManager, StorageCleaner, and active workflow/media DB references.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import select

from app.console.Command import (
    AuthRequirement,
    Command,
    CommandContext,
    CommandResult,
    ConsoleIO,
    OptionSpec,
    SideEffect,
)
from app.core.Config import PROJECT_ROOT
from app.models import MediaAsset, WorkflowRun
from app.services.storage.StorageCleaner import StorageCleaner
from app.services.storage.StorageManager import Storage
from config.filesystems import filesystem_disks


def _active_workflow_prefixes(ctx: CommandContext) -> set[str]:
    prefixes: set[str] = set()
    try:
        with ctx.db_session() as db:
            active_runs = db.scalars(
                select(WorkflowRun.id).where(
                    WorkflowRun.state.in_(("queued", "running", "cancelling"))
                )
            ).all()
            for run_id in active_runs:
                prefixes.add(f"runs/{run_id}")
                prefixes.add(str(run_id))
    except Exception:
        pass
    return prefixes


def _referenced_blob_names(ctx: CommandContext) -> set[str]:
    names: set[str] = set()
    try:
        with ctx.db_session() as db:
            paths = db.scalars(select(MediaAsset.disk_path)).all()
            for raw in paths:
                if raw:
                    names.add(Path(str(raw)).name.lower())
    except Exception:
        pass
    return names


class StorageListCommand(Command):
    name = "storage:list"
    description = "List all configured storage disks, drivers, visibility, and root paths"
    group = "storage"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        disks = filesystem_disks()
        items = [
            {
                "name": cfg.name,
                "driver": cfg.driver,
                "visibility": cfg.visibility,
                "root": str(cfg.root),
                "exists": cfg.root.exists(),
                "url_prefix": cfg.url_prefix,
            }
            for cfg in disks.values()
        ]
        return CommandResult(data=items, message=f"{len(items)} storage disk(s) configured.")

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        rows = [
            [d["name"], d["driver"], d["visibility"], "YES" if d["exists"] else "NO", d["root"]]
            for d in (result.data or [])
        ]
        io.table(["DISK", "DRIVER", "VISIBILITY", "EXISTS", "ROOT"], rows)


class StorageUsageCommand(Command):
    name = "storage:usage"
    description = "Calculate file counts and byte usage across configured storage disks"
    group = "storage"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY
    options = (
        OptionSpec(name="disk", description="Optional single disk name to inspect", default=""),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        all_disks = filesystem_disks()
        target_name = (args.get("disk") or "").strip()
        selected = {target_name: all_disks[target_name]} if target_name and target_name in all_disks else all_disks
        rows: list[dict[str, Any]] = []
        total_files = 0
        total_bytes = 0
        for name in selected:
            disk = Storage.disk(name)
            count = 0
            size = 0
            for _, file_path in disk.files():
                if file_path.name == ".gitkeep":
                    continue
                count += 1
                try:
                    size += file_path.stat().st_size
                except OSError:
                    pass
            total_files += count
            total_bytes += size
            rows.append(
                {
                    "disk": name,
                    "files": count,
                    "bytes": size,
                    "mb": round(size / (1024 * 1024), 3),
                }
            )
        return CommandResult(
            data={"disks": rows, "total_files": total_files, "total_bytes": total_bytes},
            message=f"Total storage: {total_files} file(s), {round(total_bytes / (1024 * 1024), 3)} MB.",
        )

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        data = result.data or {}
        rows = [[d["disk"], d["files"], d["bytes"], f"{d['mb']} MB"] for d in data.get("disks", [])]
        io.table(["DISK", "FILES", "BYTES", "SIZE"], rows)
        io.info(f"\n{result.message}")


class StorageCleanCommand(Command):
    name = "storage:clean"
    description = "Clean expired temporary/cache files or orphan blobs while protecting active runs (supports --dry-run)"
    group = "storage"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.DESTRUCTIVE
    requires_confirmation = True
    options = (
        OptionSpec(name="disk", description="Disk to clean: temp, cache, or blobs", default="temp", choices=("temp", "cache", "blobs")),
        OptionSpec(name="max-age-hours", description="Maximum file age in hours", option_type=float, default=None),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        disk_name = args["disk"]
        max_age = args["max_age_hours"]
        cleaner = StorageCleaner()
        dry_run = ctx.flags.dry_run

        if disk_name == "blobs":
            refs = _referenced_blob_names(ctx)
            report = cleaner.clean_orphan_blobs(refs, grace_period_hours=max_age, dry_run=dry_run)
        else:
            protected = _active_workflow_prefixes(ctx)
            report = cleaner.clean_disk(
                disk_name,
                max_age_hours=max_age,
                protected_prefixes=protected,
                dry_run=dry_run,
            )

        data = {
            "disk": report.disk,
            "dry_run": report.dry_run,
            "checked_files": report.checked_files,
            "eligible_files": report.eligible_files,
            "deleted_files": report.deleted_files,
            "reclaimed_bytes": report.reclaimed_bytes,
            "paths": report.paths,
        }
        prefix = "[dry-run] " if dry_run else ""
        return CommandResult(
            data=data,
            message=(
                f"{prefix}Storage clean ({report.disk}): checked={report.checked_files}, "
                f"eligible={report.eligible_files}, deleted={report.deleted_files}, "
                f"reclaimed={report.reclaimed_bytes} bytes."
            ),
            dry_run=dry_run,
        )


class StorageLinkCommand(Command):
    name = "storage:link"
    description = "Ensure canonical storage directory layout and verify public /storage mount target"
    group = "storage"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.WRITE_LOCAL

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        public_disk = Storage.disk("public")
        link_path = PROJECT_ROOT / "public" / "storage"
        if ctx.flags.dry_run:
            return CommandResult(
                data={"storage_root": str(Storage.root()), "public_root": str(public_disk.root), "link": str(link_path)},
                message=f"[dry-run] Would ensure storage layout and verify public storage target at {public_disk.root}.",
                dry_run=True,
            )
        base = Storage.ensure_layout()
        return CommandResult(
            data={
                "storage_root": str(base),
                "public_root": str(public_disk.root),
                "http_mount": "/storage",
            },
            message=f"Storage layout ready at {base} (public disk served at /storage).",
        )


STORAGE_COMMANDS: tuple[type[Command], ...] = (
    StorageListCommand,
    StorageUsageCommand,
    StorageCleanCommand,
    StorageLinkCommand,
)

__all__ = [
    "STORAGE_COMMANDS",
    "StorageCleanCommand",
    "StorageLinkCommand",
    "StorageListCommand",
    "StorageUsageCommand",
]
