
from __future__ import annotations

import re
from typing import Any

from app.workflows.Node import Node
from app.services.GeneralAIModels import (
    execute_ai,
    general_settings,
    general_fields,
)


_ARABIC_PATTERN = re.compile(r"[\u0600-\u06FF]")


def _has_arabic(value: str) -> bool:
    return bool(_ARABIC_PATTERN.search(value))


def _is_empty_json(value: Any) -> bool:
    if value is None:
        return True

    if isinstance(value, (dict, list)):
        return len(value) == 0

    if isinstance(value, str):
        return not value.strip()

    return False


def _arabic_narration_required(settings: dict) -> bool:
    """
    Detect an Arabic narration task from its configured prompts.

    Normal Qwen tasks, including highlights, are not
    forced to return Arabic narration.
    """
    prompt = " ".join(
        str(settings.get(key) or "")
        for key in ("prompt", "system_prompt")
    ).lower()

    narration_terms = (
        "narration",
        "voiceover",
        "voice-over",
        "arabic script",
        "arabic narration",
        "تعليق صوتي",
        "السرد",
        "الراوي",
    )

    arabic_terms = (
        "arabic",
        "العربية",
        "بالعربية",
        "عربي",
        "العربي",
    )

    return (
        any(term in prompt for term in narration_terms)
        and any(term in prompt for term in arabic_terms)
    )


def _collect_arabic_text(value: Any) -> list[str]:
    """
    Collect Arabic text only from narration-like fields.

    Metadata such as model, provider, reason and IDs
    cannot accidentally count as narration.
    """
    texts: list[str] = []

    text_keys = {
        "text",
        "narration",
        "narration_text",
        "arabic_text",
        "script",
        "voiceover",
        "translation",
    }

    container_keys = {
        "narrations",
        "segments",
        "clips",
        "items",
        "parts",
        "groups",
        "results",
    }

    def visit(item: Any, depth: int = 0) -> None:
        if depth > 12:
            return

        if isinstance(item, list):
            for child in item:
                visit(child, depth + 1)
            return

        if not isinstance(item, dict):
            return

        for key, child in item.items():
            normalized = str(key).lower()

            if (
                normalized in text_keys
                and isinstance(child, str)
                and child.strip()
                and _has_arabic(child)
            ):
                texts.append(child.strip())

            elif normalized in container_keys:
                visit(child, depth + 1)

            elif normalized == "json" and isinstance(
                child, (dict, list)
            ):
                visit(child, depth + 1)

    visit(value)
    return texts


def _validate_result(
    result: dict,
    settings: dict,
) -> dict:
    if not isinstance(result, dict):
        raise ValueError(
            "Qwen must return a result object."
        )

    response_format = str(
        settings.get("response_format") or "text"
    ).lower()

    text = result.get("text")

    if not isinstance(text, str) or not text.strip():
        raise ValueError(
            "Qwen returned empty text. "
            "Check the prompt and input mapping."
        )

    if response_format != "json":
        return result

    parsed = result.get("json")

    if _is_empty_json(parsed):
        raise ValueError(
            "Qwen returned an empty JSON object or array. "
            "The node cannot be marked Completed. "
            "Check input_path, prompt and output format."
        )

    if not isinstance(parsed, (dict, list)):
        raise ValueError(
            "Qwen JSON response must be an object or array."
        )

    if _arabic_narration_required(settings):
        arabic_texts = _collect_arabic_text(parsed)

        if not arabic_texts:
            raise ValueError(
                "Qwen Arabic returned no Arabic narration. "
                "Check the upstream highlights, input_path "
                "and Arabic narration prompt."
            )

    return result


class QwenNode(Node):
    family = "qwen"
    group = "AI"
    icon = "brand:qwen"

    operations = {
        "ai.qwen_local": {
            "label": "Qwen",
            "icon": "brand:qwen",
            "settings": general_settings(),
            "input_types": ["text", "json"],
            "output_types": ["json"],
        }
    }

    parameter_fields = {
        "ai.qwen_local": general_fields()
    }

    def execute_operation(
        self,
        operation,
        node,
        outputs,
        source,
        workdir,
    ):
        if operation != "ai.qwen_local":
            raise ValueError(
                f"Unsupported Qwen operation: {operation}"
            )

        settings = node.get("settings") or {}

        result = execute_ai(
            provider="qwen",
            settings=settings,
            outputs=outputs,
            progress=node.get("_progress_callback"),
            cancelled=node.get("_cancelled_callback"),
        )

        return _validate_result(result, settings)
