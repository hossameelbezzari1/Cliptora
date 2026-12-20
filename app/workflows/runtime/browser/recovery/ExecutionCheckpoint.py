"""Serializable checkpoint for deterministic browser recovery."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class ExecutionCheckpoint:
    step: int
    url: str
    active_tab: int = 0
    completed_commands: list[int] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
