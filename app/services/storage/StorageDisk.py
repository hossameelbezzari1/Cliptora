"""Laravel-style StorageDisk handle."""

from __future__ import annotations

import io
from pathlib import Path
from typing import BinaryIO, Iterator

from app.services.storage.Drivers.LocalDriver import BlobRecord, LocalDriver


class StorageDisk:
    """High-level interface for one logical storage disk."""

    def __init__(self, name: str, driver: LocalDriver) -> None:
        self.name = name
        self._driver = driver

    @property
    def root(self) -> Path:
        return self._driver.root

    @property
    def visibility(self) -> str:
        return self._driver.visibility

    def path(self, relative_path: str | Path = "") -> Path:
        return self._driver.resolve(relative_path)

    def ensure_dir(self, relative_path: str | Path = "") -> Path:
        target = self._driver.resolve(relative_path)
        target.mkdir(parents=True, exist_ok=True)
        return target

    def put(self, relative_path: str | Path, content: bytes | str) -> Path:
        return self._driver.put(relative_path, content)

    def put_stream(
        self,
        relative_path: str | Path,
        stream: BinaryIO,
        *,
        max_bytes: int | None = None,
        allow_empty: bool = True,
    ) -> tuple[Path, int, str]:
        return self._driver.put_stream(
            relative_path,
            stream,
            max_bytes=max_bytes,
            allow_empty=allow_empty,
        )

    def put_blob(
        self,
        content_or_stream: bytes | BinaryIO,
        *,
        max_bytes: int | None = None,
    ) -> BlobRecord:
        stream = (
            io.BytesIO(content_or_stream)
            if isinstance(content_or_stream, (bytes, bytearray))
            else content_or_stream
        )
        return self._driver.put_blob_stream(stream, max_bytes=max_bytes)

    def get(self, relative_path: str | Path) -> bytes:
        return self._driver.get(relative_path)

    def open(self, relative_path: str | Path) -> BinaryIO:
        return self._driver.open_read(relative_path)

    def exists(self, relative_path: str | Path) -> bool:
        return self._driver.exists(relative_path)

    def is_file(self, relative_path: str | Path) -> bool:
        return self._driver.is_file(relative_path)

    def size(self, relative_path: str | Path) -> int:
        return self._driver.size(relative_path)

    def sha256(self, relative_path: str | Path) -> str:
        return self._driver.sha256(relative_path)

    def delete(self, relative_path: str | Path) -> bool:
        return self._driver.delete(relative_path)

    def url(self, relative_path: str | Path) -> str:
        return self._driver.url(relative_path)

    def files(self, relative_dir: str | Path = "") -> Iterator[tuple[str, Path]]:
        return self._driver.iter_files(relative_dir)
