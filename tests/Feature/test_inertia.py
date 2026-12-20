"""Feature tests for Laravel-style `Inertia.render()` routes and protocol."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.core.Inertia import Inertia, always, lazy
from app.core.Security import optional_user
from main import app


def _extract_embedded_page(html_text: str) -> dict:
    match = re.search(
        r'<script id="inertia-page" type="application/json">(.*?)</script>',
        html_text,
        re.DOTALL,
    )
    assert match is not None, "Expected embedded #inertia-page script tag in HTML response"
    return json.loads(match.group(1))


def test_guest_initial_visit_renders_html_with_embedded_inertia_payload():
    client = TestClient(app)
    res = client.get("/login")
    assert res.status_code == 200
    assert "text/html" in res.headers.get("content-type", "")
    assert "X-Inertia" in res.headers.get("vary", "")
    assert "<title>Sign in — Cliptora</title>" in res.text

    page = _extract_embedded_page(res.text)
    assert page["component"] == "auth/LoginPage"
    assert page["url"] == "/login"
    assert page["route"] == "/login"
    assert page["props"]["auth"] == {"user": None}


def test_guest_inertia_xhr_visit_returns_json_protocol():
    client = TestClient(app)
    res = client.get("/register", headers={"X-Inertia": "true"})
    assert res.status_code == 200
    assert res.headers.get("x-inertia") == "true"
    assert "X-Inertia" in res.headers.get("vary", "")

    page = res.json()
    assert page["component"] == "auth/RegisterPage"
    assert page["url"] == "/register"
    assert page["props"]["auth"] == {"user": None}


def test_protected_routes_redirect_guests_to_login():
    client = TestClient(app)

    dash = client.get("/dashboard", follow_redirects=False)
    assert dash.status_code == 302
    assert dash.headers["location"] == "/login"

    editor = client.get("/projects/42/editor", follow_redirects=False)
    assert editor.status_code == 302
    assert editor.headers["location"] == "/login?from=/projects/42/editor"

    # Following redirect with X-Inertia: true lands cleanly on auth/LoginPage JSON.
    followed = client.get("/projects/42/editor", headers={"X-Inertia": "true"}, follow_redirects=True)
    assert followed.status_code == 200
    assert followed.headers.get("x-inertia") == "true"
    assert followed.json()["component"] == "auth/LoginPage"


def test_authenticated_inertia_routes_render_expected_components_and_props():
    fake_user = SimpleNamespace(
        id=7,
        email="creator@cliptora.test",
        display_name="Creator",
        created_at=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc),
    )
    app.dependency_overrides[optional_user] = lambda: fake_user
    try:
        client = TestClient(app)

        # Logged-in visitor on /login redirects to /dashboard
        login_res = client.get("/login", follow_redirects=False)
        assert login_res.status_code == 302
        assert login_res.headers["location"] == "/dashboard"

        dash = client.get("/dashboard", headers={"X-Inertia": "true"})
        assert dash.status_code == 200
        assert dash.json()["component"] == "HomePage"
        assert dash.json()["props"]["auth"]["user"]["email"] == "creator@cliptora.test"

        editor = client.get("/projects/42/editor", headers={"X-Inertia": "true"})
        assert editor.status_code == 200
        payload = editor.json()
        assert payload["component"] == "editor/EditorPage"
        assert payload["route"] == "/projects/:id/editor"
        assert payload["props"]["projectId"] == 42

        wf = client.get("/projects/42/workflows/9", headers={"X-Inertia": "true"})
        assert wf.status_code == 200
        wf_payload = wf.json()
        assert wf_payload["component"] == "workflows/index"
        assert wf_payload["route"] == "/projects/:id/workflows/:workflowId"
        assert wf_payload["props"]["projectId"] == 42
        assert wf_payload["props"]["workflowId"] == "9"

        tg = client.get("/settings/telegram", headers={"X-Inertia": "true"})
        assert tg.status_code == 200
        assert tg.json()["component"] == "settings/TelegramManagerPage"
    finally:
        app.dependency_overrides.pop(optional_user, None)


def test_partial_reloads_lazy_props_version_conflict_and_xss_escaping():
    mini = FastAPI()
    lazy_calls = 0

    @mini.get("/demo")
    def demo(request: Request):
        def load_heavy():
            nonlocal lazy_calls
            lazy_calls += 1
            return {"count": 99}

        return Inertia.render(
            request,
            "HomePage",
            {
                "auth": always({"user": {"id": 1}}),
                "summary": "<b></script><img src=x></b>",
                "heavy": lazy(load_heavy),
            },
            title="Demo <Script>",
        )

    client = TestClient(mini)

    # 1. Full HTML render escapes script breakouts and skips lazy props.
    html_res = client.get("/demo")
    assert html_res.status_code == 200
    assert "</script><img" not in html_res.text
    assert "\\u003c/script\\u003e" in html_res.text
    assert "<title>Demo &lt;Script&gt;</title>" in html_res.text
    embedded = _extract_embedded_page(html_res.text)
    assert "heavy" not in embedded["props"]
    assert lazy_calls == 0

    # 2. Partial reload evaluates ONLY requested lazy prop + always() props.
    partial = client.get(
        "/demo",
        headers={
            "X-Inertia": "true",
            "X-Inertia-Partial-Component": "HomePage",
            "X-Inertia-Partial-Data": "heavy",
        },
    )
    assert partial.status_code == 200
    assert partial.json()["props"] == {
        "auth": {"user": {"id": 1}},
        "heavy": {"count": 99},
    }
    assert lazy_calls == 1

    # 3. Stale X-Inertia-Version returns 409 + X-Inertia-Location.
    stale = client.get(
        "/demo",
        headers={"X-Inertia": "true", "X-Inertia-Version": "outdated-build-hash"},
    )
    assert stale.status_code == 409
    assert stale.headers["x-inertia-location"] == "/demo"


def test_inertia_rejects_unsafe_component_names():
    mini = FastAPI()

    @mini.get("/bad")
    def bad(request: Request):
        return Inertia.render(request, "../etc/passwd")

    client = TestClient(mini, raise_server_exceptions=True)
    with pytest.raises(ValueError, match="Invalid Inertia page component"):
        client.get("/bad")
