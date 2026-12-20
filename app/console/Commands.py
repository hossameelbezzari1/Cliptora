"""Backward-compatible facade over the OOP Application Console Kernel.

Preserves `main`, `render_typescript_routes`, and `sync_extension_branding`
for existing callers and tests while delegating execution to `ConsoleKernel`.
"""

from __future__ import annotations

from app.console.Kernel import ConsoleKernel, create_default_kernel, create_default_registry, run_console
from app.console.commands.ApplicationCommands import sync_extension_branding
from app.console.commands.RouteCommands import render_typescript_routes


def main(argv: list[str] | None = None) -> int:
    return run_console(argv, prog="python -m app.console", json_envelope=False)


__all__ = [
    "ConsoleKernel",
    "create_default_kernel",
    "create_default_registry",
    "main",
    "render_typescript_routes",
    "run_console",
    "sync_extension_branding",
]
