"""Cache inspection, clearing, and retention pruning commands."""

from __future__ import annotations

from typing import Any

from app.console.Command import (
    AuthRequirement,
    Command,
    CommandContext,
    CommandResult,
    ConsoleIO,
    OptionSpec,
    SideEffect,
)
from app.http.routing.Compiler import clear_route_cache
from app.services.storage.StorageCleaner import StorageCleaner
from app.services.storage.StorageManager import Storage


class CacheStatusCommand(Command):
    name = "cache:status"
    description = "Inspect file cache disk usage and cached route metadata status"
    group = "cache"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        cache_disk = Storage.disk("cache")
        files = 0
        total_bytes = 0
        buckets: dict[str, dict[str, int]] = {}
        for key, file_path in cache_disk.files():
            if file_path.name == ".gitkeep":
                continue
            files += 1
            try:
                sz = file_path.stat().st_size
            except OSError:
                sz = 0
            total_bytes += sz
            bucket = key.split("/", 1)[0] if "/" in key else "root"
            entry = buckets.setdefault(bucket, {"files": 0, "bytes": 0})
            entry["files"] += 1
            entry["bytes"] += sz

        data = {
            "root": str(cache_disk.root),
            "files": files,
            "bytes": total_bytes,
            "buckets": buckets,
        }
        return CommandResult(data=data, message=f"Cache contains {files} file(s) ({total_bytes} bytes).")

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        data = result.data or {}
        io.info(f"Cache Root: {data.get('root')}")
        buckets = data.get("buckets") or {}
        if buckets:
            io.table(
                ["BUCKET", "FILES", "BYTES"],
                [[name, info["files"], info["bytes"]] for name, info in sorted(buckets.items())],
            )
        io.info(f"\n{result.message}")


class CacheClearCommand(Command):
    name = "cache:clear"
    description = "Clear application cache files and route cache (supports --dry-run)"
    group = "cache"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.DESTRUCTIVE
    requires_confirmation = True
    options = (
        OptionSpec(name="include-routes", description="Also clear cached route metadata", is_flag=True, default=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        cleaner = StorageCleaner()
        report = cleaner.clean_disk("cache", max_age_hours=0.0, dry_run=ctx.flags.dry_run)
        route_cleared = False
        if args["include_routes"] and not ctx.flags.dry_run:
            route_cleared = clear_route_cache()
        data = {
            "dry_run": ctx.flags.dry_run,
            "eligible_files": report.eligible_files,
            "deleted_files": report.deleted_files,
            "reclaimed_bytes": report.reclaimed_bytes,
            "route_cache_cleared": route_cleared,
        }
        prefix = "[dry-run] " if ctx.flags.dry_run else ""
        return CommandResult(
            data=data,
            message=f"{prefix}Cache clear: eligible={report.eligible_files}, deleted={report.deleted_files}.",
            dry_run=ctx.flags.dry_run,
        )


class CachePruneCommand(Command):
    name = "cache:prune"
    description = "Prune expired cache files older than retention threshold (supports --dry-run)"
    group = "cache"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.DESTRUCTIVE
    requires_confirmation = True
    options = (
        OptionSpec(name="max-age-hours", description="Delete cache files older than N hours", option_type=float, default=None),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        cleaner = StorageCleaner()
        report = cleaner.clean_disk("cache", max_age_hours=args["max_age_hours"], dry_run=ctx.flags.dry_run)
        data = {
            "dry_run": ctx.flags.dry_run,
            "checked_files": report.checked_files,
            "eligible_files": report.eligible_files,
            "deleted_files": report.deleted_files,
            "reclaimed_bytes": report.reclaimed_bytes,
        }
        prefix = "[dry-run] " if ctx.flags.dry_run else ""
        return CommandResult(
            data=data,
            message=f"{prefix}Cache prune: checked={report.checked_files}, eligible={report.eligible_files}, deleted={report.deleted_files}.",
            dry_run=ctx.flags.dry_run,
        )


CACHE_COMMANDS: tuple[type[Command], ...] = (
    CacheStatusCommand,
    CacheClearCommand,
    CachePruneCommand,
)

__all__ = [
    "CACHE_COMMANDS",
    "CacheClearCommand",
    "CachePruneCommand",
    "CacheStatusCommand",
]
