"""Runtime registry decoupled from node discovery."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

RuntimeHandler = Callable[..., Any]


class RuntimeRegistry:
    def __init__(self) -> None:
        self._handlers: dict[str, RuntimeHandler] = {}

    def register(self, name: str, handler: RuntimeHandler) -> None:
        if not name or name in self._handlers:
            raise ValueError(f"Runtime already registered: {name}")
        self._handlers[name] = handler

    def resolve(self, name: str) -> RuntimeHandler:
        try:
            return self._handlers[name]
        except KeyError as exc:
            raise ValueError(f"Unknown workflow runtime: {name}") from exc

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._handlers))


runtime_registry = RuntimeRegistry()
