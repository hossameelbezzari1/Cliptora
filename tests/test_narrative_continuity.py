from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.workflows.engine.ItemExecution import (
    _narrative_continuity_enabled,
    execution_settings,
    run_item_execution,
)
from app.workflows.engine.NarrativeContext import (
    MAX_CONTEXT_CHARS,
    advance_narrative_context,
    empty_narrative_context,
    narrative_context_for_item,
    serialize_narrative_context,
)
from app.workflows.nodes.ai.Qwen import _storytelling_prompt


def qwen_node(chunks: list[dict], *, source: str = "local") -> tuple[dict, dict]:
    node = {
        "id": "qwen_arabic",
        "type": "ai.qwen_local",
        "depends_on": ["highlights"],
        "cache": True,
        "settings": {
            "model_source": source,
            "execution_mode": "for_each",
            "execution_input_path": "highlights.chunks",
            "execution_input_shape": "item",
            "execution_batch_size": 1,
            "execution_max_items": 100,
            "execution_error_policy": "stop",
            "execution_empty_policy": "stop",
            "execution_parallelism": 1,
            "execution_flatten": False,
            "input_path": "highlights.chunks",
            "cross_chunk_continuity": True,
            "movie_title": "The Test Movie",
        },
    }
    return node, {"highlights": {"chunks": chunks}}


def narration_result(data: dict) -> dict:
    text = f"سرد {data['summary']}"
    narration = [{"start": data["start"], "end": data["end"], "text": text}]
    return {
        "text": json.dumps({"narration": narration}, ensure_ascii=False),
        "json": {"narration": narration},
        "narration": narration,
    }


def run_chunks(node: dict, deps: dict, workspace: Path, calls: Counter | None = None):
    def invoke(subnode: dict, item_deps: dict) -> dict:
        data = item_deps["highlights"]
        if calls is not None:
            calls[str(data["start"])] += 1
        assert isinstance(subnode["settings"].get("__cliptora_narrative_context"), dict)
        return narration_result(data)

    return run_item_execution(
        node,
        deps,
        None,
        workspace,
        invoke,
        lambda: False,
        None,
    )


def sample_chunks() -> list[dict]:
    return [
        {
            "start": 0.0,
            "end": 8.0,
            "summary": "يصل آدم إلى المدينة",
            "movie_title": "The Test Movie",
            "characters": ["Adam"],
            "locations": ["The city"],
            "mood": "uncertain",
        },
        {
            "start": 8.0,
            "end": 17.5,
            "summary": "يلتقي آدم بسلمى",
            "characters": ["Adam", "Salma"],
            "relationships": ["Salma helps Adam"],
            "unresolved_mysteries": ["Who sent the letter?"],
        },
        {
            "start": 17.5,
            "end": 28.0,
            "summary": "يكتشفان مصدر الرسالة",
            "resolved_mysteries": ["Who sent the letter?"],
        },
    ]


def test_narrative_context_is_bounded_and_json_serializable():
    state = empty_narrative_context("Movie")
    for index in range(80):
        data = {
            "start": index,
            "end": index + 1,
            "summary": f"Event {index} " + ("detail " * 50),
            "characters": [f"Character {index}"],
            "unresolved_mysteries": [f"Mystery {index}"],
        }
        current = narrative_context_for_item(state, data, index, 80)
        state = advance_narrative_context(current, data, narration_result(data))

    serialized = serialize_narrative_context(state)
    restored = json.loads(serialized)
    assert len(serialized) <= MAX_CONTEXT_CHARS
    assert restored["version"] == 1
    assert restored["movie_title"] == "Movie"
    assert len(restored["important_events_already_narrated"]) <= 24
    assert restored["previous_narration_ending"]

    extreme = empty_narrative_context("Movie")
    for key in (
        "character_names", "character_relationships", "character_aliases",
        "important_locations", "previously_revealed_information",
        "unresolved_mysteries", "previous_storytelling_expressions",
        "important_events_already_narrated",
    ):
        extreme[key] = [("x" * 500) + str(index) for index in range(100)]
    assert len(serialize_narrative_context(extreme)) <= MAX_CONTEXT_CHARS


def test_prompt_allows_one_hook_and_only_final_chunk_resolution():
    chunks = sample_chunks()
    first = narrative_context_for_item(None, chunks[0], 0, len(chunks), movie_title="Movie")
    first_prompt = _storytelling_prompt({
        "cross_chunk_continuity": True,
        "strong_opening_hook": True,
        "__cliptora_narrative_context": first,
    })
    assert "Open with the strongest verified hook" in first_prompt
    assert "not the final chunk" in first_prompt

    state = advance_narrative_context(first, chunks[0], narration_result(chunks[0]))
    middle = narrative_context_for_item(state, chunks[1], 1, len(chunks))
    middle_prompt = _storytelling_prompt({
        "cross_chunk_continuity": True,
        "strong_opening_hook": True,
        "__cliptora_narrative_context": middle,
    })
    assert "Do not restart the story" in middle_prompt
    assert "another opening hook" in middle_prompt
    assert "not the final chunk" in middle_prompt
    assert "previous_narration_ending" in middle_prompt

    final = narrative_context_for_item(middle, chunks[2], 2, len(chunks))
    final_prompt = _storytelling_prompt({
        "cross_chunk_continuity": True,
        "__cliptora_narrative_context": final,
    })
    assert "This is the final chunk" in final_prompt
    assert "only when the current verified input supports it" in final_prompt


def test_retry_reuses_completed_prefix_and_restores_identical_context(tmp_path: Path):
    chunks = sample_chunks()[:2]
    node, deps = qwen_node(chunks)
    workspace = tmp_path / "runs" / "1"
    workspace.mkdir(parents=True)
    calls = Counter()
    failed_once = False
    contexts: list[dict] = []

    def invoke(subnode: dict, item_deps: dict) -> dict:
        nonlocal failed_once
        data = item_deps["highlights"]
        calls[str(data["start"])] += 1
        contexts.append(subnode["settings"]["__cliptora_narrative_context"])
        if data["start"] == 8.0 and not failed_once:
            failed_once = True
            raise RuntimeError("HTTP 503 temporary failure")
        return narration_result(data)

    with pytest.raises(ValueError, match="iteration 2"):
        run_item_execution(node, deps, None, workspace, invoke, lambda: False, None)

    result = run_item_execution(node, deps, None, workspace, invoke, lambda: False, None)
    assert result["status"] == "completed"
    assert calls["0.0"] == 1
    assert calls["8.0"] == 2
    second_contexts = [
        context for context in contexts
        if context["current_narrative_position"]["chunk_index"] == 1
    ]
    assert len(second_contexts) == 2
    assert second_contexts[0] == second_contexts[1]
    assert second_contexts[0]["previous_narration_ending"]


def test_shared_cache_invalidates_only_context_dependents(tmp_path: Path):
    chunks = sample_chunks()
    runs = tmp_path / "runs"
    calls = Counter()

    node, deps = qwen_node(chunks)
    run_chunks(node, deps, runs / "1", calls)
    assert sum(calls.values()) == 3

    calls.clear()
    run_chunks(node, deps, runs / "2", calls)
    assert sum(calls.values()) == 0

    changed_irrelevant = [dict(item) for item in chunks]
    changed_irrelevant[0]["debug_note"] = "does not affect narrative state"
    node, deps = qwen_node(changed_irrelevant)
    calls.clear()
    run_chunks(node, deps, runs / "3", calls)
    assert calls == Counter({"0.0": 1})

    changed_story = [dict(item) for item in chunks]
    changed_story[1]["summary"] = "يلتقي آدم بسلمى عند المحطة"
    node, deps = qwen_node(changed_story)
    calls.clear()
    run_chunks(node, deps, runs / "4", calls)
    assert calls == Counter({"8.0": 1, "17.5": 1})


@pytest.mark.parametrize("provider", ["local", "api"])
def test_context_preserves_boundaries_and_is_provider_independent(tmp_path: Path, provider: str):
    chunks = sample_chunks()
    node, deps = qwen_node(chunks, source=provider)
    result = run_chunks(node, deps, tmp_path / "runs" / provider)
    assert json.loads(json.dumps(result, ensure_ascii=False)) == result
    assert result["item_execution"]["cross_chunk_continuity"] is True
    assert result["item_execution"]["narrative_context_version"] == 1
    for source, item in zip(chunks, result["items"], strict=True):
        narration = item["data"]["narration"][0]
        assert narration["start"] == source["start"]
        assert narration["end"] == source["end"]
        assert item["data"]["narrative_context"]["version"] == 1
        assert item["data"]["narrative_context"]["movie_title"] == "The Test Movie"


def test_continuity_rejects_parallel_chunk_generation():
    node, _ = qwen_node(sample_chunks())
    node["settings"]["execution_parallelism"] = 2
    with pytest.raises(ValueError, match="requires 1 worker"):
        execution_settings(node["settings"], node["type"], node["depends_on"])


def test_legacy_recap_enables_continuity_but_explicit_opt_out_wins():
    legacy = {
        "system_prompt": "You are an Arabic movie recap narrator",
        "prompt": "Return narration JSON",
    }
    assert _narrative_continuity_enabled(legacy, "ai.qwen_local", "for_each") is True
    assert _narrative_continuity_enabled(
        {**legacy, "cross_chunk_continuity": False},
        "ai.qwen_local",
        "for_each",
    ) is False
    assert _narrative_continuity_enabled({}, "ai.qwen_local", "for_each") is False
