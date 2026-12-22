"""Realtime WebSocket hub for cross-process workflow execution updates.

Bridges both:
- In-process runs (Web UI / Telegram in FastAPI): instant wake-up via thread-safe asyncio.Event.
- Out-of-process runs (Workflow CLI, MCP server, Celery workers, external triggers):
  lightweight DB diff polling (~350ms) using a fresh SessionLocal so committed updates
  from any OS process stream to connected workflow canvas clients in real time.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from collections import defaultdict
from threading import Lock
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.core.Database import SessionLocal
from app.models import WorkflowRun

logger = logging.getLogger("cliptora.workflows.realtime")


class WorkflowRealtimeHub:
    """Thread-safe per-project notification hub for workflow WebSocket subscribers."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._subscribers: dict[int, set[tuple[asyncio.AbstractEventLoop, asyncio.Event]]] = defaultdict(set)

    def subscribe(self, project_id: int) -> tuple[asyncio.AbstractEventLoop, asyncio.Event]:
        loop = asyncio.get_running_loop()
        event = asyncio.Event()
        entry = (loop, event)
        with self._lock:
            self._subscribers[project_id].add(entry)
        return entry

    def unsubscribe(self, project_id: int, entry: tuple[asyncio.AbstractEventLoop, asyncio.Event]) -> None:
        with self._lock:
            subs = self._subscribers.get(project_id)
            if subs is not None:
                subs.discard(entry)
                if not subs:
                    self._subscribers.pop(project_id, None)

    def notify(self, project_id: int | None, run_id: int | None = None) -> None:
        """Wake all WebSocket watchers for `project_id` (safe from any thread)."""
        if project_id is None:
            return
        with self._lock:
            targets = list(self._subscribers.get(project_id, ()))
        for loop, event in targets:
            if loop.is_closed():
                continue
            try:
                loop.call_soon_threadsafe(event.set)
            except RuntimeError:
                pass


workflow_realtime = WorkflowRealtimeHub()


def _run_signature(row: WorkflowRun) -> tuple[Any, ...]:
    results_raw = row.results_json or ""
    results_hash = hashlib.sha1(results_raw.encode("utf-8", errors="ignore")).hexdigest()
    return (
        row.state,
        row.progress,
        row.current_node,
        row.error,
        row.finished_at.isoformat() if row.finished_at else None,
        results_hash,
    )


def _fetch_project_runs(user_id: int, project_id: int, limit: int = 30) -> list[tuple[WorkflowRun, tuple[Any, ...], dict[str, Any]]]:
    from app.services.WorkflowService import view_run

    with SessionLocal() as db:
        rows = db.scalars(
            select(WorkflowRun)
            .where(
                WorkflowRun.project_id == project_id,
                WorkflowRun.user_id == user_id,
            )
            .order_by(WorkflowRun.id.desc())
            .limit(limit)
        ).all()
        return [(row, _run_signature(row), view_run(row)) for row in rows]


async def stream_project_runs(
    websocket: WebSocket,
    *,
    user_id: int,
    project_id: int,
    poll_interval: float = 0.35,
    heartbeat_interval: float = 20.0,
) -> None:
    """Stream initial snapshot and live deltas for all runs in a project."""
    await websocket.accept()
    send_lock = asyncio.Lock()

    async def send_json(payload: dict[str, Any]) -> None:
        async with send_lock:
            await websocket.send_json(payload)

    entry = workflow_realtime.subscribe(project_id)
    _, wake_event = entry
    closed = asyncio.Event()

    async def reader() -> None:
        try:
            while not closed.is_set():
                msg = await websocket.receive_json()
                if isinstance(msg, dict) and msg.get("type") == "ping":
                    await send_json({"type": "pong", "ts": time.time()})
        except (WebSocketDisconnect, RuntimeError):
            closed.set()
        except Exception:
            closed.set()

    async def watcher() -> None:
        try:
            initial = await asyncio.to_thread(_fetch_project_runs, user_id, project_id)
            seen: dict[int, tuple[Any, ...]] = {row.id: sig for row, sig, _ in initial}
            await send_json({
                "type": "snapshot",
                "project_id": project_id,
                "runs": [payload for _, _, payload in initial],
            })
            last_sent = time.monotonic()

            while not closed.is_set():
                wake_event.clear()
                try:
                    await asyncio.wait_for(wake_event.wait(), timeout=poll_interval)
                except asyncio.TimeoutError:
                    pass

                if closed.is_set():
                    break

                current = await asyncio.to_thread(_fetch_project_runs, user_id, project_id)
                changed = False
                # Emit oldest-to-newest among changed runs so UI state transitions stay ordered
                for row, sig, payload in reversed(current):
                    prev = seen.get(row.id)
                    if prev != sig:
                        is_new = prev is None
                        seen[row.id] = sig
                        await send_json({
                            "type": "run_update",
                            "project_id": project_id,
                            "is_new": is_new,
                            "run": payload,
                        })
                        changed = True
                        last_sent = time.monotonic()

                if not changed and (time.monotonic() - last_sent) >= heartbeat_interval:
                    await send_json({"type": "heartbeat", "ts": time.time()})
                    last_sent = time.monotonic()
        except (WebSocketDisconnect, RuntimeError):
            closed.set()
        except Exception:
            logger.exception("Workflow realtime watcher failed for project %s", project_id)
            closed.set()

    try:
        reader_task = asyncio.create_task(reader())
        watcher_task = asyncio.create_task(watcher())
        done, pending = await asyncio.wait(
            {reader_task, watcher_task},
            return_when=asyncio.FIRST_COMPLETED,
        )
        closed.set()
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        for task in done:
            task.exception() if not task.cancelled() else None
    finally:
        workflow_realtime.unsubscribe(project_id, entry)


__all__ = ["WorkflowRealtimeHub", "workflow_realtime", "stream_project_runs"]
