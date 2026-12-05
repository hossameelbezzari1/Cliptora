
"""Explicit, verified reuse of one previous CLIPTORA execution.

A caller must authorize parent ownership before calling recovery_outputs.
No historical run is selected automatically; nothing is deleted or changed.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from app.workflows.storage.Reuse import (
    _candidate,
    _source_fingerprint,
    rebase,
)


RecoveryMode = Literal[
    "fresh",
    "resume",
    "retry_failed",
    "from_node",
]

_TERMINAL_STATES = frozenset({
    "completed",
    "failed",
    "cancelled",
})


def _completed_nodes(parent: Any) -> set[str]:
    try:
        report = json.loads(
            parent.results_json or "{}"
        )
    except (TypeError, ValueError):
        return set()

    if not isinstance(report, dict):
        return set()

    return {
        node_id
        for node_id, entry in report.items()
        if (
            isinstance(node_id, str)
            and isinstance(entry, dict)
            and entry.get("state") == "completed"
            and entry.get("artifact") is True
        )
    }


def _descendants(
    nodes: list[dict],
    target: str,
) -> set[str]:
    affected = {target}

    while True:
        added = {
            node["id"]
            for node in nodes
            if (
                node["id"] not in affected
                and any(
                    dep in affected
                    for dep in node["depends_on"]
                )
            )
        }

        if not added:
            return affected

        affected.update(added)


def _ancestors(
    nodes: list[dict],
    target: str,
) -> set[str]:
    graph = {
        node["id"]: node["depends_on"]
        for node in nodes
    }

    result: set[str] = set()
    pending = list(graph[target])

    while pending:
        node_id = pending.pop()

        if node_id not in result:
            result.add(node_id)
            pending.extend(graph[node_id])

    return result


def _invalid_qwen_result(
    node: dict,
    artifact: dict,
) -> bool:
    if node.get("type") != "ai.qwen_local":
        return False

    parsed = artifact.get("json")
    raw = artifact.get("text")

    if parsed in ({}, []):
        return True

    return (
        isinstance(raw, str)
        and raw.strip() in {"", "{}", "[]"}
    )


def recovery_outputs(
    *,
    mode: RecoveryMode,
    nodes: list[dict],
    parent: Any | None,
    workspace: Path,
    source_id: int | None,
    source: Path | None,
    target_node_id: str | None = None,
) -> dict[str, dict]:
    """
    Rebase verified artifacts to a new workspace.

    Uses the original Reuse._candidate contract
    and its SHA256 checkpoint verification.

    Parent ownership must already be verified
    by the API or the worker.
    """

    if mode == "fresh":
        if (
            parent is not None
            or target_node_id is not None
        ):
            raise ValueError(
                "Fresh does not accept parent or target"
            )

        return {}

    if mode not in {
        "resume",
        "retry_failed",
        "from_node",
    }:
        raise ValueError(
            f"Unsupported recovery mode: {mode}"
        )

    if parent is None:
        raise ValueError(
            f"{mode} requires an explicit previous run"
        )

    if parent.state not in _TERMINAL_STATES:
        raise ValueError(
            "Cannot recover a still-active execution"
        )

    if parent.source_id != source_id:
        raise ValueError(
            "Source differs from the previous execution"
        )

    if (
        mode == "retry_failed"
        and parent.state not in {
            "failed",
            "cancelled",
        }
    ):
        raise ValueError(
            "Retry Failed requires failed/cancelled parent"
        )

    node_ids = {
        node["id"]
        for node in nodes
    }

    if mode == "from_node":
        if (
            not target_node_id
            or target_node_id not in node_ids
        ):
            raise ValueError(
                "Start from Node requires a valid node"
            )

    elif target_node_id is not None:
        raise ValueError(
            f"{mode} does not accept target_node_id"
        )

    if source_id is not None and source is None:
        raise ValueError(
            "Source media is not available"
        )

    source_info = _source_fingerprint(source)

    # A non-existent target ID makes _candidate
    # verify all eligible node types, including
    # nodes with their normal cache flag disabled.
    candidates, reasons = _candidate(
        nodes,
        parent,
        Path(workspace).resolve(),
        source_id,
        source_info,
        "__cliptora_restore_all__",
    )

    completed = _completed_nodes(parent)

    allowed = completed.intersection(candidates)

    # Qwen's empty JSON must never be treated as
    # a valid completed result for recovery.
    for node in nodes:
        node_id = node["id"]

        if (
            node_id in allowed
            and _invalid_qwen_result(
                node,
                candidates[node_id][0],
            )
        ):
            allowed.remove(node_id)

    if mode == "from_node":
        allowed.difference_update(
            _descendants(
                nodes,
                target_node_id or "",
            )
        )

    # Iterative dependency invalidation.
    # This remains correct even if the input
    # node array is not topologically ordered.
    while True:
        invalid = {
            node["id"]
            for node in nodes
            if (
                node["id"] in allowed
                and any(
                    dep not in allowed
                    for dep in node["depends_on"]
                )
            )
        }

        if not invalid:
            break

        allowed.difference_update(invalid)

    if mode == "from_node":
        missing = (
            _ancestors(
                nodes,
                target_node_id or "",
            )
            - allowed
        )

        if missing:
            details = "; ".join(
                (
                    f"{node_id}: "
                    f"{reasons.get(node_id, 'not completed or invalid')}"
                )
                for node_id in sorted(missing)
            )

            raise ValueError(
                "Verified upstream outputs unavailable: "
                f"{details}"
            )

    result: dict[str, dict] = {}

    for node in nodes:
        node_id = node["id"]

        if node_id not in allowed:
            continue

        artifact, old_dir, previous_id = (
            candidates[node_id]
        )

        result[node_id] = {
            "result": rebase(
                artifact,
                old_dir,
                Path(workspace).resolve(),
            ),
            "run_id": previous_id,
        }

    return result
