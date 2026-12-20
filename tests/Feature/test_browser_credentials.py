from __future__ import annotations

from types import SimpleNamespace

from app.http.controllers import CredentialsController as controller
from app.http.requests.CredentialRequest import BrowserCredentialStart
from app.services.BrowserSessionService import BrowserSessionService, _Live


def test_browser_credential_routes_are_registered():
    from main import app

    routes = {
        (info.fastapi_path, method)
        for info in app.state.compiled_routes
        for method in info.methods
    }
    assert ("/api/v1/credentials/browser/start", "POST") in routes
    assert ("/api/v1/credentials/{credential_id}/browser/open", "POST") in routes
    assert ("/api/v1/credentials/browser/{capture_id}/save", "POST") in routes
    assert ("/api/v1/credentials/browser/{capture_id}", "DELETE") in routes


def test_start_browser_capture_uses_authenticated_owner(monkeypatch):
    called = {}

    def start(user_id, provider, name, **kwargs):
        called.update(user_id=user_id, provider=provider, name=name, **kwargs)
        return {"capture_id": "capture-1", "browser_open": True}

    monkeypatch.setattr(controller.browser_sessions, "start", start)
    result = controller.CredentialsController().start_browser_capture(
        BrowserCredentialStart(provider="youtube", name="My YouTube"),
        SimpleNamespace(id=7),
    )
    assert result["capture_id"] == "capture-1"
    assert called == {
        "user_id": 7,
        "provider": "youtube",
        "name": "My YouTube",
    }


def test_save_browser_capture_encrypts_snapshot_then_closes(monkeypatch):
    session = SimpleNamespace(
        name="My YouTube",
        provider="youtube",
        credential_id=None,
    )
    snapshot = {
        "provider": "youtube",
        "cookies": [{"name": "session"}],
        "localStorage": {"theme": "dark"},
        "sessionStorage": {"flow": "upload"},
        "indexedDB": [],
        "warnings": ["one warning"],
    }
    closed = []
    monkeypatch.setattr(
        controller.browser_sessions,
        "capture",
        lambda user_id, capture_id: (session, snapshot),
    )
    monkeypatch.setattr(
        controller.service,
        "save_browser",
        lambda db, user_id, name, provider, value, ident=None: {
            "id": 9,
            "name": name,
            "provider": provider,
            "auth_type": "browser_session",
        },
    )
    monkeypatch.setattr(
        controller.browser_sessions,
        "close",
        lambda user_id, capture_id: closed.append((user_id, capture_id)),
    )

    result = controller.CredentialsController().save_browser_capture(
        "capture-1",
        object(),
        SimpleNamespace(id=7),
    )
    assert result["credential"]["id"] == 9
    assert result["status"] == "saved"
    assert result["warnings"] == ["one warning"]
    assert closed == [(7, "capture-1")]


def test_manually_closed_browser_is_reaped_before_next_start(tmp_path):
    class DeadDriver:
        window_handles = []

        def quit(self):
            pass

    service = BrowserSessionService()
    profile = tmp_path / "stale-profile"
    profile.mkdir()
    service._live["old-capture"] = _Live(
        owner_id=7,
        provider="youtube",
        name="YouTube",
        driver=DeadDriver(),
        profile_path=str(profile),
        started=0,
    )

    assert service._owner_has_live_session(7) is False
    assert "old-capture" not in service._live
    assert not profile.exists()
