"""Safe retention and cleanup utility for CLIPTORA storage disks.

Defaults to dry_run=True and never deletes files inside protected paths or active runs.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

from app.services.storage.StorageManager import Storage
from config.filesystems import DEFAULT_RETENTION_HOURS


@dataclass
class CleanupReport:
    disk: str
    dry_run: bool
    checked_files: int = 0
    eligible_files: int = 0
    deleted_files: int = 0
    reclaimed_bytes: int = 0
    paths: list[str] = field(default_factory=list)


class StorageCleaner:
    """Retention-aware cleaner for temporary files, caches, and unreferenced blobs."""

    def clean_disk(
        self,
        disk_name: str,
        *,
        max_age_hours: float | None = None,
        protected_prefixes: set[str] | None = None,
        dry_run: bool = True,
    ) -> CleanupReport:
        if disk_name not in {"temp", "cache"}:
            raise ValueError("Automated age-based cleanup is restricted to 'temp' and 'cache' disks")

        disk = Storage.disk(disk_name)
        hours = (
            float(max_age_hours)
            if max_age_hours is not None
            else float(DEFAULT_RETENTION_HOURS[disk_name])
        )
        cutoff = time.time() - max(0.0, hours) * 3600.0
        protected = {p.replace("\\", "/").strip("/") for p in (protected_prefixes or set()) if p}

        report = CleanupReport(disk=disk_name, dry_run=dry_run)
        for key, file_path in disk.files():
            if file_path.name == ".gitkeep":
                continue
            report.checked_files += 1
            if any(key == pref or key.startswith(f"{pref}/") for pref in protected):
                continue
            try:
                stat = file_path.stat()
            except OSError:
                continue
            if stat.st_mtime > cutoff:
                continue
            report.eligible_files += 1
            report.reclaimed_bytes += stat.st_size
            report.paths.append(key)
            if not dry_run:
                if disk.delete(key):
                    report.deleted_files += 1
        return report

    def clean_orphan_blobs(
        self,
        referenced_hashes: set[str],
        *,
        grace_period_hours: float | None = None,
        dry_run: bool = True,
    ) -> CleanupReport:
        """Delete CAS blobs unreferenced by DB after a safety grace period."""
        disk = Storage.disk("blobs")
        hours = (
            float(grace_period_hours)
            if grace_period_hours is not None
            else float(DEFAULT_RETENTION_HOURS["orphan_blobs"])
        )
        cutoff = time.time() - max(0.0, hours) * 3600.0
        known = {h.strip().lower() for h in referenced_hashes if h}

        report = CleanupReport(disk="blobs", dry_run=dry_run)
        for key, file_path in disk.files():
            if file_path.name == ".gitkeep":
                continue
            report.checked_files += 1
            if file_path.name.lower() in known:
                continue
            try:
                stat = file_path.stat()
            except OSError:
                continue
            if stat.st_mtime > cutoff:
                continue
            report.eligible_files += 1
            report.reclaimed_bytes += stat.st_size
            report.paths.append(key)
            if not dry_run:
                if disk.delete(key):
                    report.deleted_files += 1
        return report
