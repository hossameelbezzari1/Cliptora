"""Compatibility import for pre-registry Audio Extract integrations.

The implementation remains the registered AudioNode; this module only keeps
legacy callers and snapshot tests working after the node registry refactor.
"""

from app.workflows.nodes.audio.Audio import AudioNode


ExtractAudioNode = AudioNode

__all__ = ["ExtractAudioNode"]
