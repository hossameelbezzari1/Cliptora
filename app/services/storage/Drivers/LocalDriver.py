"""Local filesystem driver with strict traversal protection, streaming and atomic writes."""

from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Iterator


CHUNK_SIZE = 1024 * 1024  # 1 MiB streaming buffer


@dataclass(frozen=True)
class BlobRecord:
    sha256: str
    size_bytes: int
    key: str
    path: Path
    deduplicated: bool


class LocalDriver:
    """Secure local disk driver enforcing root containment and atomic writes."""

    def __init__(
        self,
        root: Path,
        *,
        visibility: str = "private",
        url_prefix: str | None = None,
    ) -> None:
        self._root = Path(root).expanduser().resolve()
        self.visibility = visibility
        self.url_prefix = url_prefix.rstrip("/") if url_prefix else None

    @property
    def root(self) -> Path:
        return self._root

    def ensure_root(self) -> Path:
        self._root.mkdir(parents=True, exist_ok=True)
        if self._root.is_symlink():
            raise ValueError(f"Storage disk root cannot be a symlink: {self._root}")
        return self._root

    def normalize_key(self, relative_path: str | Path) -> str:
        raw = str(relative_path or "").replace("\\", "/").strip()
        if not raw or "\x00" in raw:
            raise ValueError("Storage path cannot be empty or contain null bytes")
        if raw.startswith("/") or (len(raw) >= 2 and raw[1] == ":"):
            raise ValueError("Storage path must be relative to the disk root")
        parts = [part for part in raw.split("/") if part not in {"", "."}]
        if not parts or any(part == ".." for part in parts):
            raise ValueError(f"Directory traversal is not allowed: {relative_path!r}")
        return "/".join(parts)

    def resolve(self, relative_path: str | Path = "") -> Path:
        root = self._root
        if not str(relative_path or "").strip():
            return root
        key = self.normalize_key(relative_path)
        candidate = root.joinpath(*key.split("/"))
        # Check every existing ancestor and target for symlinks before resolving.
        current = root
        for part in key.split("/"):
            current = current / part
            if current.is_symlink():
                raise ValueError(f"Symbolic links are not allowed in storage: {key}")
        resolved = candidate.resolve()
        if not resolved.is_relative_to(root):
            raise ValueError(f"Storage path escapes disk root: {relative_path!r}")
        return resolved

    def exists(self, relative_path: str | Path) -> bool:
        try:
            target = self.resolve(relative_path)
        except ValueError:
            return False
        return target.exists() and not target.is_symlink()

    def is_file(self, relative_path: str | Path) -> bool:
        try:
            target = self.resolve(relative_path)
        except ValueError:
            return False
        return target.is_file() and not target.is_symlink()

    def size(self, relative_path: str | Path) -> int:
        target = self.resolve(relative_path)
        if not target.is_file():
            raise FileNotFoundError(f"Stored file does not exist: {relative_path}")
        return target.stat().st_size

    def sha256(self, relative_path: str | Path) -> str:
        target = self.resolve(relative_path)
        if not target.is_file():
            raise FileNotFoundError(f"Stored file does not exist: {relative_path}")
        digest = hashlib.sha256()
        with target.open("rb") as handle:
            while chunk := handle.read(CHUNK_SIZE):
                digest.update(chunk)
        return digest.hexdigest()

    def put(self, relative_path: str | Path, content: bytes | str) -> Path:
        data = content.encode("utf-8") if isinstance(content, str) else bytes(content)
        target = self.resolve(relative_path)
        self.ensure_root()
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", dir=str(target.parent))
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
            os.replace(tmp_path, target)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
        return target

    def put_stream(
        self,
        relative_path: str | Path,
        stream: BinaryIO,
        *,
        max_bytes: int | None = None,
        allow_empty: bool = True,
    ) -> tuple[Path, int, str]:
        """Atomically stream binary data to disk while computing SHA-256 and enforcing quota."""
        target = self.resolve(relative_path)
        self.ensure_root()
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", dir=str(target.parent))
        tmp_path = Path(tmp_name)
        digest = hashlib.sha256()
        total = 0
        try:
            with os.fdopen(fd, "wb") as handle:
                while chunk := stream.read(CHUNK_SIZE):
                    total += len(chunk)
                    if max_bytes is not None and total > max_bytes:
                        raise ValueError(f"File exceeds {max_bytes} byte storage limit")
                    digest.update(chunk)
                    handle.write(chunk)
                if not allow_empty and total == 0:
                    raise ValueError("Cannot store an empty file")
                handle.flush()
            os.replace(tmp_path, target)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
        return target, total, digest.hexdigest()

    def put_blob_stream(
        self,
        stream: BinaryIO,
        *,
        max_bytes: int | None = None,
        allow_empty: bool = False,
    ) -> BlobRecord:
        """Content-Addressable Storage (CAS) write keyed by SHA-256 with concurrent safety."""
        self.ensure_root()
        fd, tmp_name = tempfile.mkstemp(prefix=".blob-", dir=str(self._root))
        tmp_path = Path(tmp_name)
        digest = hashlib.sha256()
        total = 0
        try:
            with os.fdopen(fd, "wb") as handle:
                while chunk := stream.read(CHUNK_SIZE):
                    total += len(chunk)
                    if max_bytes is not None and total > max_bytes:
                        raise ValueError(f"File exceeds {max_bytes} byte storage limit")
                    digest.update(chunk)
                    handle.write(chunk)
                if not allow_empty and total == 0:
                    raise ValueError("Cannot store an empty blob")
                handle.flush()

            sha = digest.hexdigest()
            key = f"{sha[:2]}/{sha[2:4]}/{sha}"
            target = self.resolve(key)
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.is_file() and target.stat().st_size == total:
                tmp_path.unlink(missing_ok=True)
                return BlobRecord(sha256=sha, size_bytes=total, key=key, path=target, deduplicated=True)
            os.replace(tmp_path, target)
            return BlobRecord(sha256=sha, size_bytes=total, key=key, path=target, deduplicated=False)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

    def get(self, relative_path: str | Path) -> bytes:
        target = self.resolve(relative_path)
        if not target.is_file():
            raise FileNotFoundError(f"Stored file does not exist: {relative_path}")
        return target.read_bytes()

    def open_read(self, relative_path: str | Path) -> BinaryIO:
        target = self.resolve(relative_path)
        if not target.is_file():
            raise FileNotFoundError(f"Stored file does not exist: {relative_path}")
        return target.open("rb")

    def delete(self, relative_path: str | Path) -> bool:
        target = self.resolve(relative_path)
        if target == self._root:
            raise ValueError("Refusing to delete disk root")
        if target.is_file():
            target.unlink(missing_ok=True)
            return True
        if target.is_dir():
            shutil.rmtree(target)
            return True
        return False

    def url(self, relative_path: str | Path) -> str:
        if self.visibility != "public" or not self.url_prefix:
            raise PermissionError("Private storage disks cannot expose public URLs")
        key = self.normalize_key(relative_path)
        return f"{self.url_prefix}/{key}"

    def iter_files(self, relative_dir: str | Path = "") -> Iterator[tuple[str, Path]]:
        base = self.resolve(relative_dir)
        if not base.is_dir():
            return
        for item in sorted(base.rglob("*")):
            if item.is_symlink() or not item.is_file():
                continue
            resolved = item.resolve()
            if not resolved.is_relative_to(self._root):
                continue
            yield resolved.relative_to(self._root).as_posix(), resolved
