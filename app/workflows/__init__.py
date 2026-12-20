"""Modular CLIPTORA workflow components.

The public implementation now lives in focused packages. ``__getattr__`` keeps
the old ``from app.workflows import Engine`` style working while callers move
to the canonical package paths.
"""
from __future__ import annotations

from importlib import import_module

_LEGACY_MODULES = {
    "Engine": "app.workflows.engine.Engine",
    "Registry": "app.workflows.engine.Registry",
    "Validation": "app.workflows.engine.Validation",
    "BrowserDevSession": "app.workflows.runtime.browser.BrowserDevSession",
    "BrowserLiveState": "app.workflows.runtime.browser.BrowserLiveState",
}


def __getattr__(name: str):
    target = _LEGACY_MODULES.get(name)
    if target is None:
        raise AttributeError(name)
    module = import_module(target)
    globals()[name] = module
    return module
