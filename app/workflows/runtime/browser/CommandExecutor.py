"""Bounded command dispatcher shared by browser runtime adapters."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any


class CommandExecutor:
    def __init__(self, handlers: dict[str, Callable[[dict], Any]], *, limit: int = 100) -> None:
        self._handlers = dict(handlers)
        self._limit = max(1, min(int(limit), 100))

    def execute(self, commands: list[dict]) -> list[Any]:
        if not isinstance(commands, list) or len(commands) > self._limit:
            raise ValueError(f"Browser commands must contain at most {self._limit} actions")
        results: list[Any] = []
        for command in commands:
            if not isinstance(command, dict):
                raise ValueError("Browser command must be an object")
            name = command.get("command")
            handler = self._handlers.get(str(name))
            if handler is None:
                raise ValueError(f"Unsupported browser command: {name}")
            results.append(handler(command))
        return results
