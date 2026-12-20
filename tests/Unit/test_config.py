"""Tests for Laravel-style `.env`, `Settings`, `config()` helper, Inertia shared app props, and maintenance mode."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.Config import Settings
from config import config, env
from main import app


def test_laravel_env_file_variables_and_interpolation(tmp_path: Path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join([
            'APP_NAME="Nova Studio"',
            'APP_TAGLINE="Cinema Workflow Engine"',
            "APP_VERSION=4.2.0",
            "APP_ENV=production",
            "APP_DEBUG=",
            "APP_URL=https://nova.example.test",
            "APP_TIMEZONE=Africa/Casablanca",
            "APP_LOCALE=fr",
            "APP_KEY=super-secret-prod-key",
            "LOG_LEVEL=WARNING",
            "DB_HOST=db.internal",
            "DB_PORT=3307",
            "DB_DATABASE=nova_prod",
            "DB_USERNAME=nova_user",
            "DB_PASSWORD=p@ss:word",
            "SESSION_LIFETIME_DAYS=30",
            "SESSION_COOKIE=nova_session",
            "SESSION_SECURE_COOKIE=",
            "MAIL_HOST=smtp.nova.test",
            "MAIL_PORT=",
            "MAIL_ENCRYPTION=tls",
            "MAIL_FROM_ADDRESS=hello@nova.example.test",
            'MAIL_FROM_NAME="${APP_NAME}"',
            "QUEUE_CONNECTION=celery",
        ]),
        encoding="utf-8",
    )

    loaded = Settings(_env_file=env_file)
    assert loaded.app_name == "Nova Studio"
    assert loaded.app_tagline == "Cinema Workflow Engine"
    assert loaded.app_slug == "nova-studio"
    assert loaded.app_version == "4.2.0"
    assert loaded.production is True
    assert loaded.debug is False
    assert loaded.frontend_origin == "https://nova.example.test"
    assert loaded.app_timezone == "Africa/Casablanca"
    assert loaded.app_locale == "fr"
    assert loaded.secret_key == "super-secret-prod-key"
    assert loaded.log_level == "warning"
    assert loaded.database_url == "mysql+pymysql://nova_user:p%40ss%3Aword@db.internal:3307/nova_prod?charset=utf8mb4"
    assert loaded.session_days == 30
    assert loaded.session_cookie == "nova_session"
    assert loaded.effective_session_secure is True
    assert loaded.smtp_host == "smtp.nova.test"
    assert loaded.smtp_port == 587
    assert loaded.smtp_security == "starttls"
    assert loaded.smtp_from == "hello@nova.example.test"
    assert loaded.effective_mail_from_name == "Nova Studio"
    assert loaded.queue_connection == "celery"


def test_legacy_env_variables_remain_supported(tmp_path: Path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join([
            "ENVIRONMENT=development",
            "SECRET_KEY=legacy-secret",
            "FRONTEND_ORIGIN=http://localhost:5173",
            "SESSION_DAYS=7",
            "SMTP_HOST=mail.legacy.test",
            "SMTP_SECURITY=ssl",
            "SMTP_FROM=noreply@legacy.test",
            "WORKFLOW_QUEUE=celery",
            "DATABASE_URL=mysql+pymysql://root:@127.0.0.1:3306/legacy_db?charset=utf8mb4",
        ]),
        encoding="utf-8",
    )

    loaded = Settings(_env_file=env_file)
    assert loaded.is_local is True
    assert loaded.debug is True
    assert loaded.secret_key == "legacy-secret"
    assert loaded.session_days == 7
    assert loaded.smtp_host == "mail.legacy.test"
    assert loaded.smtp_security == "ssl"
    assert loaded.smtp_from == "noreply@legacy.test"
    assert loaded.queue_connection == "celery"
    assert loaded.database_url.endswith("/legacy_db?charset=utf8mb4")


def test_config_dot_notation_and_env_helper(monkeypatch):
    custom = Settings(
        _env_file=None,
        app_name="Atlas Studio",
        app_tagline="Smart Montage",
        environment="staging",
        log_level="info",
    )
    assert config("app.name", cfg=custom) == "Atlas Studio"
    assert config("app.tagline", cfg=custom) == "Smart Montage"
    assert config("app.slug", cfg=custom) == "atlas-studio"
    assert config("logging.level", cfg=custom) == "info"
    assert config("mail.from.name", cfg=custom) == "Atlas Studio"
    assert config("missing.nested.key", "fallback", cfg=custom) == "fallback"

    monkeypatch.setenv("TEST_LARAVEL_BOOL", "true")
    monkeypatch.setenv("TEST_LARAVEL_NULL", "null")
    monkeypatch.setenv("TEST_LARAVEL_QUOTED", '"Quoted Value"')
    assert env("TEST_LARAVEL_BOOL") is True
    assert env("TEST_LARAVEL_NULL") is None
    assert env("TEST_LARAVEL_QUOTED") == "Quoted Value"
    assert env("TEST_LARAVEL_ABSENT", "default") == "default"


def test_public_app_config_never_exposes_secrets():
    custom = Settings(
        _env_file=None,
        app_name="SecretSafe",
        secret_key="do-not-leak-app-key",
        smtp_password="do-not-leak-smtp-password",
        openai_api_key="sk-do-not-leak",
        cliptora_telegram_bot_token="123456:do-not-leak",
        database_url="mysql+pymysql://root:dbsecret@127.0.0.1:3306/app",
    )
    public = custom.public_app_config()
    serialized = str(public)
    assert public["name"] == "SecretSafe"
    assert "do-not-leak" not in serialized
    assert "dbsecret" not in serialized
    assert "key" not in public


def test_inertia_and_maintenance_mode_use_dynamic_app_config(monkeypatch):
    custom = Settings(
        _env_file=None,
        app_name="Studio Morocco",
        app_tagline="Fast AI Video",
        app_version="3.9.0",
        app_maintenance_mode=False,
    )
    monkeypatch.setattr("app.core.Inertia.settings", lambda: custom)
    monkeypatch.setattr("app.http.middleware.BuiltinMiddleware.settings", lambda: custom)
    monkeypatch.setattr("bootstrap.app.settings", lambda: custom)

    client = TestClient(app)

    login_html = client.get("/login")
    assert login_html.status_code == 200
    assert "<title>Sign in — Studio Morocco</title>" in login_html.text

    login_json = client.get("/login", headers={"X-Inertia": "true"})
    assert login_json.status_code == 200
    shared_app = login_json.json()["props"]["app"]
    assert shared_app["name"] == "Studio Morocco"
    assert shared_app["tagline"] == "Fast AI Video"
    assert shared_app["version"] == "3.9.0"

    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["app"] == "Studio Morocco"
    # Technical service identifier must remain stable regardless of APP_NAME branding
    assert health.json()["service"] == "cliptora-api"

    # Toggle maintenance mode on: /login returns 503, /api/v1/health stays 200
    custom.app_maintenance_mode = True
    blocked_web = client.get("/login")
    assert blocked_web.status_code == 503
    assert "Studio Morocco is under maintenance" in blocked_web.text

    blocked_api = client.get("/api/v1/auth/me")
    assert blocked_api.status_code == 503
    assert blocked_api.json()["maintenance"] is True

    health_during_maint = client.get("/api/v1/health")
    assert health_during_maint.status_code == 200
    assert health_during_maint.json()["maintenance"] is True
