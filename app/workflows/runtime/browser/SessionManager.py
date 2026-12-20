"""Normalize browser session configuration and lifecycle decisions."""
from __future__ import annotations


class SessionManager:
    @staticmethod
    def should_close(settings: dict) -> bool:
        if settings.get("keep_tab_open") is True:
            return False
        return settings.get("close_managed_tabs", True) is not False

    @staticmethod
    def storage_state_reference(settings: dict) -> str | None:
        value = settings.get("storage_state_input")
        return value.strip() if isinstance(value, str) and value.strip() else None
