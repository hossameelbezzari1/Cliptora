"""Own browser execution context metadata independently of providers."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class BrowserContext:
    provider: str
    session_id: str | None = None
    active_tab: int = 0
    data: dict[str, Any] = field(default_factory=dict)


class ContextManager:
    def __init__(self) -> None:
        self._contexts: dict[str, BrowserContext] = {}

    def put(self, node_id: str, context: BrowserContext) -> None:
        self._contexts[node_id] = context

    def get(self, node_id: str) -> BrowserContext | None:
        return self._contexts.get(node_id)

    def close(self, node_id: str) -> BrowserContext | None:
        return self._contexts.pop(node_id, None)
