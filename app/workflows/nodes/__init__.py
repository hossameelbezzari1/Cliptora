"""Class-based workflow node families grouped by domain."""
from __future__ import annotations

from importlib import import_module

_LEGACY_NODE_MODULES = {
    "Audio": "app.workflows.nodes.audio.Audio",
    "EdgeTTS": "app.workflows.nodes.audio.EdgeTTS",
    "Project": "app.workflows.nodes.core.Project",
    "Workflow": "app.workflows.nodes.core.Workflow",
    "VideoRemix": "app.workflows.nodes.video.VideoRemix",
    "YouTube": "app.workflows.nodes.publish.YouTube",
}


def __getattr__(name: str):
    target = _LEGACY_NODE_MODULES.get(name)
    if target is None:
        raise AttributeError(name)
    module = import_module(target)
    globals()[name] = module
    return module
