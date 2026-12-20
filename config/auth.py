"""Laravel-style authentication configuration (`config/auth.py`)."""

from __future__ import annotations

from typing import Any

from app.core.Config import Settings, settings


def auth_config(cfg: Settings | None = None) -> dict[str, Any]:
    s = cfg or settings()
    return {
        "defaults": {
            "guard": "session",
            "passwords": "users",
        },
        "guards": {
            "session": {
                "driver": "session",
                "cookie": s.session_cookie,
                "provider": "users",
            },
            "token": {
                "driver": "bearer",
                "provider": "users",
            },
        },
        "providers": {
            "users": {
                "driver": "sqlalchemy",
                "model": "app.models.User:User",
            },
        },
        "passwords": {
            "users": {
                "expire_minutes": 30,
                "throttle_seconds": 60,
            },
        },
    }
