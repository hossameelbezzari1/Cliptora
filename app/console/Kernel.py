"""Console Kernel: argument parsing, DI lifecycle, authorization, and execution.

Shared execution engine for the Application Console (`python console`) and any
future domain-specific CLI entry points (e.g., Workflow CLI).
"""

from __future__ import annotations

import asyncio
import inspect
import json
import sys
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any, TextIO

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.console.Audit import ConsoleAuditLogger
from app.console.Auth import ConsoleAuthResolver
from app.console.Command import (
    AuthRequirement,
    Command,
    CommandContext,
    CommandResult,
    ConsoleError,
    ConsoleIO,
    ExitCode,
    GlobalFlags,
    SideEffect,
)
from app.console.Events import classify_error
from app.console.Registry import CommandRegistry
from app.core.Config import settings
from app.core.Database import SessionLocal
from app.exceptions.HttpExceptions import AuthorizationException
from app.policies.Policies import register_default_policies

_GLOBAL_VALUE_FLAGS: dict[str, str] = {
    "--output": "output_path",
    "-o": "output_path",
    "--input": "input_path",
    "-i": "input_path",
    "--events": "events_mode",
    "--auth-token": "auth_token",
    "--actor-email": "actor_email",
    "--actor-password": "actor_password",
}

_GLOBAL_BOOL_FLAGS: dict[str, str] = {
    "--verbose": "verbose",
    "-v": "verbose",
    "--debug": "debug",
    "--json": "json_mode",
    "--quiet": "quiet",
    "-q": "quiet",
    "--dry-run": "dry_run",
    "--no-interaction": "no_interaction",
    "-n": "no_interaction",
    "--yes": "yes",
    "-y": "yes",
}


def _default_app_loader() -> Any:
    from bootstrap.app import app

    return app


class ConsoleKernel:
    """Laravel Artisan-inspired Console Kernel."""

    def __init__(
        self,
        registry: CommandRegistry,
        *,
        prog: str = "python console",
        db_factory: Callable[[], Session] = SessionLocal,
        settings_provider: Callable[[], Any] = settings,
        app_loader: Callable[[], Any] = _default_app_loader,
        auth_resolver: ConsoleAuthResolver | None = None,
        stdout: TextIO | None = None,
        stderr: TextIO | None = None,
        stdin: TextIO | None = None,
        json_envelope: bool = True,
        audit_logger: ConsoleAuditLogger | None = None,
        surface: str = "cli",
    ) -> None:
        self.registry = registry
        self.prog = prog
        self.db_factory = db_factory
        self.settings_provider = settings_provider
        self.app_loader = app_loader
        self.auth_resolver = auth_resolver or ConsoleAuthResolver()
        self.stdout = stdout
        self.stderr = stderr
        self.stdin = stdin
        self.json_envelope = json_envelope
        self.audit_logger = audit_logger or ConsoleAuditLogger()
        self.surface = surface

    def _extract_global_flags(self, argv: list[str]) -> tuple[GlobalFlags, list[str], bool]:
        flags = GlobalFlags()
        remaining: list[str] = []
        help_requested = False
        idx = 0
        while idx < len(argv):
            token = argv[idx]
            if token in ("--help", "-h"):
                help_requested = True
                idx += 1
                continue
            if token in _GLOBAL_BOOL_FLAGS:
                setattr(flags, _GLOBAL_BOOL_FLAGS[token], True)
                idx += 1
                continue
            if token in _GLOBAL_VALUE_FLAGS:
                if idx + 1 >= len(argv):
                    raise ConsoleError(
                        f"Option {token} requires a value.",
                        code="validation_error",
                        exit_code=ExitCode.VALIDATION_ERROR,
                    )
                setattr(flags, _GLOBAL_VALUE_FLAGS[token], argv[idx + 1])
                idx += 2
                continue
            if token.startswith("--") and "=" in token:
                key, val = token.split("=", 1)
                if key in _GLOBAL_VALUE_FLAGS:
                    setattr(flags, _GLOBAL_VALUE_FLAGS[key], val)
                    idx += 1
                    continue
                if key in _GLOBAL_BOOL_FLAGS:
                    setattr(flags, _GLOBAL_BOOL_FLAGS[key], val.strip().lower() in {"1", "true", "yes"})
                    idx += 1
                    continue
            remaining.append(token)
            idx += 1
        return flags, remaining, help_requested

    def _load_input_payload(self, flags: GlobalFlags, io: ConsoleIO) -> Any:
        if not flags.input_path:
            return None
        if flags.input_path == "-":
            raw = io.stdin.read()
        else:
            path = Path(flags.input_path)
            if not path.is_file():
                raise ConsoleError(
                    f"Input file not found: {path}",
                    code="not_found",
                    exit_code=ExitCode.NOT_FOUND,
                )
            raw = path.read_text(encoding="utf-8")
        if not raw.strip():
            return {}
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ConsoleError(
                f"Failed to parse JSON input: {exc.msg}",
                code="validation_error",
                exit_code=ExitCode.VALIDATION_ERROR,
            ) from exc

    def _parse_command_tokens(
        self,
        command_cls: type[Command],
        tokens: list[str],
        stdin_data: Any,
    ) -> dict[str, Any]:
        opt_by_flag: dict[str, Any] = {}
        for opt in command_cls.options:
            opt_by_flag[opt.cli_flag] = opt
            if opt.short:
                opt_by_flag[opt.short] = opt

        raw_options: dict[str, Any] = {}
        positionals: list[str] = []
        idx = 0
        while idx < len(tokens):
            token = tokens[idx]
            if token == "--":
                positionals.extend(tokens[idx + 1 :])
                break
            if token.startswith("--") and "=" in token:
                flag_name, value = token.split("=", 1)
                spec = opt_by_flag.get(flag_name)
                if spec is None:
                    raise ConsoleError(
                        f"Unknown option '{flag_name}' for command '{command_cls.name}'.",
                        code="validation_error",
                        exit_code=ExitCode.VALIDATION_ERROR,
                    )
                if spec.multiple:
                    raw_options.setdefault(spec.dest, []).append(value)
                else:
                    raw_options[spec.dest] = value
                idx += 1
                continue
            if token in opt_by_flag:
                spec = opt_by_flag[token]
                if spec.is_flag:
                    raw_options[spec.dest] = True
                    idx += 1
                    continue
                if idx + 1 >= len(tokens):
                    raise ConsoleError(
                        f"Option '{token}' requires a value.",
                        code="validation_error",
                        exit_code=ExitCode.VALIDATION_ERROR,
                    )
                value = tokens[idx + 1]
                if spec.multiple:
                    raw_options.setdefault(spec.dest, []).append(value)
                else:
                    raw_options[spec.dest] = value
                idx += 2
                continue
            if token.startswith("-") and token != "-":
                raise ConsoleError(
                    f"Unknown option '{token}' for command '{command_cls.name}'.",
                    code="validation_error",
                    exit_code=ExitCode.VALIDATION_ERROR,
                )
            positionals.append(token)
            idx += 1

        if len(positionals) > len(command_cls.arguments):
            extra = positionals[len(command_cls.arguments) :]
            raise ConsoleError(
                f"Unexpected argument(s) for '{command_cls.name}': {', '.join(extra)}",
                code="validation_error",
                exit_code=ExitCode.VALIDATION_ERROR,
            )

        json_fallback = stdin_data if isinstance(stdin_data, dict) else {}
        parsed: dict[str, Any] = {}
        for pos_idx, arg_spec in enumerate(command_cls.arguments):
            if pos_idx < len(positionals):
                raw_val = positionals[pos_idx]
            elif arg_spec.name in json_fallback:
                raw_val = json_fallback[arg_spec.name]
            else:
                raw_val = None
            parsed[arg_spec.name] = arg_spec.coerce_and_validate(raw_val)

        for opt_spec in command_cls.options:
            if opt_spec.dest in raw_options:
                raw_val = raw_options[opt_spec.dest]
            elif opt_spec.dest in json_fallback:
                raw_val = json_fallback[opt_spec.dest]
            else:
                raw_val = None
            parsed[opt_spec.dest] = opt_spec.coerce_and_validate(raw_val)

        return parsed

    def _render_command_help(self, command_cls: type[Command], io: ConsoleIO) -> None:
        io.info(f"Command: {command_cls.name}")
        if command_cls.description:
            io.info(f"  {command_cls.description}")
        usage_parts = [self.prog, command_cls.name]
        for arg in command_cls.arguments:
            usage_parts.append(f"<{arg.name}>" if arg.required else f"[{arg.name}]")
        usage_parts.append("[options]")
        io.info(f"\nUsage:\n  {' '.join(usage_parts)}")
        io.info(
            f"\nMetadata:\n"
            f"  Group:        {command_cls.group}\n"
            f"  Auth:         {command_cls.auth.value}\n"
            f"  Side Effect:  {command_cls.side_effect.value}\n"
            f"  Confirmation: {'required' if command_cls.requires_confirmation else 'not required'}"
        )
        if command_cls.arguments:
            io.info("\nArguments:")
            for arg in command_cls.arguments:
                req = "required" if arg.required else f"optional, default={arg.default!r}"
                io.info(f"  {arg.name:<20} {arg.description} ({req})")
        if command_cls.options:
            io.info("\nOptions:")
            for opt in command_cls.options:
                flag_label = f"{opt.short}, {opt.cli_flag}" if opt.short else opt.cli_flag
                io.info(f"  {flag_label:<24} {opt.description}")
        io.info(
            "\nGlobal Options:\n"
            "  -h, --help               Show help\n"
            "  -v, --verbose            Enable verbose diagnostics on stderr\n"
            "  --debug                  Include stack traces on errors\n"
            "  --json                   Emit machine-readable JSON on stdout\n"
            "  -q, --quiet              Suppress non-essential output\n"
            "  --dry-run                Preview changes without side effects\n"
            "  -n, --no-interaction     Disable interactive prompts\n"
            "  -y, --yes                Auto-confirm destructive prompts\n"
            "  -i, --input <path|->     Load JSON arguments from file or stdin\n"
            "  -o, --output <path>      Write JSON output to file\n"
            "  --auth-token <token>     Session token for authorized commands\n"
            "  --actor-email <email>    Account email (requires --actor-password)"
        )

    def _emit_error(
        self,
        *,
        command_name: str,
        code: str,
        message: str,
        exit_code: int,
        io: ConsoleIO,
        flags: GlobalFlags,
        status_code: int | None = None,
        details: dict[str, Any] | None = None,
        exc: BaseException | None = None,
    ) -> int:
        structured = classify_error(message, code=code, status_code=status_code, details=details)
        error_entry: dict[str, Any] = {
            "code": code,
            **structured.to_dict(),
        }
        is_prod = False
        try:
            is_prod = bool(getattr(self.settings_provider(), "production", False))
        except Exception:
            pass
        if flags.debug and not is_prod and exc is not None:
            error_entry["traceback"] = traceback.format_exc()
        if flags.json_mode:
            result = CommandResult(
                data=None,
                message=message,
                exit_code=exit_code,
                errors=[error_entry],
                dry_run=flags.dry_run,
            )
            io.emit_json(result.to_payload(command_name=command_name))
        elif flags.events_mode == "ndjson":
            print(
                json.dumps({"event": "command.error", "command": command_name, "error": error_entry}, ensure_ascii=False),
                file=io.stdout,
                flush=True,
            )
        else:
            io.error(message)
            if flags.debug and not is_prod and exc is not None:
                print(traceback.format_exc(), file=io.stderr)
        return int(exit_code)

    def run(self, argv: list[str] | None = None) -> int:
        raw_argv = list(sys.argv[1:] if argv is None else argv)
        register_default_policies()
        flags = GlobalFlags()
        io = ConsoleIO(stdout=self.stdout, stderr=self.stderr, stdin=self.stdin, flags=flags)
        command_name = "list"

        try:
            flags, remaining, help_requested = self._extract_global_flags(raw_argv)
            io = ConsoleIO(stdout=self.stdout, stderr=self.stderr, stdin=self.stdin, flags=flags)

            if not remaining:
                command_name = "list"
                cmd_tokens: list[str] = []
            else:
                command_name = remaining[0]
                cmd_tokens = remaining[1:]

            if help_requested and not remaining:
                command_name = "list"

            command_cls = self.registry.resolve(command_name)
            command_name = command_cls.name

            if help_requested and remaining:
                if flags.json_mode:
                    io.emit_json(
                        CommandResult(
                            data=command_cls.describe(),
                            message=f"Help for {command_cls.name}",
                        ).to_payload(command_name=command_cls.name)
                    )
                else:
                    self._render_command_help(command_cls, io)
                return int(ExitCode.OK)

            stdin_data = self._load_input_payload(flags, io)
            parsed_args = self._parse_command_tokens(command_cls, cmd_tokens, stdin_data)
            cfg = self.settings_provider()

            user = None
            needs_identity = (
                command_cls.auth != AuthRequirement.NONE
                or bool(flags.auth_token)
                or bool(flags.actor_email)
            )
            if needs_identity:
                with self.db_factory() as auth_db:
                    user = self.auth_resolver.resolve_user(auth_db, flags, cfg)
                    if user is not None:
                        auth_db.expunge(user)

            self.auth_resolver.authorize_command(command_cls, user, cfg)

            ctx = CommandContext(
                settings=cfg,
                db_factory=self.db_factory,
                app_loader=self.app_loader,
                io=io,
                flags=flags,
                registry=self.registry,
                user=user,
                stdin_data=stdin_data,
            )

            if command_cls.requires_confirmation and not flags.dry_run:
                ctx.require_confirmation(f"{command_cls.name}")

            command_instance = command_cls()
            raw_outcome = command_instance.handle(ctx, parsed_args)
            if inspect.isawaitable(raw_outcome):
                raw_outcome = asyncio.run(raw_outcome)

            if isinstance(raw_outcome, CommandResult):
                result = raw_outcome
            elif isinstance(raw_outcome, int):
                result = CommandResult(exit_code=raw_outcome)
            else:
                result = CommandResult(data=raw_outcome, dry_run=flags.dry_run)

            if flags.dry_run and not result.dry_run:
                result.dry_run = True

            if command_cls.side_effect != SideEffect.READ_ONLY or user is not None:
                self.audit_logger.record(
                    surface=self.surface,
                    command=command_cls.name,
                    side_effect=command_cls.side_effect.value,
                    actor_id=getattr(user, "id", None),
                    actor_email=getattr(user, "email", None),
                    dry_run=flags.dry_run,
                    exit_code=int(result.exit_code),
                )

            if flags.events_mode == "ndjson":
                # NDJSON streaming commands emit events directly; emit a final event if none were emitted
                if not command_cls.supports_progress:
                    print(
                        json.dumps(
                            {"event": "command.completed", "command": command_cls.name, "ok": result.exit_code == ExitCode.OK, "data": result.data},
                            ensure_ascii=False,
                            default=str,
                        ),
                        file=io.stdout,
                        flush=True,
                    )
            elif flags.json_mode:
                payload = result.to_payload(command_name=command_cls.name) if self.json_envelope else result.data
                io.emit_json(payload)
            else:
                command_instance.format_human(result, io)
                if flags.output_path and result.data is not None:
                    target = Path(flags.output_path)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(
                        json.dumps(result.to_payload(command_name=command_cls.name), indent=2, default=str) + "\n",
                        encoding="utf-8",
                    )
            return int(result.exit_code)

        except KeyboardInterrupt:
            return self._emit_error(
                command_name=command_name,
                code="cancelled",
                message="Command execution cancelled.",
                exit_code=ExitCode.CANCELLED,
                io=io,
                flags=flags,
            )
        except ConsoleError as exc:
            return self._emit_error(
                command_name=command_name,
                code=exc.code,
                message=exc.message,
                exit_code=exc.exit_code,
                io=io,
                flags=flags,
                details=exc.details,
                exc=exc,
            )
        except AuthorizationException as exc:
            return self._emit_error(
                command_name=command_name,
                code="forbidden",
                message=str(getattr(exc, "message", str(exc))),
                exit_code=ExitCode.UNAUTHORIZED,
                io=io,
                flags=flags,
                exc=exc,
            )
        except HTTPException as exc:
            status = exc.status_code
            if status in (401, 403):
                exit_code = ExitCode.UNAUTHORIZED
                code = "unauthorized" if status == 401 else "forbidden"
            elif status == 404:
                exit_code = ExitCode.NOT_FOUND
                code = "not_found"
            elif status == 409:
                exit_code = ExitCode.CONFLICT
                code = "conflict"
            elif status in (400, 415, 422):
                exit_code = ExitCode.VALIDATION_ERROR
                code = "validation_error"
            else:
                exit_code = ExitCode.ERROR
                code = f"http_{status}"
            return self._emit_error(
                command_name=command_name,
                code=code,
                message=str(exc.detail),
                exit_code=exit_code,
                io=io,
                flags=flags,
                exc=exc,
            )
        except ValueError as exc:
            return self._emit_error(
                command_name=command_name,
                code="validation_error",
                message=str(exc),
                exit_code=ExitCode.VALIDATION_ERROR,
                io=io,
                flags=flags,
                exc=exc,
            )
        except Exception as exc:
            return self._emit_error(
                command_name=command_name,
                code="internal_error",
                message=str(exc) or type(exc).__name__,
                exit_code=ExitCode.ERROR,
                io=io,
                flags=flags,
                exc=exc,
            )


def create_default_registry() -> CommandRegistry:
    """Register all trusted application commands via direct class references."""
    from app.console.McpServer import McpServeCommand
    from app.console.commands.ApplicationCommands import APPLICATION_COMMANDS
    from app.console.commands.BrowserCommands import BROWSER_COMMANDS
    from app.console.commands.CacheCommands import CACHE_COMMANDS
    from app.console.commands.CredentialCommands import CREDENTIAL_COMMANDS
    from app.console.commands.DatabaseCommands import DATABASE_COMMANDS
    from app.console.commands.DiscoveryCommands import DISCOVERY_COMMANDS
    from app.console.commands.MakeCommands import MAKE_COMMANDS
    from app.console.commands.MediaCommands import MEDIA_COMMANDS
    from app.console.commands.ProjectCommands import PROJECT_COMMANDS
    from app.console.commands.RouteCommands import ROUTE_COMMANDS
    from app.console.commands.StorageCommands import STORAGE_COMMANDS
    from app.console.commands.TimelineCommands import TIMELINE_COMMANDS

    registry = CommandRegistry()
    registry.register(McpServeCommand)
    for group in (
        DISCOVERY_COMMANDS,
        APPLICATION_COMMANDS,
        DATABASE_COMMANDS,
        ROUTE_COMMANDS,
        PROJECT_COMMANDS,
        MEDIA_COMMANDS,
        TIMELINE_COMMANDS,
        BROWSER_COMMANDS,
        CREDENTIAL_COMMANDS,
        STORAGE_COMMANDS,
        CACHE_COMMANDS,
        MAKE_COMMANDS,
    ):
        registry.register_many(group)
    return registry


def create_default_kernel(**kwargs: Any) -> ConsoleKernel:
    """Build the default Application Console kernel."""
    return ConsoleKernel(create_default_registry(), **kwargs)


def run_console(argv: list[str] | None = None, **kwargs: Any) -> int:
    """Minimal entry point helper for `python console` and `python -m app.console`."""
    return create_default_kernel(**kwargs).run(argv)


__all__ = [
    "ConsoleKernel",
    "create_default_kernel",
    "create_default_registry",
    "run_console",
]
