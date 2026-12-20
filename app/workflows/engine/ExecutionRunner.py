
"""CLIPTORA workflow execution and verified database recovery."""

from __future__ import annotations

import json

from copy import deepcopy
from pathlib import Path
from typing import Any, Callable, Literal

from app.workflows.engine.Engine import run_graph
from app.workflows.storage.Reuse import (
    STEP_TARGET_KEY,
    _engine_fingerprint,
    _source_fingerprint,
    collect_reusable_outputs,
    rebase,
    seed_partial_media_caches,
    signature,
)
from app.workflows.storage.WorkflowArtifactStore import load_record
from app.workflows.engine.Validation import (
    execution_nodes,
    validate_workflow,
)


ExecutionMode = Literal[
    "fresh",
    "resume",
    "retry_failed",
    "from_node",
    "step",
]


def _without_step_markers(nodes: list[dict]) -> list[dict]:
    copied = deepcopy(nodes)

    for node in copied:
        cfg = dict(node.get("settings") or {})
        cfg.pop(STEP_TARGET_KEY, None)
        node["settings"] = cfg

    return copied


def _descendants(nodes: list[dict], target: str) -> set[str]:
    affected = {target}

    while True:
        added = {
            node["id"]
            for node in nodes
            if node["id"] not in affected
            and any(
                dep in affected
                for dep in node["depends_on"]
            )
        }

        if not added:
            break

        affected.update(added)

    return affected


def _ancestors(nodes: list[dict], target: str) -> set[str]:
    by_id = {
        node["id"]: node
        for node in nodes
    }

    pending = list(by_id[target]["depends_on"])
    found: set[str] = set()

    while pending:
        node_id = pending.pop()

        if node_id in found:
            continue

        found.add(node_id)
        pending.extend(
            by_id[node_id]["depends_on"]
        )

    return found


def _check_workspace(workspace: Path) -> Path:
    workspace = Path(workspace).resolve()

    if workspace.exists():
        if not workspace.is_dir():
            raise ValueError(
                "Execution workspace is not a directory"
            )

        if any(workspace.iterdir()):
            raise ValueError(
                "Execution workspace already contains files"
            )

    return workspace


def _restore_from_parent(
    *,
    nodes: list[dict],
    parent: Any,
    workspace: Path,
    source: Path | None,
    source_id: int | None,
    excluded: set[str],
) -> dict[str, dict]:
    if parent.source_id != source_id:
        raise ValueError(
            "Recovery source does not match previous run"
        )

    old_nodes = json.loads(parent.workflow_json)

    if not isinstance(old_nodes, list):
        raise ValueError(
            "Previous workflow snapshot is invalid"
        )

    old_by_id = {
        node["id"]: node
        for node in old_nodes
    }

    old_summary = json.loads(
        parent.results_json or "{}"
    )

    old_workspace = (
        workspace.parent / str(parent.id)
    ).resolve()

    source_fingerprint = _source_fingerprint(source)
    raw: dict[str, dict] = {}
    restored: dict[str, dict] = {}

    for node in nodes:
        node_id = node["id"]

        if node_id in excluded:
            continue

        old = old_by_id.get(node_id)

        if old is None or signature(node) != signature(old):
            continue

        if node.get("cache", True) is False:
            continue

        if node["type"] == "ai.agent":
            continue

        if any(
            dep not in raw
            for dep in node["depends_on"]
        ):
            continue

        if (
            old_summary.get(node_id, {}).get("state")
            != "completed"
        ):
            continue

        saved = load_record(
            run_id=int(parent.id),
            node_id=node_id,
        )

        if saved is None:
            continue

        artifact, stored_fingerprint = saved

        dependencies = {
            dep: raw[dep]
            for dep in node["depends_on"]
        }

        expected = _engine_fingerprint(
            old,
            dependencies,
            source_fingerprint,
        )

        if stored_fingerprint != expected:
            continue

        raw[node_id] = artifact

        value = rebase(
            artifact,
            old_workspace,
            workspace,
        )

        restored[node_id] = {
            "result": value,
            "run_id": int(parent.id),
        }

    return restored


def execute_workflow(
    *,
    nodes: list[dict],
    source: Path | None,
    workspace: Path,
    update: Callable[[int, str, dict], None],
    cancelled: Callable[[], bool],
    mode: ExecutionMode = "fresh",
    parent_run: Any | None = None,
    source_id: int | None = None,
    target_node_id: str | None = None,
    previous_runs: list[Any] | None = None,
) -> dict:
    valid_modes = {
        "fresh",
        "resume",
        "retry_failed",
        "from_node",
        "step",
    }

    if mode not in valid_modes:
        raise ValueError(
            f"Unsupported execution mode: {mode}"
        )

    recovery = mode in {
        "resume", "retry_failed", "from_node"
    }

    if recovery and parent_run is None:
        raise ValueError(
            f"{mode} requires a previous run"
        )

    if not recovery and parent_run is not None:
        raise ValueError(
            f"{mode} does not accept a parent run"
        )

    if mode in {"step", "from_node"}:
        if not target_node_id:
            raise ValueError(
                f"{mode} requires target_node_id"
            )
    elif target_node_id is not None:
        raise ValueError(
            f"{mode} does not accept target_node_id"
        )

    canonical = validate_workflow(
        _without_step_markers(nodes)
    )

    available_ids = {
        node["id"]
        for node in canonical
    }

    if (
        target_node_id is not None
        and target_node_id not in available_ids
    ):
        raise ValueError(
            f"Unknown target node: {target_node_id}"
        )

    workspace = _check_workspace(workspace)

    if mode == "fresh":
        return run_graph(
            canonical,
            source,
            workspace,
            update,
            cancelled,
            reused={},
        )

    if mode == "step":
        prepared = execution_nodes(
            canonical,
            target_node_id,
        )

        prepared = deepcopy(prepared)

        for node in prepared:
            if node["id"] == target_node_id:
                node["settings"] = {
                    **node["settings"],
                    STEP_TARGET_KEY: True,
                }

        reusable = collect_reusable_outputs(
            prepared,
            previous_runs or [],
            workspace,
            source_id,
            source=source,
        )

        seed_partial_media_caches(
            prepared,
            previous_runs or [],
            workspace,
            target_node_id=target_node_id,
        )

        return run_graph(
            prepared,
            source,
            workspace,
            update,
            cancelled,
            reused=reusable,
        )

    assert parent_run is not None

    affected = (
        _descendants(canonical, target_node_id)
        if mode == "from_node"
        else set()
    )

    reusable = _restore_from_parent(
        nodes=canonical,
        parent=parent_run,
        workspace=workspace,
        source=source,
        source_id=source_id,
        excluded=affected,
    )

    seed_partial_media_caches(
        canonical,
        [parent_run],
        workspace,
        target_node_id=(
            target_node_id
            if mode == "from_node"
            else None
        ),
    )

    if mode == "from_node":
        required = _ancestors(
            canonical,
            target_node_id,
        )

        missing = required - set(reusable)

        if missing:
            raise ValueError(
                "Start from Node requires verified upstream "
                "results. Missing: "
                + ", ".join(sorted(missing))
            )

    return run_graph(
        canonical,
        source,
        workspace,
        update,
        cancelled,
        reused=reusable,
    )
