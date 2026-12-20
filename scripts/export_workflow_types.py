"""Export the live CLIPTORA Python node contracts to TypeScript.

Run from the repository root: python scripts/export_workflow_types.py
No new Node types or schema names are hardcoded in this script.
"""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))

from app.workflows.types.TypeRegistry import typescript_catalog  # noqa: E402


def main() -> None:
    target = PROJECT / "resources" / "js" / "components" / "workflow" / "types" / "generatedNodeContracts.ts"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(typescript_catalog(), encoding="utf-8")
    print(f"Exported live workflow node type catalog: {target}")


if __name__ == "__main__":
    main()


