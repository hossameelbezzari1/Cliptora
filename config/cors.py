"""Laravel-style CORS and trusted-origin configuration (`config/cors.py`)."""

from __future__ import annotations

from typing import Any

from app.core.Config import Settings, settings
from app.services.BrowserBridgeService import EXPECTED_EXTENSION_ID


def cors_config(cfg: Settings | None = None) -> dict[str, Any]:
    s = cfg or settings()
    return {
        "allow_origins": [
            s.frontend_origin,
            f"chrome-extension://{EXPECTED_EXTENSION_ID}",
        ],
        "allow_credentials": True,
        "allow_methods": ["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        "allow_headers": [
            "Content-Type",
            "X-CSRF-Token",
            "X-Inertia",
            "X-Inertia-Version",
            "X-Inertia-Partial-Component",
            "X-Inertia-Partial-Data",
            "X-Request-ID",
        ],
        "expose_headers": [
            "X-Request-ID",
            "X-RateLimit-Limit",
            "X-RateLimit-Remaining",
            "Retry-After",
            "X-Inertia",
            "X-Inertia-Location",
        ],
    }
