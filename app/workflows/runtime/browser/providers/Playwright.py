"""Playwright provider adapter."""
from __future__ import annotations

from pathlib import Path


class PlaywrightProvider:
    name = "playwright"

    @staticmethod
    def execute(node: dict, outputs: dict, workdir: str | Path) -> dict:
        from app.workflows.nodes.browser.Browser import BrowserAutomationNode
        return BrowserAutomationNode._run(node, outputs, Path(workdir))
