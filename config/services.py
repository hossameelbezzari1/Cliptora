"""Laravel-style third-party services and queue configuration (`config/services.py`)."""

from __future__ import annotations

from typing import Any

from app.core.Config import Settings, settings


def services_config(cfg: Settings | None = None) -> dict[str, Any]:
    s = cfg or settings()
    allowed_hosts = [
        host.strip()
        for host in s.workflow_http_allowed_hosts.split(",")
        if host.strip()
    ]
    ollama_hosts = [
        host.strip()
        for host in s.ollama_allowed_hosts.split(",")
        if host.strip()
    ]
    return {
        "queue": {
            "connection": s.queue_connection,
            "redis_url": s.redis_url,
        },
        "workflow": {
            "max_upload_mb": s.workflow_max_upload_mb,
            "http_allowed_hosts": allowed_hosts,
        },
        "telegram": {
            "configured": bool(s.cliptora_telegram_bot_token.strip()),
        },
        "openai": {
            "configured": bool(s.openai_api_key.get_secret_value().strip()),
            "model": s.openai_model,
        },
        "ollama": {
            "base_url": s.ollama_base_url,
            "allowed_hosts": ollama_hosts,
        },
    }
