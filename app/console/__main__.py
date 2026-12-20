"""CLI entry point for `python -m app.console`."""

from __future__ import annotations

import sys

from app.console.Commands import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
