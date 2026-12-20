"""Centralized StorageManager (Laravel Storage facade for CLIPTORA)."""

from __future__ import annotations

from pathlib import Path

from app.core.Config import PROJECT_ROOT
from app.services.storage.Drivers.LocalDriver import LocalDriver
from app.services.storage.StorageDisk import StorageDisk
from config.filesystems import (
    STORAGE_LAYOUT_DIRS,
    filesystem_disks,
    storage_base_path,
)


_LEGACY_SUBPATH_MAP = (
    ("storage/media/", "projects"),
    ("storage/workflows/", "workflows"),
    ("storage/pickle/", "browser", "sessions"),
    ("storage/browser-profiles/", "browser", "profiles"),
    ("storage/exports/", "local", "exports"),
    ("storage/thumbnails/", "public", "thumbnails"),
    ("storage/transcripts/", "cache", "transcripts"),
)


class StorageManager:
    """Resolves configured disks dynamically so runtime env overrides always apply."""

    def root(self) -> Path:
        return storage_base_path()

    def disk(self, name: str = "local") -> StorageDisk:
        disks = filesystem_disks(self.root())
        if name not in disks:
            raise ValueError(f"Unknown storage disk: {name}")
        cfg = disks[name]
        if cfg.driver != "local":
            raise NotImplementedError(f"Storage driver '{cfg.driver}' is not enabled")
        return StorageDisk(
            cfg.name,
            LocalDriver(
                cfg.root,
                visibility=cfg.visibility,
                url_prefix=cfg.url_prefix,
            ),
        )

    def ensure_layout(self) -> Path:
        base = self.root()
        for rel in STORAGE_LAYOUT_DIRS:
            (base / rel).mkdir(parents=True, exist_ok=True)
        return base

    def to_portable_path(self, path: Path | str) -> str:
        """Convert a project-contained path into a portable relative POSIX path.

        External paths (for example pytest tmp_path overrides) remain absolute so
        isolated test environments keep working seamlessly.
        """
        resolved = Path(path).expanduser().resolve()
        project_root = PROJECT_ROOT.resolve()
        if resolved.is_relative_to(project_root):
            return resolved.relative_to(project_root).as_posix()
        return str(resolved)

    def resolve_stored_path(
        self,
        raw: str | Path,
        *,
        default_disk: str = "projects",
    ) -> Path:
        """Resolve a portable relative path, disk:key reference, or legacy absolute path."""
        text = str(raw or "").strip()
        if not text:
            raise ValueError("Stored path is empty")

        # 1. Explicit disk prefix: e.g. "projects:1/2/video.mp4" or "blobs:ab/cd/hash"
        # Distinguish from Windows drive letters like "C:/..." (single ASCII char before ':').
        if ":" in text:
            prefix, rest = text.split(":", 1)
            if len(prefix) > 1 and prefix in filesystem_disks(self.root()):
                return self.disk(prefix).path(rest)

        normalized = text.replace("\\", "/")
        candidate = Path(text)

        # 2. Relative path (portable format stored in DB): check project root then disk root.
        if not candidate.is_absolute():
            project_candidate = (PROJECT_ROOT / normalized).resolve()
            if project_candidate.exists():
                return project_candidate
            remapped = self._remap_legacy(normalized)
            if remapped is not None:
                return remapped
            try:
                disk_candidate = self.disk(default_disk).path(normalized)
                if disk_candidate.exists():
                    return disk_candidate
            except ValueError:
                pass
            return project_candidate

        # 3. Absolute path (existing DB rows or test tmp_path): prefer direct hit, else remap legacy storage paths.
        resolved = candidate.resolve()
        if resolved.exists():
            return resolved

        remapped = self._remap_legacy(normalized)
        if remapped is not None and remapped.exists():
            return remapped

        return resolved

    def _remap_legacy(self, normalized: str) -> Path | None:
        lower = normalized.lower()
        for entry in _LEGACY_SUBPATH_MAP:
            marker = entry[0]
            disk_name = entry[1]
            prefix = entry[2] if len(entry) > 2 else ""
            idx = lower.find(marker)
            if idx == -1:
                continue
            tail = normalized[idx + len(marker):].lstrip("/")
            if not tail:
                continue
            rel = f"{prefix}/{tail}" if prefix else tail
            try:
                return self.disk(disk_name).path(rel)
            except ValueError:
                return None
        return None


Storage = StorageManager()


def resolve_stored_path(raw: str | Path, *, default_disk: str = "projects") -> Path:
    return Storage.resolve_stored_path(raw, default_disk=default_disk)


def to_portable_path(path: Path | str) -> str:
    return Storage.to_portable_path(path)
