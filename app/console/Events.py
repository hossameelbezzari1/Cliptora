"""Typed execution events, structured errors, and centralized progress observation.

Consumes the existing `Engine.py` progress snapshots (`summary[node_id]`) and
`WorkflowRun` records directly — never fabricates percentages or ETAs and never
creates a parallel progress engine.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, TextIO


class ErrorCategory(str, Enum):
    """Predictable, machine-readable error taxonomy for operators and AI agents."""

    INVALID_INPUT = "INVALID_INPUT"
    INVALID_WORKFLOW = "INVALID_WORKFLOW"
    INVALID_NODE_CONFIG = "INVALID_NODE_CONFIG"
    MISSING_CREDENTIALS = "MISSING_CREDENTIALS"
    AUTHORIZATION_FAILURE = "AUTHORIZATION_FAILURE"
    RATE_LIMIT = "RATE_LIMIT"
    PROVIDER_FAILURE = "PROVIDER_FAILURE"
    RUNTIME_FAILURE = "RUNTIME_FAILURE"
    NETWORK_FAILURE = "NETWORK_FAILURE"
    STORAGE_FAILURE = "STORAGE_FAILURE"
    TIMEOUT = "TIMEOUT"
    CANCELLED = "CANCELLED"
    NOT_FOUND = "NOT_FOUND"
    CONFLICT = "CONFLICT"
    INTERNAL_ERROR = "INTERNAL_ERROR"


@dataclass(frozen=True)
class StructuredError:
    """Typed structured error payload safe for JSON/NDJSON/MCP output."""

    type: ErrorCategory
    message: str
    status_code: int | None = None
    retryable: bool = False
    run_id: int | None = None
    node_id: str | None = None
    attempt: int | None = None
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "type": self.type.value,
            "message": self.message,
            "retryable": self.retryable,
        }
        if self.status_code is not None:
            payload["status_code"] = self.status_code
        if self.run_id is not None:
            payload["run_id"] = self.run_id
        if self.node_id is not None:
            payload["node_id"] = self.node_id
        if self.attempt is not None:
            payload["attempt"] = self.attempt
        if self.details:
            payload["details"] = self.details
        return payload


def classify_error(
    message: str,
    *,
    code: str = "",
    status_code: int | None = None,
    run_id: int | None = None,
    node_id: str | None = None,
    attempt: int | None = None,
    details: dict[str, Any] | None = None,
) -> StructuredError:
    """Classify an error code/status/message into a typed StructuredError."""
    lower = f"{code} {message}".lower()

    if status_code == 429 or "rate limit" in lower or "too many requests" in lower or "429" in lower:
        return StructuredError(
            type=ErrorCategory.RATE_LIMIT,
            message=message,
            status_code=status_code or 429,
            retryable=True,
            run_id=run_id,
            node_id=node_id,
            attempt=attempt,
            details=details or {},
        )
    if code in ("cancelled",) or "cancelled" in lower or "canceled" in lower:
        return StructuredError(
            type=ErrorCategory.CANCELLED,
            message=message,
            status_code=status_code,
            retryable=False,
            run_id=run_id,
            node_id=node_id,
            attempt=attempt,
            details=details or {},
        )
    if "timeout" in lower or "timed out" in lower or status_code == 504:
        return StructuredError(
            type=ErrorCategory.TIMEOUT,
            message=message,
            status_code=status_code or 504,
            retryable=True,
            run_id=run_id,
            node_id=node_id,
            attempt=attempt,
            details=details or {},
        )
    if "credential" in lower and ("missing" in lower or "require" in lower or "select" in lower):
        return StructuredError(
            type=ErrorCategory.MISSING_CREDENTIALS,
            message=message,
            status_code=status_code or 401,
            retryable=False,
            run_id=run_id,
            node_id=node_id,
            attempt=attempt,
            details=details or {},
        )
    if code in ("unauthorized", "forbidden") or status_code in (401, 403):
        return StructuredError(
            type=ErrorCategory.AUTHORIZATION_FAILURE,
            message=message,
            status_code=status_code or (401 if code == "unauthorized" else 403),
            retryable=False,
            run_id=run_id,
            node_id=node_id,
            attempt=attempt,
            details=details or {},
        )
    if code == "not_found" or status_code == 404:
        return StructuredError(
            type=ErrorCategory.NOT_FOUND,
            message=message,
            status_code=status_code or 404,
            retryable=False,
            run_id=run_id,
            node_id=node_id,
            attempt=attempt,
            details=details or {},
        )
    if code == "conflict" or status_code == 409:
        return StructuredError(
            type=ErrorCategory.CONFLICT,
            message=message,
            status_code=status_code or 409,
            retryable=False,
            run_id=run_id,
            node_id=node_id,
            attempt=attempt,
            details=details or {},
        )
    if status_code in (502, 503) or "provider" in lower or "upstream" in lower:
        return StructuredError(
            type=ErrorCategory.PROVIDER_FAILURE,
            message=message,
            status_code=status_code or 502,
            retryable=True,
            run_id=run_id,
            node_id=node_id,
            attempt=attempt,
            details=details or {},
        )
    if any(tok in lower for tok in ("connection refused", "cannot reach", "network", "dns", "urlopen")):
        return StructuredError(
            type=ErrorCategory.NETWORK_FAILURE,
            message=message,
            status_code=status_code,
            retryable=True,
            run_id=run_id,
            node_id=node_id,
            attempt=attempt,
            details=details or {},
        )
    if any(tok in lower for tok in ("storage", "disk", "permission denied", "no space")):
        return StructuredError(
            type=ErrorCategory.STORAGE_FAILURE,
            message=message,
            status_code=status_code,
            retryable=False,
            run_id=run_id,
            node_id=node_id,
            attempt=attempt,
            details=details or {},
        )
    if "workflow" in lower and ("invalid" in lower or "cycle" in lower or "unknown" in lower):
        return StructuredError(
            type=ErrorCategory.INVALID_WORKFLOW,
            message=message,
            status_code=status_code or 422,
            retryable=False,
            run_id=run_id,
            node_id=node_id,
            attempt=attempt,
            details=details or {},
        )
    if "node" in lower and ("invalid" in lower or "unknown" in lower or "setting" in lower):
        return StructuredError(
            type=ErrorCategory.INVALID_NODE_CONFIG,
            message=message,
            status_code=status_code or 422,
            retryable=False,
            run_id=run_id,
            node_id=node_id,
            attempt=attempt,
            details=details or {},
        )
    if code in ("validation_error", "unknown_command", "confirmation_required") or status_code in (400, 415, 422):
        return StructuredError(
            type=ErrorCategory.INVALID_INPUT,
            message=message,
            status_code=status_code or 422,
            retryable=False,
            run_id=run_id,
            node_id=node_id,
            attempt=attempt,
            details=details or {},
        )
    return StructuredError(
        type=ErrorCategory.INTERNAL_ERROR,
        message=message,
        status_code=status_code,
        retryable=False,
        run_id=run_id,
        node_id=node_id,
        attempt=attempt,
        details=details or {},
    )


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class ExecutionEvent:
    """Base typed live execution event."""

    event: str
    run_id: int | None = None
    timestamp: str = field(default_factory=_utc_iso)

    def to_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None or k in ("percent", "remaining_seconds")}

    def to_ndjson(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, default=str)


@dataclass(frozen=True)
class RunQueuedEvent(ExecutionEvent):
    event: str = "run.queued"
    workflow_id: int | None = None
    status: str = "queued"


@dataclass(frozen=True)
class RunStartedEvent(ExecutionEvent):
    event: str = "run.started"
    workflow_id: int | None = None
    status: str = "running"


@dataclass(frozen=True)
class RunProgressEvent(ExecutionEvent):
    event: str = "run.progress"
    status: str = "running"
    percent: float | None = None
    current_node: str | None = None
    elapsed_seconds: float | None = None


@dataclass(frozen=True)
class RunCompletedEvent(ExecutionEvent):
    event: str = "run.completed"
    status: str = "completed"
    percent: float = 100.0
    elapsed_seconds: float | None = None


@dataclass(frozen=True)
class RunFailedEvent(ExecutionEvent):
    event: str = "run.failed"
    status: str = "failed"
    error: dict[str, Any] | None = None
    elapsed_seconds: float | None = None


@dataclass(frozen=True)
class RunCancelledEvent(ExecutionEvent):
    event: str = "run.cancelled"
    status: str = "cancelled"


@dataclass(frozen=True)
class NodeStartedEvent(ExecutionEvent):
    event: str = "node.started"
    node_id: str = ""
    node_type: str | None = None
    status: str = "running"
    stage: str = "starting"


@dataclass(frozen=True)
class NodeProgressEvent(ExecutionEvent):
    event: str = "node.progress"
    node_id: str = ""
    status: str = "running"
    stage: str | None = None
    percent: float | None = None
    processed: float | None = None
    total: float | None = None
    unit: str | None = None
    speed: float | None = None
    elapsed_seconds: float | None = None
    remaining_seconds: float | None = None
    attempt: int | None = None
    message: str | None = None


@dataclass(frozen=True)
class NodeCompletedEvent(ExecutionEvent):
    event: str = "node.completed"
    node_id: str = ""
    status: str = "completed"
    percent: float = 100.0
    elapsed_seconds: float | None = None


@dataclass(frozen=True)
class NodeFailedEvent(ExecutionEvent):
    event: str = "node.failed"
    node_id: str = ""
    status: str = "failed"
    attempt: int | None = None
    error: dict[str, Any] | None = None


@dataclass(frozen=True)
class NodeSkippedEvent(ExecutionEvent):
    event: str = "node.skipped"
    node_id: str = ""
    status: str = "skipped"
    reason: str | None = None


@dataclass(frozen=True)
class NodeRetryingEvent(ExecutionEvent):
    event: str = "node.retrying"
    node_id: str = ""
    status: str = "retrying"
    attempt: int | None = None
    max_attempts: int | None = None
    retry_in_seconds: float | None = None


@dataclass(frozen=True)
class ArtifactCreatedEvent(ExecutionEvent):
    event: str = "artifact.created"
    node_id: str = ""
    artifact_id: int | None = None
    sha256: str | None = None


@dataclass(frozen=True)
class InputRequiredEvent(ExecutionEvent):
    event: str = "input.required"
    node_id: str = ""
    prompt: str | None = None


@dataclass(frozen=True)
class InputReceivedEvent(ExecutionEvent):
    event: str = "input.received"
    node_id: str = ""


class EventStreamEmitter:
    """Writes typed ExecutionEvents as NDJSON lines strictly to the chosen stream."""

    def __init__(self, stream: TextIO) -> None:
        self._stream = stream

    def emit(self, event: ExecutionEvent) -> None:
        print(event.to_ndjson(), file=self._stream, flush=True)


class RunProgressObserver:
    """Converts real WorkflowRun / Engine progress snapshots into typed ExecutionEvents."""

    def __init__(self, *, run_id: int | None, workflow_id: int | None = None) -> None:
        self.run_id = run_id
        self.workflow_id = workflow_id
        self._started_clock = time.monotonic()
        self._last_run_state: str | None = None
        self._last_run_percent: int | None = None
        self._node_states: dict[str, tuple[str | None, str | None, Any, Any]] = {}

    def observe(
        self,
        *,
        run_state: str,
        global_progress: int | None,
        current_node: str | None,
        results_summary: dict[str, Any],
        error_text: str | None = None,
    ) -> list[ExecutionEvent]:
        events: list[ExecutionEvent] = []
        elapsed = round(time.monotonic() - self._started_clock, 2)

        if run_state != self._last_run_state:
            if run_state == "queued":
                events.append(RunQueuedEvent(run_id=self.run_id, workflow_id=self.workflow_id))
            elif run_state == "running":
                events.append(RunStartedEvent(run_id=self.run_id, workflow_id=self.workflow_id))
            elif run_state == "completed":
                events.append(RunCompletedEvent(run_id=self.run_id, elapsed_seconds=elapsed))
            elif run_state == "failed":
                err = classify_error(error_text or "Workflow run failed", run_id=self.run_id, node_id=current_node)
                events.append(RunFailedEvent(run_id=self.run_id, error=err.to_dict(), elapsed_seconds=elapsed))
            elif run_state == "cancelled":
                events.append(RunCancelledEvent(run_id=self.run_id))
            self._last_run_state = run_state

        if run_state == "running" and global_progress != self._last_run_percent:
            events.append(
                RunProgressEvent(
                    run_id=self.run_id,
                    percent=float(global_progress) if global_progress is not None else None,
                    current_node=current_node,
                    elapsed_seconds=elapsed,
                )
            )
            self._last_run_percent = global_progress

        for node_id, raw in (results_summary or {}).items():
            if not isinstance(raw, dict):
                continue
            state = str(raw.get("state") or ("completed" if "state" not in raw else ""))
            stage = raw.get("stage")
            pct = raw.get("progress")
            attempt = raw.get("attempt")
            sig = (state, stage, pct, attempt)
            prev = self._node_states.get(node_id)
            if prev == sig:
                continue
            prev_state = prev[0] if prev else None
            self._node_states[node_id] = sig

            if state == "running":
                if prev_state != "running":
                    events.append(
                        NodeStartedEvent(
                            run_id=self.run_id,
                            node_id=node_id,
                            node_type=raw.get("type"),
                            stage=str(stage or "starting"),
                        )
                    )
                if stage in ("retrying", "waiting_retry"):
                    events.append(
                        NodeRetryingEvent(
                            run_id=self.run_id,
                            node_id=node_id,
                            attempt=int(attempt) if isinstance(attempt, (int, float)) else None,
                            max_attempts=int(raw["max_attempts"]) if isinstance(raw.get("max_attempts"), (int, float)) else None,
                            retry_in_seconds=raw.get("retry_in_seconds"),
                        )
                    )
                else:
                    processed = raw.get("processed") if raw.get("processed") is not None else raw.get("processed_seconds")
                    total = raw.get("total") if raw.get("total") is not None else raw.get("total_seconds")
                    events.append(
                        NodeProgressEvent(
                            run_id=self.run_id,
                            node_id=node_id,
                            stage=str(stage) if stage else None,
                            percent=float(pct) if isinstance(pct, (int, float)) else None,
                            processed=float(processed) if isinstance(processed, (int, float)) else None,
                            total=float(total) if isinstance(total, (int, float)) else None,
                            unit=raw.get("unit"),
                            speed=raw.get("speed"),
                            elapsed_seconds=raw.get("elapsed_seconds"),
                            remaining_seconds=raw.get("eta_seconds"),
                            attempt=int(attempt) if isinstance(attempt, (int, float)) else None,
                            message=raw.get("message") or None,
                        )
                    )
            elif state == "completed":
                events.append(
                    NodeCompletedEvent(
                        run_id=self.run_id,
                        node_id=node_id,
                        elapsed_seconds=raw.get("elapsed_seconds"),
                    )
                )
            elif state == "failed":
                err = classify_error(
                    str(raw.get("error") or raw.get("message") or "Node execution failed"),
                    run_id=self.run_id,
                    node_id=node_id,
                    attempt=int(attempt) if isinstance(attempt, (int, float)) else None,
                )
                events.append(
                    NodeFailedEvent(
                        run_id=self.run_id,
                        node_id=node_id,
                        attempt=int(attempt) if isinstance(attempt, (int, float)) else None,
                        error=err.to_dict(),
                    )
                )
            elif state == "skipped":
                events.append(
                    NodeSkippedEvent(
                        run_id=self.run_id,
                        node_id=node_id,
                        reason=raw.get("message") or raw.get("reason"),
                    )
                )

        return events


class TerminalProgressRenderer:
    """Clean, Windows-PowerShell-safe live progress bar renderer for `--watch`."""

    BAR_WIDTH = 20

    @classmethod
    def render_bar(cls, percent: float | None, state: str) -> str:
        if state == "completed":
            return f"[{'#' * cls.BAR_WIDTH}] 100%"
        if state == "failed":
            return f"[{'!' * cls.BAR_WIDTH}] Failed"
        if state == "skipped":
            return f"[{'-' * cls.BAR_WIDTH}] Skipped"
        if state in ("queued", "waiting", "pending"):
            return f"[{'-' * cls.BAR_WIDTH}] Waiting"
        if percent is None:
            return f"[{'~' * 6}{'-' * (cls.BAR_WIDTH - 6)}] Running (indeterminate)"
        clamped = max(0.0, min(100.0, float(percent)))
        filled = int(round((clamped / 100.0) * cls.BAR_WIDTH))
        return f"[{'#' * filled}{'-' * (cls.BAR_WIDTH - filled)}] {clamped:.0f}%"

    @classmethod
    def format_snapshot(
        cls,
        *,
        workflow_label: str,
        run_id: int | None,
        run_state: str,
        global_progress: int | None,
        nodes: list[dict[str, Any]],
        results_summary: dict[str, Any],
        elapsed_seconds: float | None = None,
    ) -> str:
        lines: list[str] = []
        run_tag = f" (Run #{run_id})" if run_id is not None else ""
        lines.append(f"{workflow_label}{run_tag} [{run_state.upper()}]")
        pct_text = f"{global_progress}%" if global_progress is not None else "unknown"
        elapsed_text = f" | Elapsed: {elapsed_seconds:.1f}s" if elapsed_seconds is not None else ""
        lines.append(f"Global progress: {pct_text}{elapsed_text}")
        lines.append("")

        name_w = max(14, *(len(str(n.get("id") or "")) for n in nodes)) if nodes else 14
        for node in nodes:
            nid = str(node.get("id") or "")
            info = results_summary.get(nid)
            if isinstance(info, dict):
                state = str(info.get("state") or "completed")
                pct = info.get("progress")
                stage = info.get("stage")
                eta = info.get("eta_seconds")
                attempt = info.get("attempt")
            else:
                state = "waiting"
                pct = None
                stage = None
                eta = None
                attempt = None

            bar = cls.render_bar(float(pct) if isinstance(pct, (int, float)) else None, state)
            extras: list[str] = []
            if stage and state == "running":
                extras.append(str(stage))
            if isinstance(eta, (int, float)) and state == "running":
                extras.append(f"ETA {eta:.0f}s")
            if isinstance(attempt, (int, float)) and int(attempt) > 1:
                extras.append(f"attempt {int(attempt)}")
            suffix = f" ({', '.join(extras)})" if extras else ""
            lines.append(f"{nid:<{name_w}}  {bar}{suffix}")
        return "\n".join(lines)


__all__ = [
    "ArtifactCreatedEvent",
    "ErrorCategory",
    "EventStreamEmitter",
    "ExecutionEvent",
    "InputReceivedEvent",
    "InputRequiredEvent",
    "NodeCompletedEvent",
    "NodeFailedEvent",
    "NodeProgressEvent",
    "NodeRetryingEvent",
    "NodeSkippedEvent",
    "NodeStartedEvent",
    "RunCancelledEvent",
    "RunCompletedEvent",
    "RunFailedEvent",
    "RunProgressEvent",
    "RunProgressObserver",
    "RunQueuedEvent",
    "RunStartedEvent",
    "StructuredError",
    "TerminalProgressRenderer",
    "classify_error",
]
