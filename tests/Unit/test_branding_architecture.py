"""Comprehensive tests for Brand-Agnostic Architecture and stable technical identity."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.console.Commands import sync_extension_branding
from app.core.Application import Application
from app.core.Config import BrandingSettings, PROJECT_ROOT, Settings
from app.core.Security import optional_user
from config import config
from routes import api as api_routes
from routes import web as web_routes
from routes import webhooks as webhook_routes


def test_branding_settings_defaults_and_overrides():
    default_cfg = Settings(_env_file=None)
    assert isinstance(default_cfg.branding, BrandingSettings)
    assert default_cfg.app_id == "cliptora"
    assert default_cfg.branding.logo == "/assets/logo.png"
    assert default_cfg.branding.primary_color == "#7c3aed"

    custom = Settings(
        _env_file=None,
        app_name="Example Application",
        app_tagline="Creative Engine",
        app_description="Custom description for Example Application",
        app_logo="/assets/brand-light.svg",
        app_logo_dark="/assets/brand-dark.svg",
        app_favicon="/assets/favicon.ico",
        app_primary_color="#2563eb",
    )
    assert custom.branding.name == "Example Application"
    assert custom.branding.description == "Custom description for Example Application"
    assert custom.branding.logo == "/assets/brand-light.svg"
    assert custom.branding.logo_dark == "/assets/brand-dark.svg"
    assert custom.branding.favicon == "/assets/favicon.ico"
    assert custom.branding.primary_color == "#2563eb"

    # Changing APP_NAME must NEVER alter stable technical identifiers
    assert custom.app_id == "cliptora"
    assert custom.session_cookie == "cliptora_session"
    assert custom.csrf_cookie == "cliptora_csrf"
    assert custom.db_database == "cliptora_v2"
    assert config("branding.primary_color", cfg=custom) == "#2563eb"


def test_rebranding_updates_openapi_pages_and_shared_props_without_breaking_technical_id(monkeypatch):
    rebranded = Settings(
        _env_file=None,
        app_name="Example Application",
        app_tagline="Next-Gen Studio",
        app_description="Brand-agnostic video workflow platform",
        app_logo="/assets/example-logo.svg",
        app_primary_color="#0ea5e9",
        app_version="4.1.0",
        secret_key="super-secret-do-not-expose",
    )
    monkeypatch.setattr("app.core.Inertia.settings", lambda: rebranded)
    monkeypatch.setattr("app.http.middleware.BuiltinMiddleware.settings", lambda: rebranded)

    test_app = (
        Application.configure(use_default_registry=False)
        .with_settings(lambda: rebranded)
        .with_routing(
            web=web_routes.register,
            api=api_routes.register,
            webhooks=webhook_routes.register,
            health="/api/v1/health",
        )
        .with_logging(False)
        .create()
    )

    # 1. FastAPI OpenAPI metadata reflects configured branding
    schema = test_app.openapi()
    assert schema["info"]["title"] == "Example Application"
    assert schema["info"]["description"] == "Brand-agnostic video workflow platform"
    assert schema["info"]["version"] == "4.1.0"

    client = TestClient(test_app)

    # 2. Health endpoint reports new display name while preserving stable technical service ID
    health = client.get("/api/v1/health").json()
    assert health["app"] == "Example Application"
    assert health["service"] == "cliptora-api"

    # 3. Guest login & register pages reflect configured branding
    login_html = client.get("/login")
    assert login_html.status_code == 200
    assert "<title>Sign in — Example Application</title>" in login_html.text

    reg_html = client.get("/register")
    assert reg_html.status_code == 200
    assert "<title>Create account — Example Application</title>" in reg_html.text

    # 4. Authenticated dashboard Inertia shared props expose whitelisted branding and zero secrets
    fake_user = SimpleNamespace(
        id=1,
        email="user@example.test",
        display_name="User",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    test_app.dependency_overrides[optional_user] = lambda: fake_user
    dash = client.get("/dashboard", headers={"X-Inertia": "true"})
    assert dash.status_code == 200
    shared_app = dash.json()["props"]["app"]
    assert shared_app["name"] == "Example Application"
    assert shared_app["branding"]["logo"] == "/assets/example-logo.svg"
    assert shared_app["branding"]["primaryColor"] == "#0ea5e9"
    assert "super-secret-do-not-expose" not in dash.text


def test_extension_branding_generator_updates_display_fields_and_preserves_key(tmp_path: Path):
    src_manifest = json.loads((PROJECT_ROOT / "extension" / "manifest.json").read_text(encoding="utf-8"))
    original_key = src_manifest["key"]

    ext_copy = tmp_path / "extension"
    ext_copy.mkdir()
    (ext_copy / "manifest.json").write_text(json.dumps(src_manifest, indent=2), encoding="utf-8")

    custom = Settings(
        _env_file=None,
        app_name="Example Application",
        app_tagline="Studio",
        app_primary_color="#16a34a",
    )
    updated = sync_extension_branding(extension_dir=ext_copy, cfg=custom)

    assert updated["key"] == original_key
    assert updated["name"] == "Example Application Browser Agent"
    assert updated["description"] == "Authorized browser execution agent for Example Application workflows."
    assert updated["action"]["default_title"] == "Example Application Browser Bridge"

    branding_js = (ext_copy / "branding.js").read_text(encoding="utf-8")
    assert "Example Application" in branding_js
    assert "#16a34a" in branding_js
