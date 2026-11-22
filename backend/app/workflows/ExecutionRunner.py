
"""CLIPTORA workflow execution with verified recovery.

The original Engine.py owns execution, loops, retries, progress,
artifact generation and SHA256 checkpoints.

This runner never modifies cache flags or fabricates checkpoints.
"""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any, Callable, Literal

from app.workflows.Engine import run_graph
from app.workflows.ExecutionRecovery import recovery_outputs
from app.workflows.Reuse import (
    STEP_TARGET_KEY,
    collect_reusable_outputs,
)
from app.workflows.Validation import (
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


def _descendants(
    nodes: list[dict],
    target_id: str,
) -> set[str]:
    affected = {target_id}

    while True:
        additions = {
            node["id"]
            for node in nodes
            if (
                node["id"] not in affected
                and any(
                    dependency in affected
                    for dependency in node["depends_on"]
                )
            )
        }

        if not additions:
            return affected

        affected.update(additions)


def _ancestors(
    nodes: list[dict],
    target_id: str,
) -> set[str]:
    graph = {
        node["id"]: node["depends_on"]
        for node in nodes
    }

    found: set[str] = set()
    pending = list(graph[target_id])

    while pending:
        current = pending.pop()

        if current in found:
            continue

        found.add(current)
        pending.extend(graph[current])

    return found


def _without_step_markers(
    nodes: list[dict],
) -> list[dict]:
    result = deepcopy(nodes)

    for node in result:
        settings = dict(node.get("settings") or {})
        settings.pop(STEP_TARGET_KEY, None)
        node["settings"] = settings

    return result


def _filter_reusable(
    nodes: list[dict],
    restored: dict[str, dict],
) -> dict[str, dict]:
    """Do not reuse cache-disabled nodes or their descendants.

    Engine.py checks node.cache before accepting a reused output.
    Keeping its original value preserves authentic SHA256 fingerprints.

    If a dependency is re-executed, downstream results must not
    be reused based on the old dependency output.
    """

    eligible = {
        node_id
        for node_id in restored
    }

    changed = True

    while changed:
        changed = False

        for node in nodes:
            node_id = node["id"]

            if node_id not in eligible:
                continue

            if node.get("cache", True) is False:
                eligible.remove(node_id)
                changed = True
                continue

            if node["type"] == "ai.agent":
                eligible.remove(node_id)
                changed = True
                continue

            if any(
                dependency not in eligible
                for dependency in node["depends_on"]
            ):
                eligible.remove(node_id)
                changed = True

    return {
        node_id: restored[node_id]
        for node_id in eligible
    }


def _check_workspace(
    workspace: Path,
) -> Path:
    workspace = Path(workspace).resolve()

    # Every execution has a unique run ID and directory.
    # A nonempty directory could contain local cached outputs.
    # Never erase it or silently reuse its data.
    if workspace.exists():
        if not workspace.is_dir():
            raise ValueError(
                "Execution workspace is not a directory"
            )

        if any(workspace.iterdir()):
            raise ValueError(
                "Execution workspace already contains files. "
                "Create a new WorkflowRun instead of reusing "
                "an existing execution directory."
            )

    return workspace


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
    """Execute a new run with an explicit cache policy.

    The caller is responsible for checking ownership of:
    workflow, project, user, parent run and media source.

    A separate, initially empty workspace is mandatory.
    """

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

    is_recovery = mode in {
        "resume",
        "retry_failed",
        "from_node",
    }

    if is_recovery and parent_run is None:
        raise ValueError(
            f"{mode} requires an explicit parent run"
        )

    if not is_recovery and parent_run is not None:
        raise ValueError(
            f"{mode} does not accept a parent run"
        )

    if mode in {"from_node", "step"}:
        if not target_node_id:
            raise ValueError(
                f"{mode} requires target_node_id"
            )
    elif target_node_id is not None:
        raise ValueError(
            f"{mode} does not accept target_node_id"
        )

    # Validation preserves dependency order.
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
        # No prior outputs are provided.
        # The new workspace has no local cache.
        return run_graph(
            canonical,
            source,
            workspace,
            update,
            cancelled,
            reused={},
        )

    if mode == "step":
        subset = execution_nodes(
            canonical,
            target_node_id,
        )

        prepared = deepcopy(subset)

        for node in prepared:
            if node["id"] == target_node_id:
                node["settings"] = {
                    **node["settings"],
                    STEP_TARGET_KEY: True,
                }

        # Keep Engine's existing strict Execute Step behavior.
        verified = collect_reusable_outputs(
            prepared,
            previous_runs or [],
            workspace,
            source_id,
            source=source,
        )

        return run_graph(
            prepared,
            source,
            workspace,
            update,
            cancelled,
            reused=verified,
        )

    restored = recovery_outputs(
        mode=mode,
        nodes=canonical,
        parent=parent_run,
        workspace=workspace,
        source_id=source_id,
        source=source,
        target_node_id=target_node_id,
    )

    if mode == "from_node":
        affected = _descendants(
            canonical,
            target_node_id,
        )

        restored = {
            node_id: value
            for node_id, value in restored.items()
            if node_id not in affected
        }

    # Leave the original node cache settings untouched.
    verified = _filter_reusable(
        canonical,
        restored,
    )

    if mode == "from_node":
        required = _ancestors(
            canonical,
            target_node_id,
        )

        missing = required - set(verified)

        if missing:
            raise ValueError(
                "Start from Node requires verified, reusable "
                "upstream outputs. Missing: "
                + ", ".join(sorted(missing))
            )

    return run_graph(
        canonical,
        source,
        workspace,
        update,
        cancelled,
        reused=verified,
    )
