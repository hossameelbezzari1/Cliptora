
from __future__ import annotations

import math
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
    return bool(
        isinstance(value, str)
        and _ARABIC_PATTERN.search(value)
    )


def _is_empty_json(value: Any) -> bool:
    if value is None:
        return True

    if isinstance(value, (dict, list)):
        return len(value) == 0

    if isinstance(value, str):
        return not value.strip()

    return False


def _arabic_narration_required(settings: dict) -> bool:
    prompt = " ".join(
        str(settings.get(key) or "")
        for key in ("prompt", "system_prompt")
    ).lower()

    narration_terms = (
        "narration",
        "voiceover",
        "voice-over",
        "arabic script",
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


def _duration_aware_arabic_settings(settings: dict) -> dict:
    if (
        not _arabic_narration_required(settings)
        or settings.get('duration_aware_narration', True) is False
    ):
        return settings

    copied = dict(settings)
    system = str(copied.get('system_prompt') or '').strip()
    prompt = str(copied.get('prompt') or '').strip()
    rules = (
        'The narration is audio-first. Read the supplied highlight start/end '
        'timestamps and use their difference as the target speaking duration. '
        'Write information-dense Modern Standard Arabic at roughly 1.7 to 2.2 '
        'spoken words per second. Use only facts present in the supplied video '
        'highlight, transcript, or source fields. Never invent details, repeat '
        'sentences, add filler, or cut an idea mid-sentence merely to hit time. '
        'Keep the exact input start/end timestamps and return the documented '
        'single-entry narration JSON contract.'
    )
    copied['system_prompt'] = f'{system}\n\n{rules}'.strip()
    copied['prompt'] = (
        f'{prompt}\n\nMake the Arabic narration rich enough for the target '
        'duration while remaining factual and non-repetitive.'
    ).strip()
    return copied


def _collect_arabic_text(value: Any) -> list[str]:
    """
    Find Arabic narration in supported JSON structures.

    Supports:
      {"narration": [{"text": "..."}]}
      {"narrations": [{"text": "..."}]}
      {"segments": [{"text": "..."}]}
      {"items": [{"data": {"narration": [...]}}]}
      {"parts": [{"json": {"narration": [...]}}]}

    Does not interpret unrelated metadata as narration.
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
        "narration",
        "narrations",
        "segments",
        "clips",
        "items",
        "parts",
        "groups",
        "results",
        "data",
        "json",
    }

    def visit(item: Any, depth: int = 0) -> None:
        if depth > 16:
            return

        if isinstance(item, list):
            for child in item:
                visit(child, depth + 1)
            return

        if not isinstance(item, dict):
            return

        for key, child in item.items():
            normalized = str(key).lower()

            if normalized in text_keys:
                if isinstance(child, str):
                    cleaned = child.strip()

                    if cleaned and _has_arabic(cleaned):
                        texts.append(cleaned)

                elif isinstance(child, (list, dict)):
                    visit(child, depth + 1)

            elif normalized in container_keys:
                if isinstance(child, (list, dict)):
                    visit(child, depth + 1)

    visit(value)

    return texts


def _valid_time(value: Any) -> float | None:
    if isinstance(value, bool):
        return None

    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None

    if not math.isfinite(number):
        return None

    return number


def _extract_narration(
    value: Any,
    depth: int = 0,
) -> list[dict[str, Any]]:
    """
    Extract narration arrays without altering their timestamps.

    This also accepts nested JSON batch results.
    """
    if depth > 16:
        return []

    if isinstance(value, list):
        rows: list[dict[str, Any]] = []

        for entry in value:
            if not isinstance(entry, dict):
                continue

            # A narration row normally has a text field.
            text = entry.get("text")

            if not isinstance(text, str):
                text = entry.get("narration_text")

            if not isinstance(text, str):
                text = entry.get("arabic_text")

            if (
                isinstance(text, str)
                and text.strip()
                and _has_arabic(text)
            ):
                start = _valid_time(entry.get("start"))
                end = _valid_time(entry.get("end"))

                if (
                    start is not None
                    and end is not None
                    and 0 <= start < end
                ):
                    rows.append({
                        **entry,
                        "start": start,
                        "end": end,
                        "text": text.strip(),
                    })

            else:
                rows.extend(
                    _extract_narration(entry, depth + 1)
                )

        return rows

    if not isinstance(value, dict):
        return []

    for key in ("narration", "narrations"):
        candidate = value.get(key)

        if isinstance(candidate, list):
            return _extract_narration(
                candidate,
                depth + 1,
            )

    rows = []

    for key in (
        "json",
        "data",
        "items",
        "parts",
        "segments",
        "results",
        "clips",
    ):
        candidate = value.get(key)

        if isinstance(candidate, (dict, list)):
            rows.extend(
                _extract_narration(
                    candidate,
                    depth + 1,
                )
            )

    return rows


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
            "Qwen returned empty JSON. "
            "Check input_path, prompt and model output."
        )

    if not isinstance(parsed, (dict, list)):
        raise ValueError(
            "Qwen JSON response must be an object or array."
        )

    if not _arabic_narration_required(settings):
        return result

    # Validate the actual Arabic narration.
    arabic_texts = _collect_arabic_text(parsed)

    if not arabic_texts:
        keys = (
            list(parsed.keys())[:12]
            if isinstance(parsed, dict)
            else ["array"]
        )

        raise ValueError(
            "Qwen Arabic returned no Arabic narration. "
            f"JSON keys: {keys}. "
            f"Finish reason: {result.get('finish_reason')}. "
            "Inspect the generated JSON and prompt."
        )

    # Normalize the documented narration-array contract.
    narration = _extract_narration(parsed)

    if narration:
        # Expose a direct narration array in addition
        # to the original JSON result.
        result = {
            **result,
            "narration": narration,
            "narration_count": len(narration),
        }

    else:
        # Arabic text exists but there is no valid timed
        # narration structure. Do not silently mark success
        # when the configured task expects timed narration.
        raise ValueError(
            "Qwen produced Arabic text but no valid timed "
            "narration entries. Expected JSON: "
            '{"narration":[{"start":0,"end":10,'
            '"text":"نص عربي"}]}.'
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
            "settings": {
                **general_settings(),
                "duration_aware_narration": True,
            },
            "input_types": ["text", "json"],
            "output_types": ["json"],
        }
    }

    parameter_fields = {
        "ai.qwen_local": {
            **general_fields(),
            "duration_aware_narration": {
                "type": "boolean",
                "title": "Duration-Aware Arabic Narration",
            },
        }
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

        settings = _duration_aware_arabic_settings(
            node.get("settings") or {}
        )

        result = execute_ai(
            provider="qwen",
            settings=settings,
            outputs=outputs,
            progress=node.get("_progress_callback"),
            cancelled=node.get("_cancelled_callback"),
        )

        return _validate_result(
            result,
            settings,
        )
