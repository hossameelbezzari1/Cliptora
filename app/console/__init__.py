"""Application Console CLI package (`python console` / `python -m app.console`)."""

from app.console.Auth import ConsoleAuthResolver
from app.console.Command import (
    ArgumentSpec,
    AuthRequirement,
    Command,
    CommandContext,
    CommandResult,
    ConsoleError,
    ConsoleIO,
    ExitCode,
    GlobalFlags,
    OptionSpec,
    SideEffect,
)
from app.console.Commands import main, render_typescript_routes, sync_extension_branding
from app.console.Kernel import ConsoleKernel, create_default_kernel, create_default_registry, run_console
from app.console.Registry import CommandRegistry

__all__ = [
    "ArgumentSpec",
    "AuthRequirement",
    "Command",
    "CommandContext",
    "CommandRegistry",
    "CommandResult",
    "ConsoleAuthResolver",
    "ConsoleError",
    "ConsoleIO",
    "ConsoleKernel",
    "ExitCode",
    "GlobalFlags",
    "OptionSpec",
    "SideEffect",
    "create_default_kernel",
    "create_default_registry",
    "main",
    "render_typescript_routes",
    "run_console",
    "sync_extension_branding",
]
