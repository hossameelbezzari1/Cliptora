#!/usr/bin/env python3
"""Generic root-level Workflow Management Console entry point (`python workflow`)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.console.WorkflowKernel import run_workflow_console

if __name__ == "__main__":
    raise SystemExit(run_workflow_console(sys.argv[1:]))
