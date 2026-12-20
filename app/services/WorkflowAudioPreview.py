
"""CLIPTORA workflow audio inventory and secure playback.

Supports:
- Audio stored inside a workflow workspace.
- Audio stored inside storage/media.
- Existing opaque audio IDs embedded in node result JSON.
- MP3, WAV, M4A, FLAC, OGG and MKA.

The calling service must authorize the user, project and run.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any


AUDIO_TYPES = {
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
    ".mka": "audio/x-matroska",
}

_AUDIO_ID = re.compile(r"^[a-f0-9]{24}$")
_AUDIO_URL = re.compile(r"/audios/([a-f0-9]{24})(?:\?|$)")
_MAX_JSON_BYTES = 16 * 1024 * 1024
_MAX_AUDIO_FILES = 2000

from app.core.Config import PROJECT_ROOT
from app.workflows.storage.MediaStorage import media_root


def _allowed_roots(workspace: Path) -> list[Path]:
    """Find both workflow and project media storage folders."""
    workspace = Path(workspace).resolve()

    roots = [
        (workspace / "audio").resolve(),
    ]

    # Workspace layout:
    # <workflow_root>/{user_id}/{project_id}/runs/{run_id}
    try:
        if (
            workspace.parent.name == "runs"
            and workspace.name.isdigit()
            and workspace.parent.parent.name.isdigit()
            and workspace.parent.parent.parent.name.isdigit()
        ):
            run_id = workspace.name
            project_id = workspace.parent.parent.name
            user_id = workspace.parent.parent.parent.name

            run_media_audio = (
                media_root()
                / user_id
                / project_id
                / "workflow-runs"
                / run_id
                / "audio"
            ).resolve()
            roots.append(run_media_audio)

            legacy_media_audio = (
                PROJECT_ROOT
                / "storage"
                / "media"
                / user_id
                / project_id
                / "workflow-runs"
                / run_id
                / "audio"
            ).resolve()
            if legacy_media_audio != run_media_audio:
                roots.append(legacy_media_audio)
    except (ValueError, OSError):
        pass

    return roots


def _is_allowed(path: Path, roots: list[Path]) -> bool:
    target = path.resolve()

    return any(
        target.is_relative_to(root)
        for root in roots
    )


def _audio_files(roots: list[Path]) -> list[Path]:
    files: list[Path] = []
    seen: set[Path] = set()

    for root in roots:
        if not root.is_dir():
            continue

        for path in root.rglob("*"):
            if len(files) >= _MAX_AUDIO_FILES:
                return files

            if not path.is_file():
                continue

            if path.suffix.lower() not in AUDIO_TYPES:
                continue

            resolved = path.resolve()

            if resolved in seen:
                continue

            if not _is_allowed(resolved, roots):
                continue

            seen.add(resolved)
            files.append(resolved)

    return sorted(files, key=lambda p: str(p).lower())


def _read_json(path: Path) -> Any:
    try:
        if not path.is_file():
            return None

        if path.stat().st_size > _MAX_JSON_BYTES:
            return None

        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    except (OSError, UnicodeError, ValueError):
        return None


def _result_files(workspace: Path) -> list[Path]:
    """Locate persisted node outputs without reading binary files."""
    candidates: list[Path] = []

    if workspace.is_dir():
        candidates.extend(workspace.glob("*.json"))

        artifact_dir = workspace / "artifacts"
        if artifact_dir.is_dir():
            candidates.extend(artifact_dir.glob("*.json"))

    return sorted(set(candidates))


def _audio_entries(value: Any):
    """Walk known output containers, including Universal Items."""
    if isinstance(value, list):
        for item in value:
            yield from _audio_entries(item)
        return

    if not isinstance(value, dict):
        return

    if isinstance(value.get("url"), str) and (
        isinstance(value.get("path"), str)
        or isinstance(value.get("filename"), str)
    ):
        yield value

    for key in (
        "voiceovers",
        "audio_files",
        "audio_file",
        "voiceover",
        "clip_manifest",
        "groups",
        "items",
        "data",
        "json",
        "result",
        "output",
    ):
        child = value.get(key)

        if isinstance(child, (list, dict)):
            yield from _audio_entries(child)


def _entry_file(
    entry: dict,
    roots: list[Path],
    files_by_name: dict[str, list[Path]],
) -> Path | None:
    raw_path = entry.get("path")

    if isinstance(raw_path, str) and raw_path.strip():
        path = Path(raw_path).resolve()

        if (
            _is_allowed(path, roots)
            and path.is_file()
            and path.suffix.lower() in AUDIO_TYPES
        ):
            return path

    filename = entry.get("filename")

    if isinstance(filename, str):
        # Never treat user-provided filenames as paths.
        if Path(filename).name != filename:
            return None

        matches = files_by_name.get(filename.lower(), [])

        # Only resolve by filename when unambiguous.
        if len(matches) == 1:
            return matches[0]

    return None


def _fallback_id(path: Path, roots: list[Path]) -> str:
    """Stable ID for audio without a persisted public ID."""
    for index, root in enumerate(roots):
        if path.is_relative_to(root):
            relative = path.relative_to(root).as_posix()
            identity = f"{index}:{relative}".encode("utf-8")

            return hashlib.sha256(identity).hexdigest()[:24]

    raise ValueError("Audio file outside authorized roots")


def _generated_path_id(path: Path) -> str:
    """ID used by Edge TTS results created before inventory scanning.

    The path is never resolved from this ID. Callers still enumerate only
    files contained by the authorized run roots, then compare the digest.
    """
    return hashlib.sha256(
        str(path.resolve()).encode("utf-8")
    ).hexdigest()[:24]


def _category(path: Path) -> str:
    parts = {part.lower() for part in path.parts}

    if "voiceovers" in parts or "tts" in parts:
        return "voiceover"

    return "extracted"


def scan_run_audio(
    workspace: Path,
) -> list[tuple[dict[str, Any], Path]]:
    """
    Return [(public_info, absolute_path), ...].

    Existing opaque IDs from saved node outputs are preserved.
    Only files inside the authorized run's audio roots are exposed.
    """
    workspace = Path(workspace).resolve()
    roots = _allowed_roots(workspace)
    paths = _audio_files(roots)

    files_by_name: dict[str, list[Path]] = {}

    for path in paths:
        files_by_name.setdefault(
            path.name.lower(), []
        ).append(path)

    metadata: dict[Path, dict[str, Any]] = {}

    for result_file in _result_files(workspace):
        content = _read_json(result_file)

        for entry in _audio_entries(content):
            path = _entry_file(
                entry,
                roots,
                files_by_name,
            )

            if path is None:
                continue

            raw_url = entry.get("url", "")
            match = _AUDIO_URL.search(
                raw_url if isinstance(raw_url, str) else ""
            )

            existing = metadata.get(path, {})

            item = {
                **existing,
                "filename": path.name,
                "group_id": entry.get("group_id")
                    or existing.get("group_id"),
                "duration": entry.get("duration")
                    or existing.get("duration"),
                "text": entry.get("text")
                    or existing.get("text"),
                "status": entry.get("status")
                    or existing.get("status"),
            }

            if match:
                item["id"] = match.group(1)

            if result_file.stem not in (
                "run",
                "metadata",
                "manifest",
            ):
                item["node_id"] = result_file.stem

            metadata[path] = item

    inventory: list[tuple[dict[str, Any], Path]] = []
    seen_ids: set[str] = set()

    for path in paths:
        stored = metadata.get(path, {})
        file_id = stored.get("id")

        if not isinstance(file_id, str) or not _AUDIO_ID.fullmatch(file_id):
            file_id = _fallback_id(path, roots)

        if file_id in seen_ids:
            continue

        seen_ids.add(file_id)

        try:
            size = path.stat().st_size
        except OSError:
            continue

        category = _category(path)

        if stored.get("group_id"):
            category = "voiceover"

        info: dict[str, Any] = {
            "id": file_id,
            "name": path.stem,
            "filename": path.name,
            "category": category,
            "format": path.suffix.lstrip(".").lower(),
            "size_bytes": size,
            "group_id": stored.get("group_id"),
            "node_id": stored.get("node_id"),
            "mime_type": AUDIO_TYPES[path.suffix.lower()],
            "duration": stored.get("duration"),
            "text": stored.get("text"),
            "status": stored.get("status", "ready"),
        }

        inventory.append((info, path))

    return inventory


def get_audio_by_id(
    workspace: Path,
    file_id: str,
) -> tuple[dict[str, Any], Path] | None:
    """Resolve one opaque ID to a run-owned audio file."""
    if not isinstance(file_id, str):
        return None

    if not _AUDIO_ID.fullmatch(file_id):
        return None

    for info, path in scan_run_audio(workspace):
        if (
            info["id"] == file_id
            or _generated_path_id(path) == file_id
        ):
            return info, path

    return None


def refresh_audio_urls(
    value: Any,
    workspace: Path,
    project_id: int,
    run_id: int,
) -> Any:
    """Return an artifact copy with run-current audio URLs.

    Cached node outputs can be copied to a newer run while retaining the
    opaque ID derived from the old path.  Resolve entries only against the
    authorized run inventory, then replace their URL with the current ID.
    """
    inventory = scan_run_audio(workspace)
    if not inventory:
        return value

    by_path = {
        str(path.resolve()).lower(): info
        for info, path in inventory
    }
    by_name: dict[str, list[dict[str, Any]]] = {}

    for info, path in inventory:
        by_name.setdefault(path.name.lower(), []).append(info)

    base = (
        f"/api/v1/workflows/{project_id}/runs/{run_id}/audios"
    )

    def rewrite(current: Any) -> Any:
        if isinstance(current, list):
            return [rewrite(item) for item in current]

        if not isinstance(current, dict):
            return current

        result = {
            key: rewrite(child)
            for key, child in current.items()
        }

        raw_url = result.get("url")
        if not isinstance(raw_url, str) or not _AUDIO_URL.search(raw_url):
            return result

        match: dict[str, Any] | None = None
        raw_path = result.get("path")

        if isinstance(raw_path, str) and raw_path.strip():
            try:
                match = by_path.get(
                    str(Path(raw_path).resolve()).lower()
                )
            except (OSError, ValueError):
                match = None

        if match is None:
            filename = result.get("filename")
            if isinstance(filename, str) and Path(filename).name == filename:
                candidates = by_name.get(filename.lower(), [])
                if len(candidates) == 1:
                    match = candidates[0]

        if match is not None:
            result["url"] = f'{base}/{match["id"]}'

        return result

    return rewrite(value)
