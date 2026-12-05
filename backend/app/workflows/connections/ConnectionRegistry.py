"""Registry for domain-specific typed connection validators."""
from __future__ import annotations

from collections.abc import Callable

ConnectionRule = Callable[[str, str], bool]


class ConnectionRegistry:
    def __init__(self) -> None:
        self._rules: dict[str, ConnectionRule] = {}

    def register(self, target_type: str, rule: ConnectionRule) -> None:
        if not target_type or target_type in self._rules:
            raise ValueError(f"Connection rule already registered: {target_type}")
        self._rules[target_type] = rule

    def accepts(self, target_type: str, source_type: str, port: str) -> bool:
        rule = self._rules.get(target_type)
        return bool(rule and rule(source_type, port))


connection_registry = ConnectionRegistry()
