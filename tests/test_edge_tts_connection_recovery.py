from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "backend"),
)

from app.workflows.nodes.audio import EdgeTTS


def test_connection_failure_waits_until_generation_recovers(monkeypatch):
    calls = 0
    waits = []
    pauses = []

    def generate():
        nonlocal calls
        calls += 1

        if calls < 3:
            raise OSError("getaddrinfo failed")

        return "audio-ready"

    monkeypatch.setattr(
        EdgeTTS,
        "_sleep_interruptibly",
        lambda seconds, cancelled: pauses.append(seconds),
    )

    result = EdgeTTS._generate_with_connection_recovery(
        generate,
        retries=0,
        retry_delay=2,
        wait_for_connection=True,
        cancelled=lambda: False,
        on_connection_wait=lambda attempt, pause, error: waits.append(
            (attempt, pause, type(error).__name__)
        ),
    )

    assert result == "audio-ready"
    assert calls == 3
    assert waits == [
        (1, 2.0, "OSError"),
        (2, 4.0, "OSError"),
    ]
    assert pauses == [2.0, 4.0]


def test_non_connection_failure_keeps_finite_retry_limit(monkeypatch):
    calls = 0

    def generate():
        nonlocal calls
        calls += 1
        raise ValueError("Unsupported voice")

    monkeypatch.setattr(
        EdgeTTS,
        "_sleep_interruptibly",
        lambda seconds, cancelled: None,
    )

    with pytest.raises(ValueError, match="Unsupported voice"):
        EdgeTTS._generate_with_connection_recovery(
            generate,
            retries=2,
            retry_delay=0,
            wait_for_connection=True,
            cancelled=lambda: False,
        )

    assert calls == 3


def test_connection_wait_can_be_disabled(monkeypatch):
    calls = 0

    def generate():
        nonlocal calls
        calls += 1
        raise OSError("getaddrinfo failed")

    monkeypatch.setattr(
        EdgeTTS,
        "_sleep_interruptibly",
        lambda seconds, cancelled: None,
    )

    with pytest.raises(OSError, match="getaddrinfo failed"):
        EdgeTTS._generate_with_connection_recovery(
            generate,
            retries=1,
            retry_delay=0,
            wait_for_connection=False,
            cancelled=lambda: False,
        )

    assert calls == 2


def test_transient_http_status_is_a_connection_error():
    assert EdgeTTS._edge_tts_connection_error(
        RuntimeError("WebSocket HTTP status 503")
    )
    assert not EdgeTTS._edge_tts_connection_error(
        RuntimeError("WebSocket HTTP status 403")
    )
