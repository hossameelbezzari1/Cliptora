from __future__ import annotations

from collections.abc import Callable
from typing import Any


class MetadataResolver:
    MODES = {"manual", "ai_generate", "smart_merge", "ai_improve", "ask_if_missing"}

    @staticmethod
    def _values(source: dict[str, Any] | None) -> dict[str, Any]:
        if not isinstance(source, dict):
            return {}
        return {key: value for key, value in source.items() if value is not None and value != ""}

    @classmethod
    def resolve(
        cls,
        *,
        mode: str,
        user_values: dict[str, Any] | None = None,
        project_values: dict[str, Any] | None = None,
        workflow_defaults: dict[str, Any] | None = None,
        preferences: dict[str, Any] | None = None,
        required_fields: list[str] | None = None,
        ai_generate: Callable[[list[str], dict[str, Any]], dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        if mode not in cls.MODES:
            raise ValueError("Unsupported metadata mode")

        result: dict[str, dict[str, Any]] = {}
        sources = (
            ("telegram", cls._values(user_values), True),
            ("project", cls._values(project_values), False),
            ("workflow_default", cls._values(workflow_defaults), False),
            ("preference", cls._values(preferences), False),
        )
        for source_name, values, locked in sources:
            for field, value in values.items():
                if field not in result:
                    result[field] = {"value": value, "source": source_name, "locked": locked}

        required = list(dict.fromkeys(required_fields or []))
        missing = [field for field in required if field not in result]
        should_generate = mode in {"ai_generate", "smart_merge"} and bool(missing)

        if mode == "ai_improve" and ai_generate is not None:
            improvable = [field for field in required if not result.get(field, {}).get("locked")]
            if improvable:
                generated = cls._values(ai_generate(improvable, {k: v["value"] for k, v in result.items()}))
                for field in improvable:
                    if field in generated:
                        result[field] = {"value": generated[field], "source": "ai", "locked": False}
        elif should_generate and ai_generate is not None:
            generated = cls._values(ai_generate(missing, {k: v["value"] for k, v in result.items()}))
            for field in missing:
                if field in generated:
                    result[field] = {"value": generated[field], "source": "ai", "locked": False}

        missing = [field for field in required if field not in result]
        return {
            "mode": mode,
            "fields": result,
            "values": {field: item["value"] for field, item in result.items()},
            "missing": missing,
            "complete": not missing,
            "needs_user_input": bool(missing) and mode in {"manual", "ask_if_missing"},
        }
