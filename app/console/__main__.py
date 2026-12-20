"""CLI entry point for `python -m app.console`."""

from __future__ import annotations

import sys

from app.console.Kernel import run_console

if __name__ == "__main__":
    raise SystemExit(run_console(sys.argv[1:], prog="python -m app.console"))
