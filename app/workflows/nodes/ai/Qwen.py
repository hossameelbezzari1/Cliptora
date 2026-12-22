from __future__ import annotations

import json
import math
import re
from typing import Any

from app.workflows.engine.Node import Node
from app.workflows.engine.NarrativeContext import serialize_narrative_context
from app.services.GeneralAIModels import (
    execute_ai,
    general_settings,
    general_fields,
    selected_input,
)


_ARABIC_PATTERN = re.compile(r"[\u0600-\u06FF]")


STORYTELLING_DEFAULTS = {
    "storytelling_style": "cinematic",
    "excitement_level": 85,
    "suspense_level": 90,
    "emotional_intensity": 70,
    "narrative_pacing": "dynamic",
    "strong_opening_hook": True,
    "audience_retention": True,
    "strict_facts": True,
    "preserve_timing": True,
    "avoid_repetition": True,
    "cross_chunk_continuity": True,
    "spoiler_control": True,
    "custom_instructions": "",
    "few_shot_examples": [],
}

STORYTELLING_STYLES = (
    "automatic", "cinematic", "action", "thriller", "mystery",
    "horror", "drama", "emotional", "comedy", "documentary",
    "adventure", "custom",
)

NARRATIVE_PACING_OPTIONS = (
    "automatic", "dynamic", "fast", "balanced", "measured", "slow",
)

_STORYTELLING_BLOCK = re.compile(
    r"\n?\[CLIPTORA_STORYTELLING_SETTINGS\].*?"
    r"\[/CLIPTORA_STORYTELLING_SETTINGS\]\n?",
    re.DOTALL,
)

_NARRATIVE_CONTEXT_BLOCK = re.compile(
    r"\n?\[CLIPTORA_NARRATIVE_CONTEXT\].*?"
    r"\[/CLIPTORA_NARRATIVE_CONTEXT\]\n?",
    re.DOTALL,
)


CINEMATIC_ARABIC_SYSTEM = """You are a professional Arabic movie-recap narrator in an audio-first workflow. Accuracy and timing always outrank style. Use only facts explicitly present in the supplied highlight fields. Preserve names, chronology, causal order, and the exact start/end timestamps. Never invent events, motives, dialogue, quotations, reactions, or unsupported details.

Tell the verified events as a cinematic story that sounds natural when spoken in Modern Standard Arabic:
- Open with the strongest verified situation, question, danger, or emotional change; never add a fake teaser.
- For action, use short, forceful sentences and clear cause-and-effect.
- For mystery, reveal known information progressively and build restrained curiosity without implying facts not in evidence.
- For drama, emphasize the verified human consequence with sincere, controlled emotion.
- For a reveal or plot twist, delay the verified revelation just enough to make it land, without exaggeration.
- For quieter connective scenes, use smooth, concise transitions that preserve chronology.

Vary sentence openings and transitions. Avoid repeated formulas, filler, clickbait, melodrama, excessive exclamation marks, and constant high intensity. Do not copy stock phrases from style examples. Produce fluent, TTS-friendly Arabic with complete sentences and natural punctuation. Return one valid JSON object only, containing a narration array with exactly one entry. No Markdown or commentary."""


CINEMATIC_ARABIC_PROMPT = """Write exactly one cinematic Arabic narration entry for the supplied highlight. Infer the scene's intensity only from its summary and reason, then adapt pacing and sentence length to that evidence. Create a strong factual hook, sustain curiosity through cause-and-effect, and land any verified reveal clearly. Use a brief natural transition only when the input supports one; do not begin every segment with the same connector.

Treat end-start as the speaking window. Aim for roughly 1.7 to 2.2 naturally spoken Arabic words per second, but never pad, repeat, truncate a sentence, or add information to fill time. Keep the exact input start and end values unchanged. Finish on a complete sentence.

Return exactly: {\"narration\":[{\"start\":<exact input start>,\"end\":<exact input end>,\"text\":\"<Arabic narration>\"}]}"""


def _bounded_level(value: Any, fallback: int) -> int:
    try:
        return max(0, min(100, int(value)))
    except (TypeError, ValueError, OverflowError):
        return fallback


def _storytelling_settings(settings: dict) -> dict:
    values = {**STORYTELLING_DEFAULTS}
    for key in STORYTELLING_DEFAULTS:
        if key in settings:
            values[key] = settings[key]

    style = str(values["storytelling_style"] or "cinematic").lower()
    values["storytelling_style"] = (
        style if style in STORYTELLING_STYLES else "cinematic"
    )
    pacing = str(values["narrative_pacing"] or "dynamic").lower()
    values["narrative_pacing"] = (
        pacing if pacing in NARRATIVE_PACING_OPTIONS else "dynamic"
    )

    values["excitement_level"] = _bounded_level(
        values["excitement_level"], 85
    )
    values["suspense_level"] = _bounded_level(
        values["suspense_level"], 90
    )
    values["emotional_intensity"] = _bounded_level(
        values["emotional_intensity"], 70
    )

    for key in (
        "strong_opening_hook", "audience_retention", "strict_facts",
        "preserve_timing", "avoid_repetition", "cross_chunk_continuity",
        "spoiler_control",
    ):
        values[key] = values[key] is True

    values["custom_instructions"] = str(
        values["custom_instructions"] or ""
    ).strip()[:12000]
    examples = values["few_shot_examples"]
    values["few_shot_examples"] = (
        examples[:12] if isinstance(examples, list) else []
    )
    return values


def _storytelling_prompt(settings: dict) -> str:
    values = _storytelling_settings(settings)
    style = values["storytelling_style"]
    pacing = values["narrative_pacing"]
    narrative_context = settings.get("__cliptora_narrative_context")
    if not isinstance(narrative_context, dict):
        narrative_context = None
    position = (
        narrative_context.get("current_narrative_position")
        if narrative_context else {}
    )
    position = position if isinstance(position, dict) else {}
    is_beginning = position.get("is_beginning") is True
    is_ending = position.get("is_ending") is True
    style_instruction = (
        "Infer the best storytelling style from the supplied scene only."
        if style == "automatic"
        else (
            "Follow the custom style instructions below as the primary tone."
            if style == "custom"
            else f"Use a {style} storytelling style."
        )
    )
    pacing_instruction = (
        "Infer pacing from the verified scene intensity."
        if pacing == "automatic"
        else f"Use {pacing} narrative pacing."
    )
    if narrative_context and not is_beginning:
        opening_instruction = (
            "Continue naturally from the previous narration ending. "
            "Do not restart the story, introduce another opening hook, or repeat setup."
        )
    elif values["strong_opening_hook"]:
        opening_instruction = "Open with the strongest verified hook available in this chunk."
    else:
        opening_instruction = "Begin directly and clearly; a special opening hook is not required."

    if narrative_context:
        resolution_instruction = (
            "This is the final chunk. Deliver a final resolution only when the current verified input supports it; do not manufacture closure."
            if is_ending
            else "This is not the final chunk. Do not deliver a final resolution or reveal later events prematurely."
        )
    else:
        resolution_instruction = "Resolve the scene only as far as the supplied input supports."

    boolean_lines = [
        opening_instruction,
        "Optimize retention with purposeful information order, varied sentence rhythm, and open curiosity that is resolved only by verified facts."
        if values["audience_retention"]
        else "Prefer straightforward narration over retention-oriented phrasing.",
        "Apply strict factual accuracy: every claim must be directly supported by the input."
        if values["strict_facts"]
        else "Use standard factual grounding; still never invent unsupported events, dialogue, or motives.",
        "Preserve the exact timestamps and fit a complete spoken sentence naturally inside the available duration."
        if values["preserve_timing"]
        else "Keep the timestamp fields unchanged, but do not optimize narration length for the speaking window.",
        "Actively avoid repeated openings, transitions, descriptions, and sentence patterns."
        if values["avoid_repetition"]
        else "Natural repetition is acceptable when it improves clarity.",
        "Maintain continuity with prior or adjacent chunks when that context is present; avoid reintroducing established facts."
        if values["cross_chunk_continuity"]
        else "Treat this chunk as self-contained and do not assume facts from other chunks.",
        "Control spoilers: reveal facts only when they occur in the supplied chronology and never foreshadow a later event unless the input explicitly does."
        if values["spoiler_control"]
        else "Chronological spoiler withholding is not required, but no unsupported future information may be added.",
        resolution_instruction,
    ]
    custom = values["custom_instructions"] or "None supplied."
    examples = json.dumps(
        values["few_shot_examples"], ensure_ascii=False, separators=(",", ":")
    )[:20000]

    lines = [
        "[CLIPTORA_STORYTELLING_SETTINGS]",
        "These settings are authoritative over generic style wording above:",
        f"- Storytelling style: {style}. {style_instruction}",
        f"- Excitement level: {values['excitement_level']}/100. Scale urgency, verb energy, and sentence force to this level without exaggerating facts.",
        f"- Suspense level: {values['suspense_level']}/100. Scale information delay and curiosity to this level without hiding required facts.",
        f"- Emotional intensity: {values['emotional_intensity']}/100. Scale emotional emphasis to this level using only verified human consequences.",
        f"- Narrative pacing: {pacing}. {pacing_instruction}",
        *[f"- {line}" for line in boolean_lines],
        f"- Custom style instructions: {custom}",
        f"- Custom few-shot examples (style reference only; never copy unsupported facts): {examples}",
        "[/CLIPTORA_STORYTELLING_SETTINGS]",
    ]

    if narrative_context:
        lines.extend([
            "[CLIPTORA_NARRATIVE_CONTEXT]",
            serialize_narrative_context(narrative_context),
            "Use this context only to maintain continuity. Keep character names and aliases consistent; preserve established relationships, locations, revealed facts, unresolved mysteries, emotional atmosphere, and storytelling style. Do not repeat previous events or expressions unless clarity requires a brief reference. The current chunk input remains the only authority for new events.",
            "[/CLIPTORA_NARRATIVE_CONTEXT]",
        ])

    return "\n".join(lines)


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

    if '"highlights"' in prompt and '"narration"' not in prompt:
        return False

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
    if not _arabic_narration_required(settings):
        return settings

    copied = dict(settings)

    system_prompt = str(copied.get("system_prompt") or "").strip()
    system_prompt = _STORYTELLING_BLOCK.sub("\n", system_prompt).strip()
    system_prompt = _NARRATIVE_CONTEXT_BLOCK.sub("\n", system_prompt).strip()
    duration_aware = settings.get("duration_aware_narration", True) is not False
    if duration_aware and CINEMATIC_ARABIC_SYSTEM not in system_prompt:
        system_prompt = (system_prompt + "\n\n" + CINEMATIC_ARABIC_SYSTEM).strip()
    system_prompt = (
        system_prompt + "\n\n" + _storytelling_prompt(copied)
    ).strip()
    copied["system_prompt"] = system_prompt

    prompt = str(copied.get("prompt") or "").strip()
    if duration_aware and CINEMATIC_ARABIC_PROMPT not in prompt:
        prompt = (prompt + "\n\n" + CINEMATIC_ARABIC_PROMPT).strip()
    copied["prompt"] = prompt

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
                **STORYTELLING_DEFAULTS,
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
            "storytelling_style": {
                "type": "string", "title": "Storytelling Style",
                "enum": list(STORYTELLING_STYLES), "default": "cinematic",
                "group": "Storytelling",
            },
            "excitement_level": {
                "type": "integer", "title": "Excitement Level",
                "minimum": 0, "maximum": 100, "default": 85,
                "group": "Storytelling",
            },
            "suspense_level": {
                "type": "integer", "title": "Suspense Level",
                "minimum": 0, "maximum": 100, "default": 90,
                "group": "Storytelling",
            },
            "emotional_intensity": {
                "type": "integer", "title": "Emotional Intensity",
                "minimum": 0, "maximum": 100, "default": 70,
                "group": "Storytelling",
            },
            "narrative_pacing": {
                "type": "string", "title": "Narrative Pacing",
                "enum": list(NARRATIVE_PACING_OPTIONS), "default": "dynamic",
                "group": "Storytelling",
            },
            **{
                key: {
                    "type": "boolean", "title": title,
                    "default": STORYTELLING_DEFAULTS[key],
                    "group": "Storytelling",
                }
                for key, title in {
                    "strong_opening_hook": "Strong Opening Hook",
                    "audience_retention": "Audience Retention Optimization",
                    "strict_facts": "Strict Factual Accuracy",
                    "preserve_timing": "Preserve Original Timing",
                    "avoid_repetition": "Avoid Repetition",
                    "cross_chunk_continuity": "Cross-Chunk Continuity",
                    "spoiler_control": "Spoiler Control",
                }.items()
            },
            "custom_instructions": {
                "type": "string", "title": "Custom Style Instructions",
                "widget": "textarea", "default": "", "group": "Storytelling",
            },
            "few_shot_examples": {
                "type": "array", "title": "Custom Few-Shot Examples",
                "default": [], "group": "Storytelling",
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
