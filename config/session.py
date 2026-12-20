"""Laravel-style session and cookie configuration (`config/session.py`)."""

from __future__ import annotations

from typing import Any

from app.core.Config import Settings, settings


def session_config(cfg: Settings | None = None) -> dict[str, Any]:
    s = cfg or settings()
    return {
        "lifetime_days": s.session_days,
        "cookie": s.session_cookie,
        "csrf_cookie": s.csrf_cookie,
        "same_site": s.session_same_site,
        "secure": s.effective_session_secure,
        "http_only": True,
        "path": "/",
    }
