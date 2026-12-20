"""Bounded, serializable context for sequential movie-recap narration."""

from __future__ import annotations

import copy
import json
import math
import re
from typing import Any


CONTEXT_VERSION = 1
MAX_CONTEXT_CHARS = 12000

_FIELD_NAMES = {
    "movie_title": {"movie_title", "film_title", "movie", "film"},
    "character_names": {"character_names", "characters", "people", "cast"},
    "character_relationships": {"character_relationships", "relationships"},
    "character_aliases": {"character_aliases", "aliases"},
    "important_locations": {"important_locations", "locations", "location", "place", "setting"},
    "revealed_information": {"revealed_information", "reveals", "known_facts", "discoveries"},
    "unresolved_mysteries": {"unresolved_mysteries", "mysteries", "open_questions"},
    "resolved_mysteries": {"resolved_mysteries", "resolved_questions"},
    "emotional_atmosphere": {"emotional_atmosphere", "atmosphere", "mood", "tone"},
}


def _clean(value: Any, limit: int = 500) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text[:limit]


def _unique(values: list[str], limit: int, *, recent: bool = False) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()
    for value in values:
        text = _clean(value)
        key = text.casefold()
        if text and key not in seen:
            seen.add(key)
            output.append(text)
    return output[-limit:] if recent else output[:limit]


def _strings(value: Any, *, depth: int = 0) -> list[str]:
    if depth > 5 or value is None or isinstance(value, bool):
        return []
    if isinstance(value, (str, int, float)):
        text = _clean(value)
        return [text] if text else []
    if isinstance(value, list):
        return [text for item in value[:50] for text in _strings(item, depth=depth + 1)]
    if isinstance(value, dict):
        output: list[str] = []
        for key, item in list(value.items())[:50]:
            if isinstance(item, (dict, list)):
                nested = _strings(item, depth=depth + 1)
                output.extend(f"{_clean(key, 80)}: {text}" for text in nested)
            else:
                text = _clean(item)
                if text:
                    output.append(f"{_clean(key, 80)}: {text}")
        return output
    return []


def _values_for(data: Any, group: str, *, depth: int = 0) -> list[str]:
    if depth > 6 or not isinstance(data, dict):
        return []
    names = _FIELD_NAMES[group]
    values: list[str] = []
    for key, value in data.items():
        normalized = str(key).strip().lower()
        if normalized in names:
            values.extend(_strings(value))
        elif isinstance(value, dict):
            values.extend(_values_for(value, group, depth=depth + 1))
        elif isinstance(value, list):
            for item in value[:30]:
                values.extend(_values_for(item, group, depth=depth + 1))
    return values


def _first_text(data: Any, names: tuple[str, ...]) -> str:
    if not isinstance(data, dict):
        return ""
    for name in names:
        value = data.get(name)
        if isinstance(value, str) and value.strip():
            return _clean(value, 1400)
    for value in data.values():
        if isinstance(value, dict):
            found = _first_text(value, names)
            if found:
                return found
    return ""


def _position(data: Any, index: int, total: int) -> dict[str, Any]:
    source = data if isinstance(data, dict) else {}
    start = source.get("start")
    end = source.get("end")
    if (
        not isinstance(start, (int, float))
        or isinstance(start, bool)
        or not math.isfinite(float(start))
    ):
        start = _clean(start, 80) or None
    if (
        not isinstance(end, (int, float))
        or isinstance(end, bool)
        or not math.isfinite(float(end))
    ):
        end = _clean(end, 80) or None
    return {
        "chunk_index": index,
        "chunk_number": index + 1,
        "total_chunks": total,
        "is_beginning": index == 0,
        "is_ending": index == total - 1,
        "start": start,
        "end": end,
    }


def empty_narrative_context(movie_title: str = "") -> dict[str, Any]:
    return {
        "version": CONTEXT_VERSION,
        "movie_title": _clean(movie_title, 300),
        "character_names": [],
        "character_relationships": [],
        "character_aliases": [],
        "important_locations": [],
        "current_storyline": "",
        "previous_narration_ending": "",
        "previously_revealed_information": [],
        "unresolved_mysteries": [],
        "current_emotional_atmosphere": "",
        "previous_storytelling_expressions": [],
        "current_narrative_position": {},
        "important_events_already_narrated": [],
    }


def narrative_movie_title(value: Any) -> str:
    titles = _values_for(value, "movie_title")
    return _clean(titles[0], 300) if titles else ""


def _bounded(context: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(context)
    list_limits = {
        "character_names": (24, False),
        "character_relationships": (20, False),
        "character_aliases": (20, False),
        "important_locations": (20, False),
        "previously_revealed_information": (24, True),
        "unresolved_mysteries": (16, True),
        "previous_storytelling_expressions": (10, True),
        "important_events_already_narrated": (24, True),
    }
    for key, (limit, recent) in list_limits.items():
        values = result.get(key)
        result[key] = _unique(values if isinstance(values, list) else [], limit, recent=recent)

    result["movie_title"] = _clean(result.get("movie_title"), 300)
    result["current_storyline"] = _clean(result.get("current_storyline"), 1400)
    result["previous_narration_ending"] = _clean(result.get("previous_narration_ending"), 700)
    result["current_emotional_atmosphere"] = _clean(
        result.get("current_emotional_atmosphere"), 400
    )

    shrink_order = (
        "important_events_already_narrated",
        "previously_revealed_information",
        "previous_storytelling_expressions",
        "unresolved_mysteries",
        "character_relationships",
        "character_aliases",
        "important_locations",
        "character_names",
    )
    encoded_size = lambda: len(
        json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    )
    while encoded_size() > MAX_CONTEXT_CHARS:
        changed = False
        for key in shrink_order:
            values = result.get(key)
            if isinstance(values, list) and len(values) > 2:
                del values[0]
                changed = True
                break
        if not changed:
            result["current_storyline"] = result["current_storyline"][:600]
            result["previous_narration_ending"] = result["previous_narration_ending"][-350:]
            break
    if encoded_size() > MAX_CONTEXT_CHARS:
        for key in list_limits:
            result[key] = []
        result["current_storyline"] = result["current_storyline"][:300]
        result["previous_narration_ending"] = result["previous_narration_ending"][-200:]
        result["current_emotional_atmosphere"] = result["current_emotional_atmosphere"][:160]
    return result


def narrative_context_for_item(
    previous: dict[str, Any] | None,
    data: Any,
    index: int,
    total: int,
    *,
    movie_title: str = "",
) -> dict[str, Any]:
    context = copy.deepcopy(previous) if isinstance(previous, dict) else empty_narrative_context(movie_title)
    context["version"] = CONTEXT_VERSION
    if not context.get("movie_title"):
        titles = _values_for(data, "movie_title")
        context["movie_title"] = _clean(titles[0] if titles else movie_title, 300)

    for target, group, limit in (
        ("character_names", "character_names", 24),
        ("character_relationships", "character_relationships", 20),
        ("character_aliases", "character_aliases", 20),
        ("important_locations", "important_locations", 20),
    ):
        context[target] = _unique(
            list(context.get(target) or []) + _values_for(data, group),
            limit,
        )

    storyline = _first_text(data, ("current_storyline", "summary", "reason", "description", "text"))
    if storyline:
        context["current_storyline"] = storyline
    atmosphere = _values_for(data, "emotional_atmosphere")
    if atmosphere:
        context["current_emotional_atmosphere"] = _clean(atmosphere[0], 400)
    context["current_narrative_position"] = _position(data, index, total)
    return _bounded(context)


def _narration_text(result: Any) -> str:
    if not isinstance(result, dict):
        return ""
    candidates = [result.get("narration")]
    parsed = result.get("json")
    if isinstance(parsed, dict):
        candidates.append(parsed.get("narration"))
    for candidate in candidates:
        if isinstance(candidate, list):
            texts = [
                _clean(item.get("text"), 2000)
                for item in candidate
                if isinstance(item, dict) and item.get("text")
            ]
            if texts:
                return " ".join(texts)
    return ""


def advance_narrative_context(
    context: dict[str, Any],
    data: Any,
    result: dict[str, Any],
) -> dict[str, Any]:
    advanced = copy.deepcopy(context)
    narration = _narration_text(result)
    if narration:
        advanced["previous_narration_ending"] = narration[-700:]
        expression = _clean(narration[:160], 160)
        advanced["previous_storytelling_expressions"] = list(
            advanced.get("previous_storytelling_expressions") or []
        ) + [expression]

    event = _first_text(data, ("summary", "current_storyline", "reason", "description", "text"))
    if event:
        advanced["important_events_already_narrated"] = list(
            advanced.get("important_events_already_narrated") or []
        ) + [event]
        advanced["previously_revealed_information"] = list(
            advanced.get("previously_revealed_information") or []
        ) + [event]

    advanced["previously_revealed_information"] = list(
        advanced.get("previously_revealed_information") or []
    ) + _values_for(data, "revealed_information")
    mysteries = list(advanced.get("unresolved_mysteries") or [])
    mysteries += _values_for(data, "unresolved_mysteries")
    resolved = {value.casefold() for value in _values_for(data, "resolved_mysteries")}
    advanced["unresolved_mysteries"] = [
        value for value in mysteries if value.casefold() not in resolved
    ]
    return _bounded(advanced)


def context_from_result(result: Any) -> dict[str, Any] | None:
    if not isinstance(result, dict):
        return None
    context = result.get("narrative_context")
    if not isinstance(context, dict) or context.get("version") != CONTEXT_VERSION:
        return None
    return _bounded(context)


def serialize_narrative_context(context: dict[str, Any]) -> str:
    return json.dumps(
        _bounded(context), ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )
