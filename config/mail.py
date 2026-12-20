"""Laravel-style mail configuration (`config/mail.py`)."""

from __future__ import annotations

from typing import Any

from app.core.Config import Settings, settings


def mail_config(cfg: Settings | None = None) -> dict[str, Any]:
    s = cfg or settings()
    return {
        "default": s.mail_mailer,
        "mailers": {
            "smtp": {
                "transport": "smtp",
                "host": s.smtp_host,
                "port": s.smtp_port,
                "encryption": s.smtp_security,
                "username": s.smtp_username,
            }
        },
        "from": {
            "address": s.smtp_from,
            "name": s.effective_mail_from_name,
        },
        "allow_local_reset_links": s.allow_local_reset_links,
    }
