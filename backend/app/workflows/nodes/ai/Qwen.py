from __future__ import annotations

import math
import re
from typing import Any

from app.workflows.engine.Node import Node
from app.services.GeneralAIModels import (
    execute_ai,
    general_settings,
    general_fields,
    selected_input,
)


_ARABIC_PATTERN = re.compile(r"[\u0600-\u06FF]")


def _has_arabic(value: str) -> bool:
    return bool(
        isinstance(value, str)
        and _ARABIC_PATTERN.search(value)
    )


def _arabic_narration_required(settings: dict) -> bool:
    prompt = " ".join(
        str(settings.get(key) or "")
        for key in ("prompt", "system_prompt")
    ).lower()

    terms = (
        "narration",
        "voiceover",
        "voice-over",
        "arabic script",
        "تعليق صوتي",
        "السرد",
        "الراوي",
    )

    languages = (
        "arabic",
        "العربية",
        "بالعربية",
        "عربي",
        "العربي",
    )

    return (
        any(term in prompt for term in terms)
        and any(term in prompt for term in languages)
    )


def _duration_aware_arabic_settings(
    settings: dict,
) -> dict:
    if (
        not _arabic_narration_required(settings)
        or settings.get(
            "duration_aware_narration",
            True,
        ) is False
    ):
        return settings

    copied = dict(settings)

    rule = (
        "This is an audio-first workflow. "
        "Write factual, information-rich Arabic narration "
        "for each highlight. "
        "Treat highlight start/end timestamps as the target "
        "video duration. "
        "Aim for about 1.7-2.2 spoken Arabic words per "
        "second as an INITIAL estimate; "
        "the actual MP3 duration must later be measured "
        "and synchronized with clips. "
        "Never invent plot events, repeat filler, or cut "
        "a sentence to meet a duration. "
        "Keep original timestamps and the configured "
        "narration JSON contract."
    )

    copied["system_prompt"] = (
        str(copied.get("system_prompt") or "").strip()
        + "\n\n"
        + rule
    ).strip()

    copied["prompt"] = (
        str(copied.get("prompt") or "").strip()
        + "\n\nKeep the Arabic narration detailed, "
        "coherent and grounded in the source."
    ).strip()

    return copied


def _valid_time(value: Any) -> float | None:
    if isinstance(value, bool):
        return None

    try:
        number = float(value)
    except (
        TypeError,
        ValueError,
        OverflowError,
    ):
        return None

    if not math.isfinite(number):
        return None

    return number


def _collect_arabic_text(value: Any) -> list[str]:
    texts = []

    text_keys = {
        "text",
        "narration",
        "narration_text",
        "arabic_text",
        "script",
        "voiceover",
        "translation",
    }

    containers = {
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

    def visit(
        item: Any,
        depth: int = 0,
    ) -> None:
        if depth > 16:
            return

        if isinstance(item, list):
            for part in item:
                visit(part, depth + 1)

        elif isinstance(item, dict):
            for key, child in item.items():
                name = str(key).lower()

                if (
                    name in text_keys
                    and isinstance(child, str)
                    and child.strip()
                    and _has_arabic(child)
                ):
                    texts.append(child.strip())

                elif (
                    name in containers
                    and isinstance(child, (dict, list))
                ):
                    visit(child, depth + 1)

    visit(value)
    return texts


def _extract_narration(
    value: Any,
    depth: int = 0,
) -> list[dict]:
    """
    Expose already-timed Arabic narration
    without inventing timestamps.
    """
    if depth > 16:
        return []

    if isinstance(value, list):
        output = []

        for row in value:
            if not isinstance(row, dict):
                continue

            text = next(
                (
                    row.get(key)
                    for key in (
                        "text",
                        "narration_text",
                        "arabic_text",
                    )
                    if (
                        isinstance(row.get(key), str)
                        and row.get(key).strip()
                    )
                ),
                None,
            )

            start = _valid_time(
                row.get("start")
            )
            end = _valid_time(
                row.get("end")
            )

            if (
                text
                and _has_arabic(text)
                and start is not None
                and end is not None
                and 0 <= start < end
            ):
                output.append({
                    **row,
                    "start": start,
                    "end": end,
                    "text": text.strip(),
                })

            else:
                output.extend(
                    _extract_narration(
                        row,
                        depth + 1,
                    )
                )

        return output

    if not isinstance(value, dict):
        return []

    for key in (
        "narration",
        "narrations",
    ):
        candidate = value.get(key)

        if isinstance(candidate, list):
            return _extract_narration(
                candidate,
                depth + 1,
            )

    output = []

    for key in (
        "json",
        "data",
        "items",
        "parts",
        "segments",
        "results",
        "clips",
        "groups",
    ):
        candidate = value.get(key)

        if isinstance(candidate, (dict, list)):
            output.extend(
                _extract_narration(
                    candidate,
                    depth + 1,
                )
            )

    return output


def _input_timed_narration(
    parsed: Any,
    settings: dict,
    outputs: dict,
) -> list[dict]:
    """
    Repair a single-item narration response with the exact
    timestamps supplied to that iteration.

    Local models occasionally return the requested Arabic text but
    omit the wrapper fields. This is safe only for For Each mode,
    where one input highlight maps to one narration entry.
    """
    if (
        settings.get("execution_mode") != "for_each"
        or settings.get("execution_input_shape", "item") != "item"
    ):
        return []

    source = selected_input(
        outputs,
        str(settings.get("input_path") or ""),
    )

    if not isinstance(source, dict):
        return []

    start = _valid_time(source.get("start"))
    end = _valid_time(source.get("end"))

    if (
        start is None
        or end is None
        or not 0 <= start < end
    ):
        return []

    texts = list(dict.fromkeys(
        text.strip()
        for text in _collect_arabic_text(parsed)
        if text.strip()
    ))

    if len(texts) != 1:
        return []

    return [{
        "start": start,
        "end": end,
        "text": texts[0],
    }]


def _validate_result(
    result: dict,
    settings: dict,
    outputs: dict | None = None,
) -> dict:
    if (
        not isinstance(result, dict)
        or not isinstance(
            result.get("text"),
            str,
        )
        or not result["text"].strip()
    ):
        raise ValueError(
            "Qwen returned empty output. "
            "Check the prompt and input mapping."
        )

    if (
        str(
            settings.get("response_format")
            or "text"
        ).lower() != "json"
    ):
        return result

    parsed = result.get("json")

    if (
        not isinstance(parsed, (dict, list))
        or not parsed
    ):
        raise ValueError(
            "Qwen returned empty/invalid JSON. "
            "Check input_path and prompt."
        )

    if not _arabic_narration_required(settings):
        return result

    if not _collect_arabic_text(parsed):
        raise ValueError(
            "Qwen Arabic returned no Arabic "
            "narration in its JSON output."
        )

    narration = _extract_narration(parsed)

    if not narration and isinstance(outputs, dict):
        narration = _input_timed_narration(
            parsed,
            settings,
            outputs,
        )

    if not narration:
        raise ValueError(
            "Qwen Arabic returned no timed narration. "
            "Expected "
            '{"narration":[{"start":0,"end":10,'
            '"text":"نص عربي"}]}.'
        )

    return {
        **result,
        "narration": narration,
        "narration_count": len(narration),
    }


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
            "input_types": [
                "text",
                "json",
            ],
            "output_types": [
                "json",
            ],
        },
    }

    parameter_fields = {
        "ai.qwen_local": {
            **general_fields(),
            "duration_aware_narration": {
                "type": "boolean",
                "title": (
                    "Duration-Aware Arabic Narration"
                ),
            },
        },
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
            outputs,
        )
