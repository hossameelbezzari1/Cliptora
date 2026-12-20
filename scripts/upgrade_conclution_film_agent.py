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

PIPELINE_NODES = {
    "if_local_video", "use_local_media", "if_download_url", "provided_url",
    "gemini_find_source", "source_found", "verified_source",
    "request_valid_source", "download_media", "import_media",
    "metadata_complete", "use_provided_metadata", "ai_publication_metadata",
    "smart_metadata_merge", "thumbnail_provided", "use_original_thumbnail",
    "existing_thumbnail", "use_existing_thumbnail", "ai_thumbnail_generator",
    "thumbnail_merge", "validate_publication_assets", "publication_successful",
    "publication_error", "publication_report", "authorized_telegram_chat",
    "finish_execution",
    "select_uploaded_media", "provided_source_url", "researched_source_url",
    "resolve_thumbnail", "verify_publication", "notification_destination",
    "should_notify", "workflow_result", "telegram_send_result",
}


def _ui(label: str = "") -> dict[str, Any]:
    result: dict[str, Any] = {
        "__cliptora_ui_source_handles": {}, "__cliptora_ui_edge_labels": {},
        "__cliptora_ui_target_handles": {},
    }
    if label:
        result["__cliptora_ui_label"] = label
    return result


def _branch_ui(source_id: str, branch: str, label: str = "") -> dict[str, Any]:
    result = _ui(label)
    result["__cliptora_ui_source_handles"] = {source_id: branch}
    result["__cliptora_ui_edge_labels"] = {
        source_id: "TRUE" if branch == "true" else "FALSE"
    }
    return result


def _node(
    node_id: str, node_type: str, depends_on: list[str], x: float, y: float,
    label: str, *, settings: dict[str, Any] | None = None,
    when: str = "always", retry_limit: int = 1, cache: bool = True,
) -> dict[str, Any]:
    configured = {**_ui(label), **(settings or {})}
    return {
        "id": node_id, "type": node_type, "depends_on": depends_on,
        "settings": configured, "when": when, "retry_limit": retry_limit,
        "cache": cache, "position": {"x": x, "y": y},
    }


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
        "command": "", "manual_test_message": "Hello CLIPTORA",
        "start_message": "توصلت برسالتك. المساعد غادي يجاوبك ويجمع غير المعلومات الناقصة قبل أي تنفيذ.",
        "__cliptora_ui_label": "Telegram Chat Trigger",
    }
    telegram["position"] = {"x": 80.0, "y": 80.0}

    form = _get(nodes, "core_form_trigger")
    form["settings"] = {
        **form.get("settings", {}), "or_trigger": True,
        "form_title": "Movie Recap", "form_description": "Start independently without Telegram.",
        "fields": [
            {"name": "movie_title", "label": "Movie Title", "type": "text", "required": True, "placeholder": "Inception"},
            {"name": "video_upload", "label": "Input Video", "type": "video", "required": False},
            {"name": "thumbnail_upload", "label": "Thumbnail", "type": "image", "required": False},
            {"name": "download_url", "label": "Authorized Video Download URL", "type": "url", "required": False, "placeholder": "https://..."},
            {"name": "movie_url", "label": "Movie Reference URL", "type": "url", "required": False, "placeholder": "https://..."},
            {"name": "language", "label": "Language", "type": "select", "required": True, "default": "Arabic", "options": ["Arabic", "French", "English"]},
            {"name": "account_name", "label": "YouTube Account", "type": "select", "required": True, "option_source": "youtube_pickle_accounts"},
            {"name": "visibility", "label": "Visibility", "type": "select", "required": True, "default": "PRIVATE", "options": ["PRIVATE", "UNLISTED", "PUBLIC"]},
            {"name": "title", "label": "Publication Title (optional)", "type": "text", "required": False},
            {"name": "description", "label": "Description Direction (optional)", "type": "textarea", "required": False},
            {"name": "hashtags", "label": "Hashtags (optional)", "type": "tags", "required": False},
            {"name": "tags", "label": "YouTube Tags (optional)", "type": "tags", "required": False},
            {"name": "notify_telegram", "label": "Send Result to Telegram", "type": "checkbox", "widget": "toggle", "required": False, "default": False},
            {"name": "telegram_chat_id", "label": "Telegram Chat ID (when enabled)", "type": "text", "required": False, "disabled_if": {"notify_telegram": False}},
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
                "required_fields": ["movie_title", "language", "account_name", "visibility"],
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

    # Remove only the managed pipeline nodes. Re-running the migration then
    # produces the same graph without disturbing the saved browser commands.
    nodes = [node for node in nodes if node.get("id") not in PIPELINE_NODES]

    source_nodes = [
        _node("if_local_video", "flow.if", ["unified_input"], 1220, 80,
              "IF - Uploaded Video?", settings={"path": "unified_input.values.video_upload", "operator": "truthy"},
              when="input_ready", cache=False),
        _node("select_uploaded_media", "media.select_input", ["unified_input", "if_local_video"], 1510, 20,
              "Use Uploaded Media", settings={**_branch_ui("if_local_video", "true")},
              when="condition_true"),
        _node("if_download_url", "flow.if", ["unified_input", "if_local_video"], 1510, 150,
              "IF - Download URL?", settings={"path": "unified_input.values.download_url", "operator": "truthy",
                                               **_branch_ui("if_local_video", "false")},
              when="condition_false", cache=False),
        _node("provided_source_url", "media.validate_source_url", ["unified_input", "if_download_url"], 1800, 80,
              "Validate Provided URL", settings={
                  "source_mode": "provided", "allowed_hosts": ["archive.org", "wikimedia.org", "wikipedia.org"],
                  **_branch_ui("if_download_url", "true"),
              },
              when="condition_true"),
        _node("gemini_find_source", "ai.gemini", ["unified_input", "if_download_url"], 1800, 230,
              "Research Authorized Source", settings={
                  "action": "message_model", "credential_id": 1, "model": "gemini-3.8-flash",
                  "built_in_tools": ["google_search", "url_context"], "output_mode": "text",
                  "prompt": "Find one legally reusable/public-domain video source for {{ unified_input.values.movie_title }} from Internet Archive or Wikimedia Commons. Verify the exact downloadable video URL. Return JSON only: {\"source_url\":\"https://...\",\"license\":\"...\",\"evidence\":\"...\"}. If authorization is unclear, return an empty source_url.",
                  **_branch_ui("if_download_url", "false"),
              }, when="condition_false", retry_limit=2),
        _node("researched_source_url", "media.validate_source_url", ["unified_input", "gemini_find_source"], 2090, 230,
              "Validate Researched URL", settings={
                  "source_mode": "research", "allowed_hosts": ["archive.org", "wikimedia.org", "wikipedia.org"],
              }),
        _node("download_media", "media.download_input", ["provided_source_url", "researched_source_url"], 2380, 120,
              "Download Media", settings={"max_download_mb": 4096, "dependency_mode": "any"}, retry_limit=2),
        _node("import_media", "media.import_input", ["select_uploaded_media", "download_media"], 2670, 90,
              "Import Media - OR", settings={"dependency_mode": "any"}),
    ]
    nodes.extend(source_nodes)

    research = _get(nodes, "gemini_movie_research")
    research["depends_on"] = ["unified_input", "import_media"]
    research["when"] = "always"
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
    research["position"] = {"x": 2960.0, "y": 90.0}

    project = _get(nodes, "core_project_context")
    project["depends_on"] = ["unified_input", "import_media", "gemini_movie_research"]
    project["position"] = {"x": 3250.0, "y": 90.0}

    publishing_nodes = [
        _node("ai_publication_metadata", "publish.publication_metadata", ["core_project_context"], 3540, 90,
              "AI Publication Metadata", settings={
                  "language": "Arabic", "metadata_mode": "smart_merge",
                  "required_metadata_fields": ["title", "description", "tags", "hashtags", "language"],
                  "metadata_defaults": {"platform": "youtube", "visibility": "PRIVATE"},
              }, retry_limit=2),
        _node("resolve_thumbnail", "media.resolve_thumbnail", ["unified_input", "core_project_context", "ai_publication_metadata"], 3830, 90,
              "Resolve Thumbnail", settings={
                  "credential_id": 1, "search_enabled": True, "frame_fallback": True,
                  "enable_generation": False, "frame_position": 0.2,
              }, retry_limit=2),
        _node("validate_publication_assets", "publish.validate_assets", ["core_project_context", "ai_publication_metadata", "resolve_thumbnail"], 4120, 90,
              "Validate Publication Assets"),
    ]
    nodes.extend(publishing_nodes)

    pickle = _get(nodes, "pickle_load")
    pickle["depends_on"] = ["validate_publication_assets"]
    pickle["settings"]["platform"] = "{{ validate_publication_assets.metadata.platform }}"
    pickle["settings"]["account_name"] = "{{ validate_publication_assets.metadata.account_name }}"
    pickle["position"] = {"x": 4410.0, "y": 20.0}

    commands = _get(nodes, "browser_commands")
    commands["depends_on"] = ["core_project_context"]
    commands["settings"] = _replace(commands.get("settings", {}))
    commands["settings"]["__cliptora_ui_label"] = "YouTube Upload Commands"
    commands["settings"]["actions"] = [
        {"command": "wait", "target": "#avatar-btn", "state": "visible", "timeout_ms": 600000},
        {"command": "wait", "target": "ytcp-button#upload-button button", "state": "visible", "timeout_ms": 120000},
        {"command": "click", "target": "ytcp-button#upload-button button", "timeout_ms": 60000},
        {"command": "wait", "target": "input[type=file]", "state": "attached", "timeout_ms": 60000},
        {"command": "select_file", "target": "input[type=file]", "value": "{{ validate_publication_assets.video_path }}", "timeout_ms": 60000},
        {"command": "wait", "target": "ytcp-social-suggestions-textbox#title-textarea #textbox", "state": "visible", "timeout_ms": 120000},
        {"command": "fill", "target": "ytcp-social-suggestions-textbox#title-textarea #textbox", "value": "{{ validate_publication_assets.metadata.title }}", "timeout_ms": 30000},
        {"command": "fill", "target": "#description-textarea #textbox", "value": "{{ validate_publication_assets.metadata.description }}\n\n{{ validate_publication_assets.metadata.hashtags_text }}", "timeout_ms": 30000},
        {"command": "wait", "target": "ytcp-video-thumbnail-editor input[type=file]", "state": "attached", "timeout_ms": 60000},
        {"command": "select_file", "target": "ytcp-video-thumbnail-editor input[type=file]", "value": "{{ validate_publication_assets.thumbnail_path }}", "timeout_ms": 60000},
        {"command": "click", "target": "ytcp-button#toggle-button button", "timeout_ms": 30000},
        {"command": "wait", "target": "ytcp-form-input-container#tags-container input#text-input", "state": "visible", "timeout_ms": 30000},
        {"command": "fill", "target": "ytcp-form-input-container#tags-container input#text-input", "value": "{{ validate_publication_assets.metadata.tags_text }}", "timeout_ms": 30000},
        {"command": "click", "target": "tp-yt-paper-radio-button[name=VIDEO_MADE_FOR_KIDS_NOT_MFK]", "timeout_ms": 30000},
        {"command": "click", "target": "#next-button", "timeout_ms": 30000},
        {"command": "click", "target": "#next-button", "timeout_ms": 30000},
        {"command": "click", "target": "#next-button", "timeout_ms": 30000},
        {"command": "wait", "target": "tp-yt-paper-radio-button[name={{ validate_publication_assets.metadata.visibility }}]", "state": "visible", "timeout_ms": 60000},
        {"command": "click", "target": "tp-yt-paper-radio-button[name={{ validate_publication_assets.metadata.visibility }}]", "timeout_ms": 30000},
        {"command": "wait", "target": {"strategy": "text", "value": "Upload complete", "exact": False}, "state": "visible", "timeout_ms": 600000},
        {"command": "wait", "target": "ytcp-uploads-dialog #video-link", "state": "visible", "timeout_ms": 60000},
        {"command": "extract_text", "target": "ytcp-uploads-dialog #video-link", "key": "youtube_video_url", "timeout_ms": 60000},
        {"command": "wait", "target": "#done-button:not([disabled]):not([aria-disabled='true']) button:not([disabled]):not([aria-disabled='true'])", "state": "visible", "timeout_ms": 180000},
        {"command": "click", "target": "#done-button button", "timeout_ms": 60000},
        {"command": "wait", "target": "ytcp-uploads-dialog[show-save-scrim]", "state": "hidden", "timeout_ms": 180000},
        {"command": "wait", "target": "ytcp-uploads-dialog", "state": "hidden", "timeout_ms": 180000},
        {"command": "wait", "target": "ytcp-button#upload-button button", "state": "visible", "timeout_ms": 60000},
    ]
    commands["depends_on"] = ["validate_publication_assets"]
    commands["position"] = {"x": 4410.0, "y": 160.0}

    browser = _get(nodes, "browser_playwright")
    browser["depends_on"] = ["pickle_load", "browser_commands", "validate_publication_assets"]
    browser["position"] = {"x": 4700.0, "y": 90.0}

    completion_nodes = [
        _node("verify_publication", "publish.verify_browser", ["browser_playwright"], 4990, 90,
              "Verify YouTube Publication", cache=False),
        _node("publication_report", "publish.build_report", ["verify_publication", "validate_publication_assets"], 5280, 90,
              "Publication Report", cache=False),
        _node("notification_destination", "publish.notification_destination", ["unified_input", "publication_report"], 5570, 90,
              "Telegram Destination", settings={"allowed_chat_ids": [8294051990]}, cache=False),
        _node("should_notify", "flow.if", ["notification_destination"], 5860, 90,
              "Send Telegram Notification?", settings={"path": "notification_destination.should_notify", "operator": "truthy"}, cache=False),
    ]
    nodes.extend(completion_nodes)
    telegram_result = {
        "id": "telegram_send_result", "type": "telegram.send_message",
        "depends_on": ["publication_report", "notification_destination", "should_notify"],
        "settings": {
            "credential_id": 42,
            "chat_id": "{{ notification_destination.chat_id }}",
            "message": "{{ publication_report.report_message }}",
            "disable_notification": False,
            **_branch_ui("should_notify", "true", "Telegram Send Message"),
        },
        "when": "condition_true", "retry_limit": 2, "cache": False,
        "position": {"x": 6150.0, "y": 20.0},
    }
    nodes = [
        node for node in nodes
        if node["id"] not in {"workflow_result", "telegram_send_result", "authorized_telegram_chat", "finish_execution"}
    ] + [telegram_result]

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
            body=DefinitionBody(
                name=row.name, nodes=nodes,
                action_label="Replaced placeholder publication pipeline with executable nodes",
            ), db=db, user=user,
        )
        return {"id": updated["id"], "version": updated["version"], "nodes": len(updated["nodes"])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("workflow_id", nargs="?", type=int, default=8)
    args = parser.parse_args()
    print(json.dumps(upgrade(args.workflow_id), ensure_ascii=False))
