"""Model provider runtime lookup."""
from __future__ import annotations

from app.workflows.nodes.ai.Gemini import GeminiNode
from app.workflows.nodes.ai.Ollama import OllamaNode
from app.workflows.nodes.ai.OpenAI import OpenAINode

MODEL_RUNTIMES = {
    "gemini": GeminiNode,
    "ollama": OllamaNode,
    "openai": OpenAINode,
}


def model_runtime(provider: str):
    try:
        return MODEL_RUNTIMES[provider]
    except KeyError as exc:
        raise ValueError(f"Unsupported model runtime: {provider}") from exc
