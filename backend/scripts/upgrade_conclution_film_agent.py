"""Upgrade Workflow 8 to independent Telegram-Agent and Form branches."""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.Database import SessionLocal
from app.models import User, WorkflowDefinition
from app.services.WorkflowService import DefinitionBody, WorkflowService


REMOVED = {
    "telegram_collect_inputs", "telegram_send_research",
    "telegram_send_generated_video", "telegram_send_youtube_result",
}


def _ui(label: str = "") -> dict[str, Any]:
    result: dict[str, Any] = {
        "__cliptora_ui_source_handles": {}, "__cliptora_ui_edge_labels": {},
        "__cliptora_ui_target_handles": {},
    }
    if label:
        result["__cliptora_ui_label"] = label
    return result


def _replace(value: Any) -> Any:
    if isinstance(value, str):
        return value.replace("telegram_collect_inputs.values.", "unified_input.values.")
    if isinstance(value, list):
        return [_replace(item) for item in value]
    if isinstance(value, dict):
        return {key: _replace(item) for key, item in value.items()}
    return value


def _get(nodes: list[dict[str, Any]], node_id: str) -> dict[str, Any]:
    node = next((item for item in nodes if item.get("id") == node_id), None)
    if node is None:
        raise ValueError(f"Workflow is missing required node: {node_id}")
    return node


def prepare_nodes(source: list[dict[str, Any]]) -> list[dict[str, Any]]:
    nodes = [_replace(copy.deepcopy(node)) for node in source if node.get("id") not in REMOVED]
    for required in (
        "core_telegram_trigger", "core_form_trigger", "gemini_movie_research",
        "core_project_context", "pickle_load", "browser_commands", "browser_playwright",
    ):
        _get(nodes, required)

    telegram = _get(nodes, "core_telegram_trigger")
    telegram["settings"] = {
        **telegram.get("settings", {}), "or_trigger": True, "match_mode": "any",
        "start_message": "توصلت برسالتك. المساعد غادي يجاوبك ويجمع غير المعلومات الناقصة قبل أي تنفيذ.",
    }
    telegram["position"] = {"x": 80.0, "y": 80.0}

    form = _get(nodes, "core_form_trigger")
    form["settings"] = {
        **form.get("settings", {}), "or_trigger": True,
        "form_title": "Movie Recap", "form_description": "Start independently without Telegram.",
        "fields": [
            {"name": "movie_title", "label": "Movie Title", "type": "text", "required": True, "placeholder": "Inception"},
            {"name": "movie_url", "label": "Reference URL", "type": "url", "required": True, "placeholder": "https://..."},
            {"name": "language", "label": "Language", "type": "select", "required": True, "default": "Arabic", "options": ["Arabic", "French", "English"]},
            {"name": "account_name", "label": "YouTube Account", "type": "text", "required": True, "placeholder": "Account name"},
            {"name": "visibility", "label": "Visibility", "type": "select", "required": True, "default": "PRIVATE", "options": ["PRIVATE", "UNLISTED", "PUBLIC"]},
            {"name": "title", "label": "Publication Title (optional)", "type": "text", "required": False},
            {"name": "description", "label": "Description Direction (optional)", "type": "textarea", "required": False},
            {"name": "hashtags", "label": "Hashtags (optional)", "type": "text", "required": False},
        ],
    }
    form["position"] = {"x": 80.0, "y": 650.0}

    connector_nodes = [
        {
            "id": "agent_chat_model", "type": "ai.chat_model", "depends_on": [],
            "settings": {"provider": "gemini", "credential_id": 1,
                         "model": "gemini-3.8-flash", "reasoning_effort": "medium", **_ui("Gemini Chat Model")},
            "when": "always", "retry_limit": 1, "cache": False,
            "position": {"x": 140.0, "y": 390.0},
        },
        {
            "id": "agent_memory", "type": "ai.window_memory", "depends_on": ["core_telegram_trigger"],
            "settings": {"scope": "telegram_conversation", "credential_id": 42,
                         "session_key": "conclution-film-agent", "retention_days": 30,
                         "max_messages": 12, **_ui("Persistent Conversation Memory")},
            "when": "always", "retry_limit": 0, "cache": False,
            "position": {"x": 400.0, "y": 390.0},
        },
        {
            "id": "agent_tools", "type": "ai.agent_tools", "depends_on": ["core_telegram_trigger"],
            "settings": {"credential_id": 42, "allowed_chat_ids": [8294051990],
                         "enabled_tools": ["reply_message", "get_progress", "get_screenshot",
                                           "get_result", "cancel_execution", "retry_failed_node", "send_video"],
                         "require_confirmation": True, **_ui("Authorized Workflow Tools")},
            "when": "always", "retry_limit": 0, "cache": False,
            "position": {"x": 660.0, "y": 390.0},
        },
        {
            "id": "telegram_ai_agent", "type": "ai.agent",
            "depends_on": ["core_telegram_trigger", "agent_chat_model", "agent_memory", "agent_tools"],
            "settings": {
                "interaction_mode": "telegram_workflow", "prompt_source": "define_below",
                "prompt": "Handle the current Telegram conversation turn.",
                "system_message": "You are CLIPTORA Assistant. Speak naturally in the user's Darija, Arabic, French, or English. Collect missing information dynamically and never invent workflow state.",
                "required_fields": ["movie_title", "movie_url", "language", "account_name", "visibility"],
                "confirmation_required": True, "max_iterations": 8,
                "__cliptora_ui_target_handles": {
                    "agent_chat_model": "chat_model",
                    "agent_memory": "memory", "agent_tools": "tool",
                },
                "__cliptora_ui_source_handles": {}, "__cliptora_ui_edge_labels": {},
                "__cliptora_ui_label": "CLIPTORA Assistant",
            },
            "when": "always", "retry_limit": 0, "cache": False,
            "position": {"x": 360.0, "y": 220.0},
        },
        {
            "id": "unified_input", "type": "core.unified_input",
            "depends_on": ["telegram_ai_agent", "core_form_trigger"],
            "settings": _ui("Unified Input · OR Trigger"),
            "when": "always", "retry_limit": 0, "cache": False,
            "position": {"x": 930.0, "y": 270.0},
        },
    ]
    existing = {node["id"] for node in nodes}
    nodes = [node for node in nodes if node["id"] not in {item["id"] for item in connector_nodes}]
    insert_at = nodes.index(telegram) + 1
    for item in reversed(connector_nodes):
        nodes.insert(insert_at, item)

    research = _get(nodes, "gemini_movie_research")
    research["depends_on"] = ["unified_input"]
    research["when"] = "input_ready"
    research["settings"] = {
        **research.get("settings", {}),
        "prompt": (
            "Research the supplied movie using Google Search and URL Context. Verify facts and return a concise, factual brief with premise, characters, chronological plot beats, ending, themes, and caveats. Preserve the requested language and never invent details.\n\n"
            "Reference URL: {{ unified_input.values.movie_url }}\n"
            "Movie: {{ unified_input.values.movie_title }}\n"
            "Language: {{ unified_input.values.language }}\n"
            "User direction: {{ unified_input.values.description }}"
        ),
    }
    research["position"] = {"x": 1240.0, "y": 270.0}

    project = _get(nodes, "core_project_context")
    project["depends_on"] = ["unified_input", "gemini_movie_research"]
    project["position"] = {"x": 1560.0, "y": 270.0}

    pickle = _get(nodes, "pickle_load")
    pickle["depends_on"] = ["core_project_context"]
    pickle["position"] = {"x": 1880.0, "y": 180.0}

    commands = _get(nodes, "browser_commands")
    commands["depends_on"] = ["core_project_context"]
    commands["settings"] = _replace(commands.get("settings", {}))
    actions = commands["settings"].get("actions") or []
    for action in actions:
        if isinstance(action, dict) and action.get("command") == "fill" and action.get("target") == "#description-textarea #textbox":
            action["value"] = "{{ core_project_context.metadata.description }}\n\n{{ core_project_context.metadata.hashtags_text }}"
    commands["position"] = {"x": 1880.0, "y": 360.0}

    browser = _get(nodes, "browser_playwright")
    browser["depends_on"] = ["pickle_load", "browser_commands", "core_project_context"]
    browser["position"] = {"x": 2200.0, "y": 270.0}

    result = {
        "id": "workflow_result", "type": "core.workflow_result",
        "depends_on": ["browser_playwright", "core_project_context", "unified_input", "agent_tools"],
        "settings": {"notify_telegram": True, **_ui("Workflow Result")},
        "when": "always", "retry_limit": 0, "cache": False,
        "position": {"x": 2520.0, "y": 270.0},
    }
    nodes = [node for node in nodes if node["id"] != "workflow_result"] + [result]

    if REMOVED & {node["id"] for node in nodes}:
        raise ValueError("Deprecated Telegram nodes remain in the upgraded workflow")
    return nodes


def upgrade(workflow_id: int = 8) -> dict[str, Any]:
    with SessionLocal() as db:
        row = db.get(WorkflowDefinition, workflow_id)
        if row is None:
            raise SystemExit(f"Workflow #{workflow_id} was not found")
        user = db.get(User, row.user_id)
        if user is None:
            raise SystemExit("Workflow owner was not found")
        nodes = prepare_nodes(json.loads(row.nodes_json))
        updated = WorkflowService().update_definition(
            project_id=row.project_id, definition_id=row.id,
            body=DefinitionBody(name=row.name, nodes=nodes), db=db, user=user,
        )
        return {"id": updated["id"], "version": updated["version"], "nodes": len(updated["nodes"])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("workflow_id", nargs="?", type=int, default=8)
    args = parser.parse_args()
    print(json.dumps(upgrade(args.workflow_id), ensure_ascii=False))
