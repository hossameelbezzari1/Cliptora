"""Normalized workflow connection value object."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Connection:
    source_id: str
    target_id: str
    source_handle: str = "main"
    target_handle: str = "input"

    @classmethod
    def from_nodes(cls, source_id: str, target: dict) -> "Connection":
        settings = target.get("settings") or {}
        source_handles = settings.get("__cliptora_ui_source_handles") or {}
        target_handles = settings.get("__cliptora_ui_target_handles") or {}
        return cls(
            source_id=source_id,
            target_id=str(target.get("id") or ""),
            source_handle=str(source_handles.get(source_id) or "main"),
            target_handle=str(target_handles.get(source_id) or "input"),
        )
