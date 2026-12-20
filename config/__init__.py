"""Laravel-style application configuration registry and helpers.

Usage anywhere in Python:

    from config import config, env

    app_name = config("app.name")                # "Cliptora"
    log_level = config("logging.level", "info")  # "debug"
    disk = config("filesystems.default")         # "local"
"""

from __future__ import annotations

import os
from typing import Any

from app.core.Config import Settings, settings
from config.app import app_config, public_app_config
from config.auth import auth_config
from config.branding import branding_config
from config.cors import cors_config
from config.database import database_config
from config.filesystems import filesystem_disks
from config.logging import logging_config
from config.mail import mail_config
from config.services import services_config
from config.session import session_config


def env(key: str, default: Any = None) -> Any:
    """Read an environment variable with Laravel-style boolean/null parsing."""
    raw = os.environ.get(key)
    if raw is None:
        return default
    cleaned = raw.strip()
    lower = cleaned.lower()
    if lower in {"true", "(true)"}:
        return True
    if lower in {"false", "(false)"}:
        return False
    if lower in {"null", "(null)"}:
        return None
    if lower in {"empty", "(empty)"}:
        return ""
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in {'"', "'"}:
        return cleaned[1:-1]
    return cleaned


def all_config(cfg: Settings | None = None) -> dict[str, Any]:
    """Return the full Laravel-style configuration tree."""
    s = cfg or settings()
    return {
        "app": app_config(s),
        "auth": auth_config(s),
        "branding": branding_config(s),
        "cors": cors_config(s),
        "database": database_config(s),
        "filesystems": {
            "default": s.filesystem_disk,
            "storage_dir": s.storage_dir,
            "disks": filesystem_disks(s.storage_path),
        },
        "logging": logging_config(s),
        "mail": mail_config(s),
        "session": session_config(s),
        "services": services_config(s),
    }


def config(key: str | None = None, default: Any = None, *, cfg: Settings | None = None) -> Any:
    """Resolve a dot-notated configuration value, e.g. ``config('app.name')``."""
    tree = all_config(cfg)
    if not key:
        return tree
    current: Any = tree
    for segment in key.split("."):
        if isinstance(current, dict) and segment in current:
            current = current[segment]
        elif hasattr(current, segment):
            current = getattr(current, segment)
        else:
            return default
    return current


__all__ = [
    "all_config",
    "app_config",
    "config",
    "database_config",
    "env",
    "logging_config",
    "mail_config",
    "public_app_config",
    "services_config",
    "session_config",
]
