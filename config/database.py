"""Laravel-style database configuration (`config/database.py`)."""

from __future__ import annotations

from typing import Any

from app.core.Config import Settings, settings


def database_config(cfg: Settings | None = None) -> dict[str, Any]:
    s = cfg or settings()
    return {
        "default": s.db_connection,
        "url": s.database_url,
        "connections": {
            "mysql": {
                "driver": "mysql+pymysql",
                "url": s.database_url,
                "host": s.db_host,
                "port": s.db_port,
                "database": s.db_database,
                "username": s.db_username,
                "charset": s.db_charset,
            }
        },
    }
