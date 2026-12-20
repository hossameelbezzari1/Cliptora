"""Core OOP Command contract, typed metadata, I/O, and execution context.

Brand-agnostic and reusable by both the Application Console (`python console`)
and future domain-specific CLIs (such as a dedicated Workflow CLI).
"""

from __future__ import annotations

import json
import sys
import threading
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, ClassVar, TextIO

from sqlalchemy.orm import Session


class SideEffect(str, Enum):
    """Classification of a command's side effects for operators and AI agents."""

    READ_ONLY = "read_only"
    WRITE_LOCAL = "write_local"
    WRITE_DATABASE = "write_database"
    WRITE_EXTERNAL = "write_external"
    EXTERNAL_COMMUNICATION = "external_communication"
    EXTERNAL_PUBLICATION = "external_publication"
    CREDENTIAL_SENSITIVE = "credential_sensitive"
    DESTRUCTIVE = "destructive"


class AuthRequirement(str, Enum):
    """Authorization level required before a command executes."""

    NONE = "none"
    USER = "user"
    ADMIN = "admin"


class ExitCode(int, Enum):
    """Standardized, machine-predictable CLI exit codes."""

    OK = 0
    ERROR = 1
    VALIDATION_ERROR = 2
    UNAUTHORIZED = 3
    NOT_FOUND = 4
    CONFLICT = 5
    CANCELLED = 130


class ConsoleError(Exception):
    """Structured exception carrying an exit code and machine-readable details."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "console_error",
        exit_code: int = ExitCode.ERROR,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.exit_code = int(exit_code)
        self.details = details or {}


def _type_name(py_type: type) -> str:
    mapping = {
        str: "string",
        int: "integer",
        float: "number",
        bool: "boolean",
        dict: "object",
        list: "array",
    }
    return mapping.get(py_type, "string")


def _coerce_value(raw: Any, target_type: type, label: str) -> Any:
    if raw is None:
        return None
    if target_type is bool:
        if isinstance(raw, bool):
            return raw
        text = str(raw).strip().lower()
        if text in {"1", "true", "yes", "y", "on"}:
            return True
        if text in {"0", "false", "no", "n", "off"}:
            return False
        raise ConsoleError(
            f"Invalid boolean value for {label}: {raw!r}",
            code="validation_error",
            exit_code=ExitCode.VALIDATION_ERROR,
        )
    if target_type is int:
        if isinstance(raw, bool):
            raise ConsoleError(
                f"Invalid integer value for {label}: {raw!r}",
                code="validation_error",
                exit_code=ExitCode.VALIDATION_ERROR,
            )
        try:
            return int(raw)
        except (TypeError, ValueError) as exc:
            raise ConsoleError(
                f"Invalid integer value for {label}: {raw!r}",
                code="validation_error",
                exit_code=ExitCode.VALIDATION_ERROR,
            ) from exc
    if target_type is float:
        if isinstance(raw, bool):
            raise ConsoleError(
                f"Invalid number value for {label}: {raw!r}",
                code="validation_error",
                exit_code=ExitCode.VALIDATION_ERROR,
            )
        try:
            value = float(raw)
        except (TypeError, ValueError) as exc:
            raise ConsoleError(
                f"Invalid number value for {label}: {raw!r}",
                code="validation_error",
                exit_code=ExitCode.VALIDATION_ERROR,
            ) from exc
        if value != value or value in (float("inf"), float("-inf")):
            raise ConsoleError(
                f"Number value for {label} must be finite.",
                code="validation_error",
                exit_code=ExitCode.VALIDATION_ERROR,
            )
        return value
    if target_type in (dict, list):
        if isinstance(raw, target_type):
            return raw
        if isinstance(raw, str):
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ConsoleError(
                    f"Invalid JSON for {label}: {exc.msg}",
                    code="validation_error",
                    exit_code=ExitCode.VALIDATION_ERROR,
                ) from exc
            if not isinstance(parsed, target_type):
                raise ConsoleError(
                    f"Expected JSON {_type_name(target_type)} for {label}.",
                    code="validation_error",
                    exit_code=ExitCode.VALIDATION_ERROR,
                )
            return parsed
        raise ConsoleError(
            f"Expected {_type_name(target_type)} for {label}.",
            code="validation_error",
            exit_code=ExitCode.VALIDATION_ERROR,
        )
    return str(raw)


@dataclass(frozen=True)
class ArgumentSpec:
    """Typed positional argument definition."""

    name: str
    description: str = ""
    arg_type: type = str
    required: bool = True
    default: Any = None
    choices: tuple[Any, ...] = ()
    validator: Callable[[Any], Any] | None = None

    def coerce_and_validate(self, raw: Any) -> Any:
        if raw is None:
            if self.required and self.default is None:
                raise ConsoleError(
                    f"Missing required argument: {self.name}",
                    code="validation_error",
                    exit_code=ExitCode.VALIDATION_ERROR,
                )
            value = self.default
        else:
            value = _coerce_value(raw, self.arg_type, self.name)
        if value is not None and self.choices and value not in self.choices:
            allowed = ", ".join(str(c) for c in self.choices)
            raise ConsoleError(
                f"Invalid value {value!r} for argument '{self.name}'. Allowed: {allowed}",
                code="validation_error",
                exit_code=ExitCode.VALIDATION_ERROR,
            )
        if value is not None and self.validator is not None:
            value = self.validator(value)
        return value

    def to_schema(self) -> dict[str, Any]:
        schema: dict[str, Any] = {
            "name": self.name,
            "description": self.description,
            "type": _type_name(self.arg_type),
            "required": self.required,
            "default": self.default,
        }
        if self.choices:
            schema["enum"] = list(self.choices)
        return schema


@dataclass(frozen=True)
class OptionSpec:
    """Typed named CLI option definition."""

    name: str
    description: str = ""
    short: str | None = None
    option_type: type = str
    default: Any = None
    required: bool = False
    is_flag: bool = False
    multiple: bool = False
    choices: tuple[Any, ...] = ()
    validator: Callable[[Any], Any] | None = None

    @property
    def dest(self) -> str:
        return self.name.lstrip("-").replace("-", "_")

    @property
    def cli_flag(self) -> str:
        clean = self.name.lstrip("-")
        return f"--{clean}"

    def coerce_and_validate(self, raw: Any) -> Any:
        if raw is None:
            if self.required and self.default is None:
                raise ConsoleError(
                    f"Missing required option: {self.cli_flag}",
                    code="validation_error",
                    exit_code=ExitCode.VALIDATION_ERROR,
                )
            return list(self.default) if (self.multiple and isinstance(self.default, (list, tuple))) else self.default

        if self.multiple:
            items = raw if isinstance(raw, list) else [raw]
            coerced = [_coerce_value(item, self.option_type, self.cli_flag) for item in items]
            for item in coerced:
                if self.choices and item not in self.choices:
                    allowed = ", ".join(str(c) for c in self.choices)
                    raise ConsoleError(
                        f"Invalid value {item!r} for option '{self.cli_flag}'. Allowed: {allowed}",
                        code="validation_error",
                        exit_code=ExitCode.VALIDATION_ERROR,
                    )
            if self.validator is not None:
                coerced = [self.validator(item) for item in coerced]
            return coerced

        value = _coerce_value(raw, bool if self.is_flag else self.option_type, self.cli_flag)
        if value is not None and self.choices and value not in self.choices:
            allowed = ", ".join(str(c) for c in self.choices)
            raise ConsoleError(
                f"Invalid value {value!r} for option '{self.cli_flag}'. Allowed: {allowed}",
                code="validation_error",
                exit_code=ExitCode.VALIDATION_ERROR,
            )
        if value is not None and self.validator is not None:
            value = self.validator(value)
        return value

    def to_schema(self) -> dict[str, Any]:
        schema: dict[str, Any] = {
            "name": self.dest,
            "flag": self.cli_flag,
            "short": self.short,
            "description": self.description,
            "type": "boolean" if self.is_flag else ("array" if self.multiple else _type_name(self.option_type)),
            "required": self.required,
            "default": self.default,
        }
        if self.choices:
            schema["enum"] = list(self.choices)
        return schema


@dataclass
class GlobalFlags:
    """Common CLI flags supported across all commands."""

    verbose: bool = False
    debug: bool = False
    json_mode: bool = False
    events_mode: str | None = None
    quiet: bool = False
    dry_run: bool = False
    no_interaction: bool = False
    yes: bool = False
    output_path: str | None = None
    input_path: str | None = None
    auth_token: str | None = None
    actor_email: str | None = None
    actor_password: str | None = None


class ConsoleIO:
    """Strict stdout/stderr separation so JSON output is never polluted by diagnostics."""

    def __init__(
        self,
        *,
        stdout: TextIO | None = None,
        stderr: TextIO | None = None,
        stdin: TextIO | None = None,
        flags: GlobalFlags | None = None,
    ) -> None:
        self.stdout = stdout or sys.stdout
        self.stderr = stderr or sys.stderr
        self.stdin = stdin or sys.stdin
        self.flags = flags or GlobalFlags()

    def _machine_stdout(self) -> bool:
        return bool(self.flags.json_mode or self.flags.events_mode == "ndjson")

    def write(self, text: str = "") -> None:
        if self.flags.quiet:
            return
        target = self.stderr if self._machine_stdout() else self.stdout
        print(text, file=target)

    def info(self, text: str) -> None:
        if self.flags.quiet:
            return
        target = self.stderr if self._machine_stdout() else self.stdout
        print(text, file=target)

    def verbose(self, text: str) -> None:
        if self.flags.verbose or self.flags.debug:
            print(text, file=self.stderr)

    def warning(self, text: str) -> None:
        if not self.flags.quiet:
            print(f"WARNING: {text}", file=self.stderr)

    def error(self, text: str) -> None:
        print(f"ERROR: {text}", file=self.stderr)

    def table(self, headers: list[str], rows: list[list[Any]]) -> None:
        if self.flags.quiet:
            return
        str_rows = [[str(cell if cell is not None else "") for cell in row] for row in rows]
        widths = [len(h) for h in headers]
        for row in str_rows:
            for idx, cell in enumerate(row):
                if idx < len(widths):
                    widths[idx] = max(widths[idx], len(cell))
        header_line = "  ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
        self.write(header_line)
        self.write("-" * len(header_line))
        for row in str_rows:
            self.write("  ".join(row[i].ljust(widths[i]) for i in range(len(headers))))

    def confirm(self, prompt: str, *, default: bool = False) -> bool:
        if self.flags.yes:
            return True
        if self.flags.no_interaction or self.flags.json_mode:
            return False
        if not getattr(self.stdin, "isatty", lambda: False)():
            return False
        suffix = " [Y/n]: " if default else " [y/N]: "
        print(prompt + suffix, end="", file=self.stderr, flush=True)
        answer = self.stdin.readline().strip().lower()
        if not answer:
            return default
        return answer in {"y", "yes"}

    def emit_json(self, payload: Any) -> None:
        serialized = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
        if self.flags.output_path:
            target = Path(self.flags.output_path)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(serialized + "\n", encoding="utf-8")
            self.verbose(f"Wrote JSON output to {target}")
        print(serialized, file=self.stdout)


@dataclass
class CommandResult:
    """Structured result returned by every Command execution."""

    data: Any = None
    message: str = ""
    exit_code: int = ExitCode.OK
    warnings: list[str] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)
    dry_run: bool = False

    def to_payload(self, *, command_name: str) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "ok": self.exit_code == ExitCode.OK,
            "command": command_name,
            "exit_code": int(self.exit_code),
            "dry_run": self.dry_run,
            "message": self.message,
            "data": self.data,
        }
        if self.warnings:
            payload["warnings"] = self.warnings
        if self.errors:
            payload["errors"] = self.errors
        return payload


@dataclass
class CommandContext:
    """Dependency-injected execution context provided to every Command."""

    settings: Any
    db_factory: Callable[[], Session]
    app_loader: Callable[[], Any]
    io: ConsoleIO
    flags: GlobalFlags
    registry: Any
    user: Any = None
    stdin_data: Any = None
    cancel_event: threading.Event = field(default_factory=threading.Event)

    def db_session(self) -> Session:
        return self.db_factory()

    def load_app(self) -> Any:
        return self.app_loader()

    @property
    def is_cancelled(self) -> bool:
        return self.cancel_event.is_set()

    def require_user(self) -> Any:
        if self.user is None:
            raise ConsoleError(
                "This command requires an authorized user identity. "
                "Provide --auth-token (or CONSOLE_AUTH_TOKEN) or verified --actor-email / --actor-password.",
                code="unauthorized",
                exit_code=ExitCode.UNAUTHORIZED,
            )
        return self.user

    def require_confirmation(self, action_description: str) -> None:
        if self.flags.dry_run:
            return
        if self.flags.yes:
            return
        if self.io.confirm(f"Confirm destructive action: {action_description}?"):
            return
        raise ConsoleError(
            f"Confirmation required for destructive action: {action_description}. "
            "Re-run with --yes to confirm or --dry-run to preview.",
            code="confirmation_required",
            exit_code=ExitCode.VALIDATION_ERROR,
        )


class Command(ABC):
    """Base class for all Console commands (synchronous or asynchronous)."""

    name: ClassVar[str] = ""
    description: ClassVar[str] = ""
    group: ClassVar[str] = "general"
    aliases: ClassVar[tuple[str, ...]] = ()
    arguments: ClassVar[tuple[ArgumentSpec, ...]] = ()
    options: ClassVar[tuple[OptionSpec, ...]] = ()
    output_schema: ClassVar[dict[str, Any]] = {"type": "object"}
    auth: ClassVar[AuthRequirement] = AuthRequirement.NONE
    required_permissions: ClassVar[tuple[str, ...]] = ()
    side_effect: ClassVar[SideEffect] = SideEffect.READ_ONLY
    requires_confirmation: ClassVar[bool] = False
    supports_progress: ClassVar[bool] = False
    execution_modes: ClassVar[tuple[str, ...]] = ("sync",)

    @classmethod
    def input_schema(cls) -> dict[str, Any]:
        properties: dict[str, Any] = {}
        required: list[str] = []
        for arg in cls.arguments:
            properties[arg.name] = {
                "type": _type_name(arg.arg_type),
                "description": arg.description,
                **({"enum": list(arg.choices)} if arg.choices else {}),
                **({"default": arg.default} if arg.default is not None else {}),
            }
            if arg.required and arg.default is None:
                required.append(arg.name)
        for opt in cls.options:
            properties[opt.dest] = {
                "type": "boolean" if opt.is_flag else ("array" if opt.multiple else _type_name(opt.option_type)),
                "description": opt.description,
                **({"enum": list(opt.choices)} if opt.choices else {}),
                **({"default": opt.default} if opt.default is not None else {}),
            }
            if opt.required and opt.default is None:
                required.append(opt.dest)
        return {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        }

    @classmethod
    def describe(cls) -> dict[str, Any]:
        """Generate machine-readable capability metadata directly from class definitions."""
        return {
            "name": cls.name,
            "description": cls.description,
            "group": cls.group,
            "aliases": list(cls.aliases),
            "auth": cls.auth.value,
            "required_permissions": list(cls.required_permissions),
            "side_effect": cls.side_effect.value,
            "requires_confirmation": cls.requires_confirmation,
            "supports_progress": cls.supports_progress,
            "execution_modes": list(cls.execution_modes),
            "arguments": [arg.to_schema() for arg in cls.arguments],
            "options": [opt.to_schema() for opt in cls.options],
            "input_schema": cls.input_schema(),
            "output_schema": cls.output_schema,
        }

    @abstractmethod
    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> Any:
        """Execute command logic. May be sync (`def`) or async (`async def`)."""

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        """Default human-readable formatter (overridable by concrete commands)."""
        if result.message:
            io.info(result.message)
        if result.data is not None and not result.message:
            io.write(json.dumps(result.data, indent=2, ensure_ascii=False, default=str))


__all__ = [
    "ArgumentSpec",
    "AuthRequirement",
    "Command",
    "CommandContext",
    "CommandResult",
    "ConsoleError",
    "ConsoleIO",
    "ExitCode",
    "GlobalFlags",
    "OptionSpec",
    "SideEffect",
]
