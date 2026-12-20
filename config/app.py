"""Laravel-style application configuration (`config/app.py`)."""

from __future__ import annotations

from typing import Any

from app.core.Config import Settings, settings


def app_config(cfg: Settings | None = None) -> dict[str, Any]:
    s = cfg or settings()
    return {
        "id": s.app_id,
        "name": s.app_name,
        "tagline": s.app_tagline,
        "description": s.branding.description,
        "slug": s.app_slug,
        "version": s.app_version,
        "env": s.app_env,
        "debug": s.debug,
        "url": s.frontend_origin,
        "backend_url": s.backend_url,
        "timezone": s.app_timezone,
        "locale": s.app_locale,
        "fallback_locale": s.app_fallback_locale,
        "key": s.secret_key,
        "maintenance": s.app_maintenance_mode,
        "support_email": s.app_support_email,
        "max_upload_mb": s.max_upload_mb,
    }


def public_app_config(cfg: Settings | None = None) -> dict[str, Any]:
    return (cfg or settings()).public_app_config()
