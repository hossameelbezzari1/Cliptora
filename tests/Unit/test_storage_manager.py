"""Unit tests for the centralized Laravel-style StorageManager and StorageCleaner."""

from __future__ import annotations

import io
import os
import time
from pathlib import Path

import pytest

from app.services.storage import Storage, StorageCleaner, resolve_stored_path


def test_storage_disks_crud_streaming_and_visibility(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("CLIPTORA_STORAGE_ROOT", str(tmp_path))
    monkeypatch.delenv("CLIPTORA_MEDIA_ROOT", raising=False)
    monkeypatch.delenv("CLIPTORA_WORKFLOW_ROOT", raising=False)

    projects = Storage.disk("projects")
    saved = projects.put("1/42/exports/clip.txt", b"hello-cliptora")
    assert saved.is_file()
    assert projects.exists("1/42/exports/clip.txt")
    assert projects.size("1/42/exports/clip.txt") == 14
    assert projects.get("1/42/exports/clip.txt") == b"hello-cliptora"

    # Private disks must never emit public URLs.
    with pytest.raises(PermissionError):
        projects.url("1/42/exports/clip.txt")

    # Public disk exposes /storage/... URLs.
    public = Storage.disk("public")
    public.put("avatars/u1.png", b"png-bytes")
    assert public.url("avatars/u1.png") == "/storage/avatars/u1.png"

    # Streaming writes enforce max_bytes atomically without leaving partial files.
    with pytest.raises(ValueError, match="limit"):
        projects.put_stream("1/42/too_big.bin", io.BytesIO(b"x" * 64), max_bytes=32)
    assert not projects.exists("1/42/too_big.bin")

    assert projects.delete("1/42/exports/clip.txt") is True
    assert not projects.exists("1/42/exports/clip.txt")


def test_storage_blocks_path_traversal_and_absolute_keys(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("CLIPTORA_STORAGE_ROOT", str(tmp_path))
    disk = Storage.disk("local")
    for bad in ("../escape.txt", "a/../../escape.txt", "/etc/passwd", "C:/Windows/win.ini", "bad\x00name"):
        with pytest.raises(ValueError):
            disk.path(bad)


def test_cas_blob_deduplication(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("CLIPTORA_STORAGE_ROOT", str(tmp_path))
    monkeypatch.delenv("CLIPTORA_BLOBS_ROOT", raising=False)

    blobs = Storage.disk("blobs")
    first = blobs.put_blob(b"identical-media-payload")
    second = blobs.put_blob(b"identical-media-payload")

    assert first.deduplicated is False
    assert second.deduplicated is True
    assert first.sha256 == second.sha256
    assert first.path == second.path
    assert first.path.read_bytes() == b"identical-media-payload"


def test_legacy_path_remapping_preserves_existing_db_references(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("CLIPTORA_STORAGE_ROOT", str(tmp_path))
    monkeypatch.delenv("CLIPTORA_MEDIA_ROOT", raising=False)

    target = Storage.disk("projects").put("1/5/video.mp4", b"mp4-content")
    legacy_windows = r"C:\xampp\htdocs\CLIPTORA\storage\media\1\5\video.mp4"
    legacy_docker = "/workspace/storage/media/1/5/video.mp4"

    assert resolve_stored_path(legacy_windows) == target
    assert resolve_stored_path(legacy_docker) == target
    assert resolve_stored_path("projects:1/5/video.mp4") == target


def test_storage_cleaner_dry_run_and_protected_prefixes(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("CLIPTORA_STORAGE_ROOT", str(tmp_path))

    temp = Storage.disk("temp")
    old_file = temp.put("uploads/old.tmp", b"12345")
    protected_file = temp.put("processing/active_run/work.tmp", b"99999")
    fresh_file = temp.put("uploads/fresh.tmp", b"abc")

    stale_ts = time.time() - 72 * 3600
    os.utime(old_file, (stale_ts, stale_ts))
    os.utime(protected_file, (stale_ts, stale_ts))

    cleaner = StorageCleaner()
    preview = cleaner.clean_disk(
        "temp",
        max_age_hours=24,
        protected_prefixes={"processing/active_run"},
        dry_run=True,
    )
    assert preview.eligible_files == 1
    assert preview.deleted_files == 0
    assert old_file.is_file()

    executed = cleaner.clean_disk(
        "temp",
        max_age_hours=24,
        protected_prefixes={"processing/active_run"},
        dry_run=False,
    )
    assert executed.deleted_files == 1
    assert not old_file.exists()
    assert protected_file.is_file()
    assert fresh_file.is_file()

    with pytest.raises(ValueError):
        cleaner.clean_disk("projects", dry_run=True)
