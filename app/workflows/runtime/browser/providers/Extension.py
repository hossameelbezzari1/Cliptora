"""CLIPTORA browser-extension provider adapter."""
from __future__ import annotations

from pathlib import Path


class ExtensionProvider:
    name = "extension"

    @staticmethod
    def execute(node: dict, outputs: dict, workdir: str | Path) -> dict:
        from app.workflows.nodes.browser.BrowserProviders import BrowserProvidersNode
        return BrowserProvidersNode._extension(node, outputs, Path(workdir))
