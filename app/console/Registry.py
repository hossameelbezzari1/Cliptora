"""Validated, class-based Command Registry (no dynamic imports or string resolution)."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from app.console.Command import Command, ConsoleError, ExitCode

_COMMAND_NAME_RE = re.compile(r"^[a-z][a-z0-9]*(?:[:_-][a-z0-9]+)*$")


class CommandRegistry:
    """Stores trusted Command classes registered via direct class references."""

    def __init__(self) -> None:
        self._commands: dict[str, type[Command]] = {}
        self._aliases: dict[str, str] = {}

    def register(self, command_cls: type[Command]) -> CommandRegistry:
        if not isinstance(command_cls, type) or not issubclass(command_cls, Command) or command_cls is Command:
            raise TypeError(f"Expected a concrete Command subclass, got {command_cls!r}")
        name = (command_cls.name or "").strip()
        if not name or not _COMMAND_NAME_RE.fullmatch(name):
            raise ValueError(f"Invalid command name {name!r} on {command_cls.__name__}")
        if name in self._commands and self._commands[name] is not command_cls:
            raise ValueError(
                f"Duplicate command registration for {name!r}: "
                f"{self._commands[name].__name__} vs {command_cls.__name__}"
            )
        self._commands[name] = command_cls
        for alias in command_cls.aliases:
            clean_alias = alias.strip()
            if not clean_alias or not _COMMAND_NAME_RE.fullmatch(clean_alias):
                raise ValueError(f"Invalid alias {alias!r} on {command_cls.__name__}")
            if clean_alias in self._commands or (
                clean_alias in self._aliases and self._aliases[clean_alias] != name
            ):
                raise ValueError(f"Alias collision for {clean_alias!r}")
            self._aliases[clean_alias] = name
        return self

    def register_many(self, command_classes: Iterable[type[Command]]) -> CommandRegistry:
        for command_cls in command_classes:
            self.register(command_cls)
        return self

    def has(self, name: str) -> bool:
        key = name.strip()
        return key in self._commands or key in self._aliases

    def resolve(self, name: str) -> type[Command]:
        key = name.strip()
        canonical = self._aliases.get(key, key)
        command_cls = self._commands.get(canonical)
        if command_cls is None:
            raise ConsoleError(
                f"Unknown command: {name!r}. Run 'list' to see available commands.",
                code="unknown_command",
                exit_code=ExitCode.VALIDATION_ERROR,
            )
        return command_cls

    def all(self) -> list[type[Command]]:
        return [self._commands[k] for k in sorted(self._commands)]

    def names(self) -> list[str]:
        return sorted(self._commands)

    def groups(self) -> dict[str, list[type[Command]]]:
        grouped: dict[str, list[type[Command]]] = defaultdict(list)
        for command_cls in self.all():
            grouped[command_cls.group].append(command_cls)
        return dict(sorted(grouped.items()))

    def capabilities(self) -> dict[str, Any]:
        commands = [cmd.describe() for cmd in self.all()]
        return {
            "count": len(commands),
            "groups": sorted({cmd["group"] for cmd in commands}),
            "commands": commands,
        }


__all__ = ["CommandRegistry"]
