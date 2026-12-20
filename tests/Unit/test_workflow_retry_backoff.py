from __future__ import annotations

import copy
import json

from app.workflows.engine.Engine import (
    is_transient_service_error,
    retry_backoff_seconds,
    run_graph,
)


def workflow_node(*, retry_limit: int = 2) -> dict:
    return {
        "id": "remote_step",
        "type": "core.manual_trigger",
        "depends_on": [],
        "settings": {},
        "when": "always",
        "retry_limit": retry_limit,
        "cache": False,
        "position": {"x": 0, "y": 0},
    }


def test_transient_provider_and_network_errors_are_recognized():
    assert is_transient_service_error(
        RuntimeError(
            "Gemini API request failed (HTTP 503). "
            "This model is currently experiencing high demand."
        )
    )
    assert is_transient_service_error(
        RuntimeError(
            "Cannot reach Gemini API: URLError. "
            "The native Windows fallback also failed."
        )
    )
    assert not is_transient_service_error(
        ValueError("Gemini Highlights needs a direct transcript connection")
    )


def test_retry_backoff_is_exponential_and_bounded():
    assert [retry_backoff_seconds(attempt) for attempt in range(1, 7)] == [
        2.0,
        4.0,
        8.0,
        16.0,
        30.0,
        30.0,
    ]


def test_engine_waits_between_transient_attempts(monkeypatch, tmp_path):
    import app.workflows.engine.Engine as engine
    import app.workflows.engine.Registry as registry

    attempts: list[int] = []
    waits: list[float] = []

    def flaky_executor(node, deps, source, workspace):
        attempts.append(1)
        if len(attempts) < 3:
            raise RuntimeError("Gemini API request failed (HTTP 503)")
        return {"ok": True}

    monkeypatch.setattr(registry, "executor", lambda kind: flaky_executor)
    monkeypatch.setattr(
        engine,
        "wait_for_retry",
        lambda delay, cancelled: waits.append(delay) or True,
    )

    updates: list[tuple] = []
    result = run_graph(
        [workflow_node(retry_limit=2)],
        None,
        tmp_path,
        lambda *args: updates.append(copy.deepcopy(args)),
    )

    assert result["status"] == "completed"
    assert len(attempts) == 3
    assert waits == [2.0, 4.0]
    assert json.loads((tmp_path / "remote_step.json").read_text()) == {
        "ok": True
    }
    assert any(
        update[2]["remote_step"].get("stage") == "waiting_retry"
        for update in updates
        if "remote_step" in update[2]
    )
