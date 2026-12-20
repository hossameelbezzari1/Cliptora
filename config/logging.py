"""Laravel-style logging configuration (`config/logging.py`)."""

from __future__ import annotations

from typing import Any

from app.core.Config import Settings, settings


def logging_config(cfg: Settings | None = None) -> dict[str, Any]:
    s = cfg or settings()
    return {
        "default": s.log_channel,
        "level": s.log_level,
        "file": s.log_file,
        "channels": {
            "single": {
                "driver": "single",
                "path": s.log_file or str((s.storage_path / "logs" / "cliptora.log").resolve()),
                "level": s.log_level,
            }
        },
    }
