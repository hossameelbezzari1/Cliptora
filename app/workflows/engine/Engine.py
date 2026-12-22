
"""CLIPTORA native workflow engine with MySQL node artifacts."""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import time
import os

from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from app.core.AppLogging import configure_logging
from app.workflows.storage.WorkflowArtifactStore import (
    load_record,
    save_artifact,
)
from app.services.telegram.ConversationManager import (
    ConversationCancelled,
    ConversationPending,
)

logger = logging.getLogger("cliptora.workflows.engine")

_TRANSIENT_CODES = re.compile(
    r"(?:http(?:\s+status)?|status|code)[\s:()#-]*"
    r"(408|425|429|500|502|503|504)\b",
    re.IGNORECASE,
)

_TRANSIENT_MARKERS = (
    "high demand",
    "temporarily unavailable",
    "temporary failure",
    "too many requests",
    "rate limit",
    "request timeout",
    "timed out",
    "timeout",
    "cannot reach",
    "cannot connect",
    "connection timed out",
    "connection reset",
    "connection refused",
    "remote end closed connection",
    "urlerror",
    "dns failure",
    "name resolution",
    "service unavailable",
    "bad gateway",
    "gateway timeout",
)

_TRANSIENT_ERRORS = {
    "ConnectionError",
    "ConnectionResetError",
    "ConnectionRefusedError",
    "RemoteDisconnected",
    "TimeoutError",
    "URLError",
}


def is_transient_service_error(exc: BaseException) -> bool:
    current: BaseException | None = exc
    seen: set[int] = set()

    while current is not None and id(current) not in seen:
        seen.add(id(current))
        message = str(current).lower()

        if (
            type(current).__name__ in _TRANSIENT_ERRORS
            or _TRANSIENT_CODES.search(message)
            or any(word in message for word in _TRANSIENT_MARKERS)
        ):
            return True

        current = current.__cause__ or current.__context__

    return False


def retry_backoff_seconds(attempt: int) -> float:
    return float(min(30, 2 ** max(1, min(attempt, 5))))


def wait_for_retry(
    seconds: float,
    cancelled: Callable[[], bool],
) -> bool:
    end = time.monotonic() + max(0, seconds)

    while time.monotonic() < end:
        if cancelled():
            return False

        time.sleep(min(0.25, end - time.monotonic()))

    return not cancelled()


def _timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


def _source_fingerprint(source: Path | None) -> dict | None:
    if source is None:
        return None

    stat = source.stat()

    return {
        "path": str(source),
        "size": stat.st_size,
        "mtime": stat.st_mtime_ns,
    }


def _fingerprint(
    node: dict,
    deps: dict,
    source: Path | None,
) -> str:
    payload = {
        "node": node,
        "deps": deps,
        "source": _source_fingerprint(source),
    }

    encoded = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False,
    ).encode("utf-8")

    return hashlib.sha256(encoded).hexdigest()


def _local_record(workspace: Path, node_id: str) -> tuple[dict, str | None] | None:
    payload_path = workspace / f"{node_id}.json"
    metadata_path = workspace / f".{node_id}.artifact.json"
    try:
        if payload_path.is_symlink() or metadata_path.is_symlink():
            return None
        if not payload_path.is_file() or not metadata_path.is_file():
            return None
        if payload_path.stat().st_size > 10_000_000 or metadata_path.stat().st_size > 4096:
            return None
        value = json.loads(payload_path.read_text(encoding="utf-8"))
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if not isinstance(value, dict) or not isinstance(metadata, dict):
            return None
        fingerprint = metadata.get("fingerprint")
        if fingerprint is not None and not isinstance(fingerprint, str):
            return None
        return value, fingerprint
    except (OSError, ValueError, TypeError):
        return None


def _save_local_record(workspace: Path, node_id: str, result: dict, fingerprint: str | None) -> None:
    payload_path = workspace / f"{node_id}.json"
    metadata_path = workspace / f".{node_id}.artifact.json"
    token = os.urandom(8).hex()
    payload_tmp = workspace / f".{node_id}.{token}.json.tmp"
    metadata_tmp = workspace / f".{node_id}.{token}.meta.tmp"
    try:
        payload_tmp.write_text(json.dumps(result, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        metadata_tmp.write_text(json.dumps({"fingerprint": fingerprint}), encoding="utf-8")
        os.replace(payload_tmp, payload_path)
        os.replace(metadata_tmp, metadata_path)
    finally:
        payload_tmp.unlink(missing_ok=True)
        metadata_tmp.unlink(missing_ok=True)


def _result_health(value: dict) -> dict:
    status = value.get("status", "completed")

    if not isinstance(status, str):
        status = "unknown"

    failed = value.get("failed_items")

    if not isinstance(failed, list):
        failed = value.get("failed_voiceovers")

    if not isinstance(failed, list):
        failed = []

    loop = value.get("loop")
    stats = value.get("item_execution")

    loop = loop if isinstance(loop, dict) else {}
    stats = stats if isinstance(stats, dict) else {}

    numbers = [
        number
        for number in (loop.get("failed"), stats.get("failed"))
        if type(number) is int and number >= 0
    ]

    count = max(
        [len(failed), *numbers]
    )

    partial = (
        status in {"partial", "limit_reached", "invalid"}
        or count > 0
    )

    result = {
        "result_status": status[:64],
        "partial_result": partial,
        "failed_item_count": count,
    }

    if partial:
        result["warning"] = (
            f"{count} item(s) failed"
            if count
            else f"Node returned {status}"
        )

    return result


def _safe_type_discovery(value: dict) -> dict:
    try:
        from app.workflows.types.TypeEngine import describe

        info = describe(value)

        if len(
            json.dumps(info, ensure_ascii=False)
        ) <= 64000:
            return info

        return {
            "version": 2,
            "schema_id": info.get("schema_id"),
            "collections": info.get("collections", []),
            "schema_truncated": True,
        }

    except (TypeError, ValueError, RecursionError, KeyError):
        return {
            "version": 2,
            "schema_skipped": True,
        }


def _condition_satisfied(
    condition: str,
    deps: dict,
    has_video: bool,
    settings: dict,
) -> bool:
    from app.helpers.Transcript import get_input

    if condition == "always":
        return True

    if condition == "has_video":
        return has_video

    if condition == "has_transcript":
        return get_input(deps, "words") is not None

    if condition == "ai_enabled":
        return bool(settings.get("credential_id"))

    if condition == "condition_true":
        return get_input(deps, "condition") is True

    if condition == "condition_false":
        return get_input(deps, "condition") is False

    if condition == "input_ready":
        return get_input(deps, "ready") is True

    if condition == "telegram_active":
        return get_input(deps, "active_trigger") == "telegram"

    if condition.startswith("route_"):
        route = get_input(deps, "route")

        if condition == "route_fallback":
            return route is None

        try:
            return route == int(condition.removeprefix("route_"))
        except ValueError:
            return False

    return False


def run_graph(
    nodes: list[dict],
    source: Path | None,
    workspace: Path,
    update: Callable[[int, str, dict], None],
    cancelled: Callable[[], bool] = lambda: False,
    reused: dict[str, dict] | None = None,
) -> dict:
    configure_logging()

    from app.workflows.engine.Validation import validate_workflow
    from app.workflows.engine.Registry import executor as node_executor
    from app.workflows.utils.Credentials import bind_for_node
    from app.workflows.storage.Reuse import STEP_TARGET_KEY
    from app.workflows.engine.ItemExecution import (
        describe_collections,
        live_snapshot_from_result,
    )
    from app.workflows.engine.LoopSubgraph import (
        CONTROLLERS,
        body_members,
        run_loop_controller,
    )

    ordered = validate_workflow(nodes)

    workspace = Path(workspace).resolve()
    workspace.mkdir(parents=True, exist_ok=True)

    run_id = int(workspace.name) if workspace.name.isdecimal() else None

    outputs: dict[str, dict] = {}
    summary: dict[str, dict] = {}
    prepared_body_outputs: dict[str, dict] = {}

    membership = body_members(ordered)
    by_node_id = {node["id"]: node for node in ordered}

    targets = [
        node["id"]
        for node in ordered
        if (node.get("settings") or {}).get(STEP_TARGET_KEY) is True
    ]

    if len(targets) > 1:
        raise ValueError("Execute Step accepts one target only")

    step_target = targets[0] if targets else None

    agent_tool_ids = {
        source_id
        for node in ordered
        if node["type"] == "ai.agent"
        for source_id, port in (
            (node.get("settings") or {}).get(
                "__cliptora_ui_target_handles"
            ) or {}
        ).items()
        if (
            port == "tool"
            and source_id in by_node_id
            and by_node_id[source_id]["type"] == "browser.playwright"
        )
    }

    main_consumers = {
        dependency
        for node in ordered
        for dependency in node["depends_on"]
        if (
            (node.get("settings") or {}).get(
                "__cliptora_ui_target_handles"
            ) or {}
        ).get(dependency) != "tool"
    }

    total_nodes = max(1, len(ordered))

    for index, node in enumerate(ordered):
        if cancelled():
            return {"status": "cancelled", "nodes": summary}

        node_id = node["id"]
        node_type = node["type"]
        settings = node.get("settings") or {}

        started_at = _timestamp()
        started_clock = time.monotonic()

        deps = {
            dependency: outputs[dependency]
            for dependency in node["depends_on"]
            if dependency in outputs
        }

        if node_id in membership:
            result = prepared_body_outputs.get(node_id)

            if not isinstance(result, dict):
                raise RuntimeError(
                    f"Missing loop body output: {node_id}"
                )

            if run_id is None:
                _save_local_record(workspace, node_id, result, None)
            else:
                save_artifact(
                    run_id=run_id,
                    node_id=node_id,
                    node_type=node_type,
                    result=result,
                )

            outputs[node_id] = result

            summary[node_id] = {
                "state": "completed",
                "type": node_type,
                "stage": "completed",
                "progress": 100,
                "artifact": True,
                "item_execution": result.get(
                    "item_execution", {}
                ),
                "collections": describe_collections(result),
                "type_discovery": _safe_type_discovery(result),
                **_result_health(result),
            }

            update(
                int(100 * (index + 1) / total_nodes),
                node_id,
                summary,
            )
            continue

        missing_dependencies = len(deps) != len(node["depends_on"])
        # A Merge node is the workflow OR-join. Conditional siblings are
        # intentionally skipped, so requiring every dependency to emit an
        # output would also skip the join. At least one completed branch is
        # still required; all other node types retain strict AND semantics.
        partial_merge = (
            (
                node_type == "flow.merge"
                or settings.get("dependency_mode") == "any"
            )
            and bool(deps)
            and missing_dependencies
        )

        if (
            (missing_dependencies and not partial_merge)
            or not _condition_satisfied(
                node.get("when", "always"),
                deps,
                source is not None,
                settings,
            )
        ):
            summary[node_id] = {
                "state": "skipped",
                "type": node_type,
            }

            update(
                int(100 * (index + 1) / total_nodes),
                node_id,
                summary,
            )
            continue

        if (
            node_id in agent_tool_ids
            and node_id not in main_consumers
        ):
            result = {
                "agent_tool": "browser.playwright",
                "configured": True,
            }

            outputs[node_id] = result

            summary[node_id] = {
                "state": "completed",
                "type": node_type,
                "tool_ready": True,
                "result": result,
            }

            update(
                int(100 * (index + 1) / total_nodes),
                node_id,
                summary,
            )
            continue

        fingerprint = _fingerprint(node, deps, source)
        upstream_step = (
            step_target is not None
            and node_id != step_target
        )

        allow_cache = (
            upstream_step or node.get("cache", True)
        ) and (
            node_type != "ai.agent" or upstream_step
        )

        reused_node = (
            (reused or {}).get(node_id)
            if allow_cache else None
        )

        result: dict | None = None
        cached = False

        if reused_node is not None:
            candidate = reused_node.get("result")

            if isinstance(candidate, dict):
                result = candidate
                cached = True

        if result is None and allow_cache:
            existing = (
                _local_record(workspace, node_id)
                if run_id is None
                else load_record(run_id=run_id, node_id=node_id)
            )

            if existing is not None:
                candidate, saved_fingerprint = existing

                if saved_fingerprint == fingerprint:
                    result = candidate
                    cached = True

        previous_progress: dict = {}
        last_emit = 0.0

        def node_progress_callback(event: dict) -> None:
            nonlocal last_emit, previous_progress

            if not isinstance(event, dict):
                return

            stage = str(
                event.get("stage") or "processing"
            )[:64]

            message = str(
                event.get("message") or ""
            )[:200]

            percent = previous_progress.get("progress")

            raw_percent = event.get(
                "progress",
                event.get("percent"),
            )

            if raw_percent is not None:
                try:
                    value = float(raw_percent)

                    if math.isfinite(value):
                        percent = round(
                            max(0.0, min(99.0, value)),
                            2,
                        )
                except (TypeError, ValueError):
                    pass

            status = {
                **previous_progress,
                "state": "running",
                "type": node_type,
                "stage": stage,
                "message": message,
                "progress": percent,
                "started_at": started_at,
                "elapsed_seconds": round(
                    time.monotonic() - started_clock,
                    2,
                ),
            }

            for field in (
                "attempt",
                "max_attempts",
                "retry_in_seconds",
                "processed",
                "total",
                "processed_seconds",
                "total_seconds",
                "words_processed",
                "segments_processed",
                "frames_processed",
                "requests_processed",
                "eta_seconds",
                "speed",
            ):
                value = event.get(field)

                if (
                    isinstance(value, (int, float))
                    and not isinstance(value, bool)
                    and math.isfinite(value)
                    and 0 <= value < 10**12
                ):
                    status[field] = round(float(value), 2)

            if isinstance(event.get("unit"), str):
                status["unit"] = event["unit"][:24]

            live = event.get("item_execution_live")

            if (
                isinstance(live, dict)
                and isinstance(live.get("items"), list)
            ):
                status["item_execution_live"] = live

            previous_progress = status
            current_time = time.monotonic()

            important = (
                stage != summary.get(node_id, {}).get("stage")
                or bool(event.get("force"))
            )

            if not important and current_time - last_emit < 1:
                return

            last_emit = current_time
            summary[node_id] = status

            fraction = (percent or 0) / 100

            update(
                int(
                    100 * (index + fraction) / total_nodes
                ),
                node_id,
                summary,
            )

        if result is None:
            node_progress_callback({
                "stage": "starting",
                "message": "Starting node execution...",
            })

        effective_retries = (
            0
            if node_type == "ai.agent" or node_type in CONTROLLERS
            else node.get("retry_limit", 1)
        )

        attempts = 0
        last_error: Exception | None = None

        while (
            result is None
            and attempts <= effective_retries
        ):
            if cancelled():
                summary[node_id] = {
                    **summary.get(node_id, {}),
                    "state": "cancelled",
                    "stage": "cancelled",
                    "finished_at": _timestamp(),
                }

                return {
                    "status": "cancelled",
                    "nodes": summary,
                }

            attempts += 1

            if attempts > 1:
                node_progress_callback({
                    "stage": "retrying",
                    "message": f"Attempt {attempts}",
                    "force": True,
                })

            try:
                execution_node = {
                    **node,
                    "_progress_callback": node_progress_callback,
                    "_cancelled_callback": cancelled,
                }

                if node_type == "ai.agent":
                    handles = settings.get(
                        "__cliptora_ui_target_handles"
                    ) or {}

                    execution_node["_agent_tool_specs"] = {
                        source_id: by_node_id[source_id]
                        for source_id, port in handles.items()
                        if (
                            port == "tool"
                            and source_id in by_node_id
                        )
                    }

                pinned_output = settings.get("__pinned_output")
                if isinstance(pinned_output, dict):
                    candidate = json.loads(json.dumps(pinned_output))
                else:
                    with bind_for_node(execution_node):
                        if node_type in CONTROLLERS:
                            candidate, body_outputs = run_loop_controller(
                                execution_node,
                                ordered,
                                outputs,
                                source,
                                workspace,
                                cancelled,
                                node_progress_callback,
                            )

                            prepared_body_outputs.update(
                                body_outputs
                            )
                        else:
                            candidate = node_executor(node_type)(
                                execution_node,
                                deps,
                                source,
                                workspace,
                            )

                if not isinstance(candidate, dict):
                    raise ValueError(
                        f"Node {node_id} must return a JSON object"
                    )

                json.dumps(
                    candidate,
                    ensure_ascii=False,
                    allow_nan=False,
                )

                result = candidate

            except Exception as exc:
                if isinstance(exc, (ConversationPending, ConversationCancelled)):
                    raise
                last_error = exc

                logger.exception(
                    "Node failed: node=%s type=%s attempt=%s",
                    node_id,
                    node_type,
                    attempts,
                )

                if (
                    attempts <= effective_retries
                    and is_transient_service_error(exc)
                ):
                    delay = retry_backoff_seconds(attempts)

                    node_progress_callback({
                        "stage": "waiting_retry",
                        "message": (
                            f"Temporary error; retrying in {int(delay)}s"
                        ),
                        "attempt": attempts,
                        "max_attempts": effective_retries + 1,
                        "retry_in_seconds": delay,
                        "eta_seconds": delay,
                        "force": True,
                    })

                    wait_for_retry(delay, cancelled)

        if result is None:
            error = (
                f"Node {node_id} failed after "
                f"{attempts} attempt(s): {last_error}"
            )

            summary[node_id] = {
                **summary.get(node_id, {}),
                "state": "failed",
                "type": node_type,
                "stage": "failed",
                "message": "Execution failed",
                "error": error[:500],
                "started_at": started_at,
                "finished_at": _timestamp(),
                "elapsed_seconds": round(
                    time.monotonic() - started_clock,
                    2,
                ),
            }

            update(
                int(100 * index / total_nodes),
                node_id,
                summary,
            )

            raise RuntimeError(error) from last_error

        if run_id is None:
            _save_local_record(workspace, node_id, result, fingerprint)
        else:
            save_artifact(
                run_id=run_id,
                node_id=node_id,
                node_type=node_type,
                result=result,
                fingerprint=fingerprint,
            )

        outputs[node_id] = result

        if node_type in CONTROLLERS:
            body_outputs = result.get("body_outputs")

            if not isinstance(body_outputs, dict):
                raise ValueError(
                    f"Loop {node_id} has no body_outputs"
                )

            prepared_body_outputs.update(
                body_outputs
            )

        public = {
            "state": "completed",
            "type": node_type,
            "stage": "completed",
            "message": (
                "Reused from database" if cached
                else "Execution completed"
            ),
            "progress": 100,
            "started_at": started_at,
            "finished_at": _timestamp(),
            "elapsed_seconds": round(
                time.monotonic() - started_clock,
                2,
            ),
            "artifact": True,
            "cached": cached,
            "attempts": attempts,
        }

        if reused_node is not None:
            public["reused_from_run_id"] = reused_node.get(
                "run_id"
            )

        for field in (
            "processed",
            "total",
            "processed_seconds",
            "total_seconds",
            "words_processed",
            "segments_processed",
            "frames_processed",
            "requests_processed",
            "eta_seconds",
            "speed",
            "unit",
        ):
            if field in previous_progress:
                public[field] = previous_progress[field]

        for key in (
            "output_duration",
            "target_duration",
            "language",
            "method",
        ):
            if key in result:
                public[key] = result[key]

        for key in (
            "words",
            "segments",
            "highlights",
            "cut_plan",
            "captions",
            "scenes",
            "keyframes",
        ):
            value = result.get(key)

            if isinstance(value, list):
                public[f"{key}_count"] = len(value)

        public["collections"] = describe_collections(result)
        public["type_discovery"] = _safe_type_discovery(result)

        live = previous_progress.get("item_execution_live")

        if not isinstance(live, dict):
            live = live_snapshot_from_result(result)

        if isinstance(live, dict):
            public["item_execution_live"] = live

        if isinstance(result.get("item_execution"), dict):
            public["item_execution"] = result["item_execution"]

        if "render" in result:
            public["render"] = result["render"]

        public.update(_result_health(result))

        summary[node_id] = public

        update(
            int(100 * (index + 1) / total_nodes),
            node_id,
            summary,
        )

    return {
        "status": "completed",
        "has_partial_results": any(
            item.get("partial_result") is True
            for item in summary.values()
        ),
        "nodes": summary,
    }


class WorkflowEngine:
    def execute(
        self,
        nodes,
        source,
        workspace,
        update,
        cancelled=lambda: False,
    ):
        return run_graph(
            nodes,
            source,
            workspace,
            update,
            cancelled,
        )
