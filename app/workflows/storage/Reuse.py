
"""CLIPTORA verified reuse of database-backed workflow outputs.

Node payloads and fingerprints come exclusively from MySQL. Media files
referenced by those payloads are copied into the new run when required.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil

from pathlib import Path
from typing import Any

from app.workflows.storage.MediaStorage import run_media_dir
from app.workflows.storage.WorkflowArtifactStore import load_record

STEP_TARGET_KEY = "__cliptora_execute_step_target"


def without_step_markers(nodes: list[dict]) -> list[dict]:
    """Remove run-local Execute Step markers from a recovered graph."""

    cleaned = []

    for node in nodes:
        settings = node.get("settings")

        if not isinstance(settings, dict) or STEP_TARGET_KEY not in settings:
            cleaned.append(node)
            continue

        cleaned.append({
            **node,
            "settings": {
                key: value
                for key, value in settings.items()
                if key != STEP_TARGET_KEY
            },
        })

    return cleaned


MAX_FILE_BYTES = 1024 * 1024 * 1024

REUSABLE_TYPES = frozenset({
    "core.manual_trigger",
    "core.schedule_trigger",
    "core.video_source",
    "media.probe",
    "audio.extract",
    "audio.transcribe",
})

BROWSER_CONFIGURATION_TYPES = frozenset({
    "browser.commands",
    "browser.mouse",
    "browser.keyboard",
    "browser.inspector",
    "browser.screenshot",
    "browser.gemini_vision",
    "browser.verification",
    "browser.error_handler",
    "browser.download",
    "browser.live_preview",
    "browser.close",
})

PARTIAL_MEDIA_CACHES = {
    "audio.edge_tts_groups": Path("audio") / "voiceovers",
}


def signature(node: dict) -> dict:
    settings = node.get("settings")

    if isinstance(settings, dict):
        settings = {
            key: value
            for key, value in settings.items()
            if key != STEP_TARGET_KEY
        }

    return {
        key: settings if key == "settings" else node.get(key)
        for key in (
            "id",
            "type",
            "depends_on",
            "settings",
            "when",
            "cache",
        )
    }


def _source_fingerprint(
    source: Path | None,
) -> dict | None:
    if source is None:
        return None

    resolved = Path(source).resolve()
    stat = resolved.stat()

    return {
        "path": str(source),
        "size": stat.st_size,
        "mtime": stat.st_mtime_ns,
    }


def _engine_fingerprint(
    node: dict,
    deps: dict,
    source_info: dict | None,
) -> str:
    payload = {
        "node": node,
        "deps": deps,
        "source": source_info,
    }

    return hashlib.sha256(
        json.dumps(
            payload,
            sort_keys=True,
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()


def _old_workspace(
    new_workspace: Path,
    run_id: int,
) -> Path:
    runs_dir = new_workspace.resolve().parent
    old_dir = (runs_dir / str(int(run_id))).resolve()

    if (
        old_dir == new_workspace.resolve()
        or not old_dir.is_relative_to(runs_dir)
    ):
        raise ValueError("Invalid previous workflow run")

    return old_dir


def _copy_run_file(
    source: Path,
    origin: Path,
    destination: Path,
) -> str:
    if source.is_symlink() or not source.is_file():
        raise ValueError(
            "Referenced previous media file is missing"
        )

    size = source.stat().st_size

    if not 0 < size <= MAX_FILE_BYTES:
        raise ValueError("Referenced media file exceeds limits")

    relative = source.relative_to(origin)
    target = (destination / relative).resolve()

    if not target.is_relative_to(destination):
        raise ValueError("Unsafe reused media destination")

    target.parent.mkdir(parents=True, exist_ok=True)

    if target.exists():
        if (
            target.is_symlink()
            or not target.is_file()
            or target.stat().st_size != size
        ):
            raise ValueError("Invalid reused media destination")
    else:
        shutil.copy2(source, target)

    return str(target)


def _rewrite_media(
    value: Any,
    old_dir: Path,
    new_dir: Path,
    old_run_id: int,
    new_run_id: int,
) -> Any:
    if isinstance(value, dict):
        rewritten = {
            key: _rewrite_media(
                item,
                old_dir,
                new_dir,
                old_run_id,
                new_run_id,
            )
            for key, item in value.items()
        }

        # Cached Edge-TTS artifacts contain both a rebased absolute path and
        # an opaque URL whose ID was derived from the old absolute path. Keep
        # those two fields synchronized after copying media into the new run.
        path_value = rewritten.get("path")
        url_value = rewritten.get("url")
        if (
            isinstance(path_value, str)
            and Path(path_value).is_absolute()
            and isinstance(url_value, str)
            and re.search(r"/audios/[a-f0-9]{24}(?:\?|$)", url_value)
        ):
            file_id = hashlib.sha256(
                str(Path(path_value).resolve()).encode("utf-8")
            ).hexdigest()[:24]
            rewritten["url"] = re.sub(
                r"(?<=/audios/)[a-f0-9]{24}(?=\?|$)",
                file_id,
                url_value,
                count=1,
            )

        return rewritten

    if isinstance(value, list):
        return [
            _rewrite_media(
                item,
                old_dir,
                new_dir,
                old_run_id,
                new_run_id,
            )
            for item in value
        ]

    if not isinstance(value, str):
        return value

    if value.startswith("/api/v1/workflows/"):
        old_token = f"/runs/{old_run_id}/"
        new_token = f"/runs/{new_run_id}/"

        return value.replace(old_token, new_token, 1)

    candidate = Path(value)

    if not candidate.is_absolute():
        return value

    resolved = candidate.resolve()

    old_media = run_media_dir(old_dir).resolve()
    new_media = run_media_dir(new_dir).resolve()

    for origin, destination in (
        (old_media, new_media),
        (old_dir.resolve(), new_dir.resolve()),
    ):
        if resolved.is_relative_to(origin):
            return _copy_run_file(
                resolved, origin, destination
            )

    return value


def rebase(
    value: Any,
    old_dir: Path,
    new_dir: Path,
) -> Any:
    old_dir = Path(old_dir).resolve()
    new_dir = Path(new_dir).resolve()

    return _rewrite_media(
        value,
        old_dir,
        new_dir,
        int(old_dir.name),
        int(new_dir.name),
    )


def seed_partial_media_caches(
    nodes: list[dict],
    previous_runs: list[Any],
    workspace: Path,
    target_node_id: str | None = None,
) -> dict[str, int]:
    """Copy verified partial media caches into a recovery run.

    Node outputs still come exclusively from MySQL. These files are
    only synthesis checkpoints; the target node revalidates every
    metadata signature and media duration before reuse.
    """
    workspace = Path(workspace).resolve()
    current = {
        node["id"]: node
        for node in nodes
        if (
            isinstance(node, dict)
            and isinstance(node.get("id"), str)
            and node.get("type") in PARTIAL_MEDIA_CACHES
            and (
                target_node_id is None
                or node.get("id") == target_node_id
            )
        )
    }

    copied = {node_id: 0 for node_id in current}

    if not current:
        return copied

    new_media = run_media_dir(workspace).resolve()

    for previous in previous_runs:
        try:
            old_nodes = json.loads(previous.workflow_json)

            if not isinstance(old_nodes, list):
                continue

            old_by_id = {
                node["id"]: node
                for node in old_nodes
                if (
                    isinstance(node, dict)
                    and isinstance(node.get("id"), str)
                )
            }
            old_workspace = _old_workspace(
                workspace,
                int(previous.id),
            )
            old_media = run_media_dir(old_workspace).resolve()
        except (KeyError, OSError, TypeError, ValueError):
            continue

        for node_id, node in current.items():
            old_node = old_by_id.get(node_id)

            if (
                old_node is None
                or signature(node) != signature(old_node)
            ):
                continue

            relative = PARTIAL_MEDIA_CACHES[node["type"]]
            source = (old_media / relative).resolve()
            destination = (new_media / relative).resolve()

            if (
                not source.is_relative_to(old_media)
                or not destination.is_relative_to(new_media)
                or not source.is_dir()
            ):
                continue

            destination.mkdir(parents=True, exist_ok=True)

            for metadata in source.glob("*.group.json"):
                group_id = metadata.name.removesuffix(
                    ".group.json"
                )

                if not re.fullmatch(
                    r"[A-Za-z0-9_-]{1,120}",
                    group_id,
                ):
                    continue

                audio = source / f"{group_id}.mp3"
                target_audio = destination / audio.name
                target_metadata = destination / metadata.name

                if target_audio.exists() or target_metadata.exists():
                    continue

                try:
                    _copy_run_file(
                        audio,
                        old_media,
                        new_media,
                    )
                    _copy_run_file(
                        metadata,
                        old_media,
                        new_media,
                    )
                except (OSError, ValueError):
                    target_audio.unlink(missing_ok=True)
                    target_metadata.unlink(missing_ok=True)
                    continue

                copied[node_id] += 1

    return copied


def _verified_previous_output(
    *,
    run_id: int,
    node_id: str,
) -> tuple[dict, str | None] | None:
    """Read a node payload and fingerprint exclusively from MySQL."""
    return load_record(
        run_id=run_id,
        node_id=node_id,
    )


def _candidate(
    current_nodes: list[dict],
    previous: Any,
    workspace: Path,
    source_id: int | None,
    source_info: dict | None,
    target_id: str | None,
) -> tuple[dict, dict]:
    available: dict[str, tuple] = {}
    reasons: dict[str, str] = {}
    raw_outputs: dict[str, dict] = {}

    if previous.source_id != source_id:
        return available, reasons

    try:
        old_nodes = json.loads(previous.workflow_json)

        if not isinstance(old_nodes, list):
            return available, reasons

        old_by_id = {
            node["id"]: node
            for node in old_nodes
            if isinstance(node, dict)
            and isinstance(node.get("id"), str)
        }

        old_dir = _old_workspace(
            workspace, previous.id
        )

    except (TypeError, ValueError, KeyError, OSError):
        return available, reasons

    try:
        old_summary = json.loads(
            previous.results_json or "{}"
        )
    except (TypeError, ValueError):
        old_summary = {}

    for node in current_nodes:
        node_id = node["id"]

        if node_id == target_id:
            continue

        if (
            target_id is None
            and node["type"] not in REUSABLE_TYPES
        ):
            continue

        old_node = old_by_id.get(node_id)

        if old_node is None:
            reasons[node_id] = "node missing in older run"
            continue

        if (
            target_id is None
            and (
                node.get("cache", True) is False
                or old_node.get("cache", True) is False
            )
        ):
            reasons[node_id] = "cache disabled"
            continue

        if signature(node) != signature(old_node):
            reasons[node_id] = "node configuration changed"
            continue

        if (
            old_summary.get(node_id, {}).get("state")
            != "completed"
        ):
            reasons[node_id] = (
                "node did not complete in previous run"
            )
            continue

        if any(
            dep not in raw_outputs
            for dep in node["depends_on"]
        ):
            reasons[node_id] = (
                "dependency output unavailable"
            )
            continue

        saved = _verified_previous_output(
            run_id=int(previous.id),
            node_id=node_id,
        )

        if saved is None:
            reasons[node_id] = (
                "database artifact/checkpoint missing"
            )
            continue

        artifact, recorded = saved

        deps = {
            dep: raw_outputs[dep]
            for dep in node["depends_on"]
        }

        expected = _engine_fingerprint(
            old_node, deps, source_info
        )

        if recorded != expected:
            reasons[node_id] = (
                "SHA256 mismatch: source, settings "
                "or upstream data changed"
            )
            continue

        raw_outputs[node_id] = artifact

        available[node_id] = (
            artifact,
            old_dir,
            int(previous.id),
        )

    return available, reasons


def collect_reusable_outputs(
    current_nodes: list[dict],
    previous_runs: list[Any],
    workspace: Path,
    source_id: int | None,
    source: Path | None = None,
) -> dict[str, dict]:
    """Restore compatible database artifacts for the execution engine.

    Missing or changed upstream nodes are intentionally omitted so the
    engine can execute them before the requested step.
    """
    workspace = Path(workspace).resolve()

    targets = [
        node["id"]
        for node in current_nodes
        if (
            (node.get("settings") or {}).get(
                STEP_TARGET_KEY
            ) is True
        )
    ]

    if len(targets) > 1:
        raise ValueError(
            "Execute Step has more than one target"
        )

    target_id = targets[0] if targets else None

    source_info = _source_fingerprint(source)

    if source_id is not None and source_info is None:
        raise ValueError("Workflow video source missing")

    required = {
        node["id"]
        for node in current_nodes
        if node["id"] != target_id
    }

    selected: dict[str, tuple] = {}
    best_count = -1

    for previous in previous_runs:
        candidate, _ = _candidate(
            current_nodes,
            previous,
            workspace,
            source_id,
            source_info,
            target_id,
        )

        if len(candidate) > best_count:
            selected = candidate
            best_count = len(candidate)

        if target_id is not None and required.issubset(
            selected.keys()
        ):
            break

    if target_id is not None:
        by_id = {
            node["id"]: node
            for node in current_nodes
        }

        target = by_id[target_id]

        if target["type"] in (
            "browser.playwright",
            "browser.selenium",
            "browser.bot",
        ):
            for dep in target["depends_on"]:
                helper = by_id.get(dep)

                if (
                    helper
                    and helper["type"] in BROWSER_CONFIGURATION_TYPES
                    and not helper["depends_on"]
                ):
                    selected[dep] = (
                        {
                            "attachment_type": helper["type"].removeprefix(
                                "browser."
                            ),
                            "config": dict(
                                helper.get("settings") or {}
                            ),
                            "status": "configured",
                        },
                        workspace,
                        None,
                    )

        main_consumers = {
            dep
            for node in current_nodes
            for dep in node["depends_on"]
            if (
                (node.get("settings") or {}).get(
                    "__cliptora_ui_target_handles"
                ) or {}
            ).get(dep) not in (
                "chat_model", "memory", "tool"
            )
        }

        for agent in current_nodes:
            if agent["type"] != "ai.agent":
                continue

            handles = (
                (agent.get("settings") or {}).get(
                    "__cliptora_ui_target_handles"
                ) or {}
            )

            for dep, port in handles.items():
                helper = by_id.get(dep)

                if helper is None or dep in main_consumers:
                    continue

                if (
                    port == "tool"
                    and helper["type"] == "browser.playwright"
                ):
                    selected[dep] = (
                        {
                            "agent_tool": "browser.playwright",
                            "configured": True,
                        },
                        workspace,
                        None,
                    )

                if (
                    agent["id"] == target_id
                    and port == "chat_model"
                    and helper["type"] == "ai.chat_model"
                    and not helper["depends_on"]
                ):
                    cfg = helper.get("settings") or {}
                    provider = str(
                        cfg.get("provider") or "openai"
                    ).lower()

                    if provider not in (
                        "openai", "gemini", "ollama"
                    ):
                        raise ValueError(
                            f"Unsupported provider: {provider}"
                        )

                    default_model = {
                        "openai": "gpt-5.5",
                        "gemini": "gemini-2.5-flash",
                        "ollama": "gemma3",
                    }[provider]

                    selected[dep] = (
                        {
                            "chat_model": {
                                "provider": provider,
                                "model": str(
                                    cfg.get("model")
                                    or default_model
                                ),
                                "reasoning_effort": str(
                                    cfg.get(
                                        "reasoning_effort"
                                    ) or "medium"
                                ),
                                "credential_id": cfg.get(
                                    "credential_id"
                                ),
                            }
                        },
                        workspace,
                        None,
                    )

    result: dict[str, dict] = {}

    for node in current_nodes:
        node_id = node["id"]
        saved = selected.get(node_id)

        if saved is None:
            continue

        artifact, old_dir, previous_id = saved

        try:
            value = (
                artifact
                if previous_id is None
                else rebase(
                    artifact,
                    old_dir,
                    workspace,
                )
            )
        except (OSError, ValueError) as exc:
            if target_id is not None:
                raise ValueError(
                    f"Cannot restore {node_id}: {exc}"
                ) from exc

            return {}

        result[node_id] = {
            "result": value,
            "run_id": previous_id,
        }

    return result
