"""Domain controller for AI model discovery."""

from __future__ import annotations

from fastapi import HTTPException, Query

from app.http.controllers.Controller import Controller
from app.services.GeneralAIModels import discover_models


class AIModelsController(Controller):
    """Lists available local and API AI models per provider."""

    def index(
        self,
        provider: str = Query(
            default="qwen",
            pattern="^(qwen|jais|translategemma)$",
        ),
        source: str = Query(
            default="local",
            pattern="^(local|api)$",
        ),
    ):
        try:
            models = discover_models(provider, source)
        except (ValueError, RuntimeError) as exc:
            raise HTTPException(
                status_code=422,
                detail=str(exc),
            ) from exc

        return {
            "provider": provider,
            "source": source,
            "models": [
                {
                    "id": item["id"],
                    "name": item["name"],
                    "source": item["source"],
                    "size_bytes": item.get("size_bytes"),
                }
                for item in models
            ],
            "total": len(models),
        }
