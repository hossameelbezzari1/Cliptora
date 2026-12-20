from __future__ import annotations

import copy
import sys
from contextlib import nullcontext
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.workflows.engine.Engine import _condition_satisfied, run_graph
from app.workflows.engine.Registry import discovered
from app.workflows.nodes.FormTrigger import FormTriggerNode
from app.workflows.nodes.ai.AIAgent import AIAgentNode
from app.workflows.nodes.core.ExternalTriggers import TelegramTriggerNode
from app.workflows.nodes.core.Project import telegram_inputs
from app.workflows.nodes.core.UnifiedInput import UnifiedInputNode
from app.workflows.nodes.telegram.Interactions import TelegramInteractionsNode
from scripts.upgrade_conclution_film_agent import REMOVED, prepare_nodes


def _base_nodes():
    return [
        {"id": "core_telegram_trigger", "type": "core.telegram_trigger", "depends_on": [],
         "settings": {"enabled": True, "allowed_chat_ids": [42], "command": "/recap",
                      "match_mode": "any", "test_chat_id": 42}, "position": {}},
        {"id": "core_form_trigger", "type": "core.form_trigger", "depends_on": [],
         "settings": {"enabled": True, "fields": []}, "position": {}},
        {"id": "telegram_collect_inputs", "type": "telegram.collect_inputs",
         "depends_on": ["core_telegram_trigger"], "settings": {}, "position": {}},
        {"id": "gemini_movie_research", "type": "ai.gemini",
         "depends_on": ["telegram_collect_inputs"],
         "settings": {"prompt": "{{ telegram_collect_inputs.values.title }}"}, "position": {}},
        {"id": "core_project_context", "type": "core.project_context",
         "depends_on": ["gemini_movie_research"], "settings": {}, "position": {}},
        {"id": "telegram_send_research", "type": "telegram.reply_keyboard",
         "depends_on": ["gemini_movie_research"], "settings": {}, "position": {}},
        {"id": "pickle_load", "type": "pickle.load", "depends_on": ["core_project_context"],
         "settings": {}, "position": {}},
        {"id": "telegram_send_generated_video", "type": "telegram.send_video",
         "depends_on": ["core_project_context"], "settings": {}, "position": {}},
        {"id": "browser_commands", "type": "browser.commands",
         "depends_on": ["core_project_context"],
         "settings": {"actions": [{"command": "fill", "target": "#description-textarea #textbox",
                                     "value": "{{ telegram_collect_inputs.values.description }}"}]},
         "position": {}},
        {"id": "browser_playwright", "type": "browser.playwright",
         "depends_on": ["pickle_load", "browser_commands", "telegram_collect_inputs"],
         "settings": {}, "position": {}},
        {"id": "telegram_send_youtube_result", "type": "telegram.reply_keyboard",
         "depends_on": ["browser_playwright"], "settings": {}, "position": {}},
    ]


def test_upgrade_builds_independent_agent_and_form_architecture():
    upgraded = prepare_nodes(_base_nodes())
    by_id = {node["id"]: node for node in upgraded}
    assert not REMOVED.intersection(by_id)
    assert by_id["telegram_ai_agent"]["depends_on"] == [
        "core_telegram_trigger", "agent_chat_model", "agent_memory", "agent_tools",
    ]
    assert by_id["telegram_ai_agent"]["settings"]["__cliptora_ui_target_handles"] == {
        "agent_chat_model": "chat_model",
        "agent_memory": "memory", "agent_tools": "tool",
    }
    assert by_id["unified_input"]["depends_on"] == ["telegram_ai_agent", "core_form_trigger"]
    assert by_id["if_local_video"]["when"] == "input_ready"
    assert by_id["gemini_movie_research"]["depends_on"] == ["unified_input", "import_media"]
    assert by_id["gemini_movie_research"]["when"] == "always"
    assert "telegram_collect_inputs" not in str(upgraded)
    assert by_id["browser_playwright"]["depends_on"] == [
        "pickle_load", "browser_commands", "validate_publication_assets",
    ]
    assert "workflow_result" not in by_id
    assert by_id["core_telegram_trigger"]["settings"]["match_mode"] == "any"
    assert by_id["core_telegram_trigger"]["settings"]["command"] == ""
    assert by_id["browser_commands"]["settings"]["__cliptora_ui_label"] == "YouTube Upload Commands"
    assert by_id["telegram_send_result"]["type"] == "telegram.send_message"
    assert by_id["telegram_send_result"]["depends_on"] == [
        "publication_report", "notification_destination", "should_notify",
    ]
    assert by_id["telegram_send_result"]["when"] == "condition_true"

    expected_conditions = {"if_local_video", "if_download_url", "should_notify"}
    assert all(by_id[node_id]["type"] == "flow.if" for node_id in expected_conditions)
    assert by_id["select_uploaded_media"]["type"] == "media.select_input"
    assert by_id["select_uploaded_media"]["when"] == "condition_true"
    assert by_id["if_download_url"]["when"] == "condition_false"
    assert by_id["download_media"]["type"] == "media.download_input"
    assert by_id["import_media"]["type"] == "media.import_input"
    assert by_id["resolve_thumbnail"]["type"] == "media.resolve_thumbnail"
    assert by_id["validate_publication_assets"]["type"] == "publish.validate_assets"
    assert by_id["verify_publication"]["type"] == "publish.verify_browser"
    assert by_id["publication_report"]["type"] == "publish.build_report"
    assert by_id["telegram_ai_agent"]["settings"]["required_fields"] == [
        "movie_title", "language", "account_name", "visibility",
    ]
    assert not any(node["type"] == "flow.merge" for node in upgraded)
    fields = {field["name"]: field for field in by_id["core_form_trigger"]["settings"]["fields"]}
    assert fields["video_upload"]["type"] == "video"
    assert fields["thumbnail_upload"]["type"] == "image"
    actions = by_id["browser_commands"]["settings"]["actions"]
    assert any(action.get("value") == "{{ validate_publication_assets.thumbnail_path }}" for action in actions)
    assert any(action.get("value") == "{{ validate_publication_assets.metadata.tags_text }}" for action in actions)


def test_telegram_montage_only_stops_before_publishing_without_editing_the_workflow():
    from app.services.WorkflowExternalEvents import telegram_montage_nodes

    nodes = prepare_nodes(_base_nodes())
    before = copy.deepcopy(nodes)
    selected = telegram_montage_nodes(nodes, {"text": "واخا بدا المونتاج بلا نشر #montage_only"})
    types = {node["type"] for node in selected}
    assert {"core.telegram_trigger", "ai.agent", "core.project_context"} <= types
    assert not any(kind.startswith(("publish.", "browser.", "pickle.")) for kind in types)
    assert nodes == before
    assert telegram_montage_nodes(nodes, {"text": "سلام"}) == nodes


def test_upgrade_is_idempotent():
    once = prepare_nodes(_base_nodes())
    twice = prepare_nodes(copy.deepcopy(once))
    assert [node["id"] for node in twice] == [node["id"] for node in once]
    assert len({node["id"] for node in twice}) == len(twice)


def test_or_triggers_return_inactive_instead_of_failing(tmp_path):
    telegram = TelegramTriggerNode().execute_operation(
        "core.telegram_trigger",
        {"settings": {"enabled": True, "or_trigger": True,
                      "allowed_chat_ids": [42], "command": "/recap"}},
        {}, None, tmp_path,
    )
    form = FormTriggerNode().execute_operation(
        "core.form_trigger",
        {"depends_on": [], "settings": {"enabled": True, "or_trigger": True, "fields": []}},
        {}, None, tmp_path,
    )
    assert telegram["inactive"] is True
    assert form["inactive"] is True


def test_chat_trigger_accepts_plain_text_without_a_slash_command(tmp_path):
    result = TelegramTriggerNode().execute_operation(
        "core.telegram_trigger",
        {"settings": {
            "enabled": True, "or_trigger": True, "allowed_chat_ids": [42],
            "command": "", "match_mode": "any", "input_format": "text",
            "__cliptora_trigger_event": {
                "origin": "telegram", "chat_id": 42, "text": "بغيت فيلم جديد",
            },
        }},
        {}, None, tmp_path,
    )
    assert result["original_message"] == "بغيت فيلم جديد"
    assert result["command"] == ""
    assert result["values"]["message"] == "بغيت فيلم جديد"


def test_final_telegram_node_sends_a_message_without_browser_commands(monkeypatch, tmp_path):
    calls = []

    class Client:
        def call(self, method, payload):
            calls.append((method, payload))
            return {"message_id": 9, "chat": {"id": payload["chat_id"]}, "text": payload["text"]}

    monkeypatch.setattr(TelegramInteractionsNode, "client", staticmethod(lambda _config: Client()))
    result = TelegramInteractionsNode().execute_operation(
        "telegram.send_message",
        {"settings": {"chat_id": 42, "message": "Published", "disable_notification": False}},
        {}, None, tmp_path,
    )
    assert calls == [("sendMessage", {
        "chat_id": 42, "text": "Published", "disable_notification": False,
    })]
    assert result["message_id"] == 9


def test_unified_input_normalizes_form_and_telegram_agent(tmp_path):
    node = UnifiedInputNode()
    form = node.execute_operation(
        "core.unified_input", {},
        {"form": {"trigger": "form", "submitted": True, "data": {"movie_title": "Arrival"}},
         "agent": {"inactive": True}}, None, tmp_path,
    )
    assert form == {
        "active_trigger": "form", "ready": True, "confirmed": True,
        "values": {"movie_title": "Arrival"}, "telegram": None, "attachments": [],
    }
    telegram = node.execute_operation(
        "core.unified_input", {},
        {"form": {"trigger": "form", "submitted": False, "inactive": True, "data": {}},
         "agent": {"workflow_input": {"ready": True, "confirmed": True,
                                       "values": {"movie_title": "Arrival"},
                                       "telegram": {"chat_id": 42}}}}, None, tmp_path,
    )
    assert telegram["active_trigger"] == "telegram"
    assert telegram["telegram"]["chat_id"] == 42


def test_unified_input_rejects_two_active_branches(tmp_path):
    with pytest.raises(ValueError, match="both active"):
        UnifiedInputNode().execute_operation(
            "core.unified_input", {},
            {"form": {"trigger": "form", "submitted": True, "data": {}},
             "agent": {"workflow_input": {"ready": True, "values": {}}}},
            None, tmp_path,
        )


def test_input_ready_condition_gates_downstream_execution():
    assert _condition_satisfied("input_ready", {"unified": {"ready": True}}, False, {}) is True
    assert _condition_satisfied("input_ready", {"unified": {"ready": False}}, False, {}) is False
    assert _condition_satisfied(
        "telegram_active", {"unified": {"active_trigger": "telegram"}}, False, {},
    ) is True
    assert _condition_satisfied(
        "telegram_active", {"unified": {"active_trigger": "form"}}, False, {},
    ) is False


def test_conditional_or_merge_runs_with_only_the_active_branch(tmp_path):
    nodes = [
        {
            "id": "decision", "type": "flow.if", "depends_on": [],
            "settings": {"conditions": [{
                "type": "boolean", "operator": "is_true",
                "left": {"mode": "fixed", "value": True},
                "right": {"mode": "fixed", "value": True},
            }]}, "when": "always", "retry_limit": 0, "cache": False, "position": {},
        },
        {
            "id": "yes", "type": "flow.merge", "depends_on": ["decision"],
            "settings": {"mode": "combine"}, "when": "condition_true",
            "retry_limit": 0, "cache": False, "position": {},
        },
        {
            "id": "no", "type": "flow.merge", "depends_on": ["decision"],
            "settings": {"mode": "combine"}, "when": "condition_false",
            "retry_limit": 0, "cache": False, "position": {},
        },
        {
            "id": "joined", "type": "flow.merge", "depends_on": ["yes", "no"],
            "settings": {"mode": "combine"}, "when": "always",
            "retry_limit": 0, "cache": False, "position": {},
        },
    ]
    result = run_graph(nodes, None, tmp_path, lambda *_args: None)
    assert result["nodes"]["yes"]["state"] == "completed"
    assert result["nodes"]["no"]["state"] == "skipped"
    assert result["nodes"]["joined"]["state"] == "completed"


def test_confirmation_is_explicit_and_multilingual():
    for text in ("Confirm", "Oui lance", "نعم ابدأ", "واخا بدا", "بدا دابا"):
        assert AIAgentNode._explicit_confirmation(text) is True
    assert AIAgentNode._explicit_confirmation("maybe later") is False


def test_telegram_agent_collects_persists_confirms_and_emits_shared_input(monkeypatch, tmp_path):
    from app.services.telegram import AgentWorkflowTools as tools_module
    from app.services.telegram import SessionManager as session_module
    from app.workflows.nodes.ai import Gemini as gemini_module
    from app.workflows.utils import Credentials as credentials_module

    monkeypatch.setattr(credentials_module, "bind_for_node", lambda _node: nullcontext())
    monkeypatch.setattr(
        gemini_module.GeminiNode, "message_model",
        staticmethod(lambda *_args, **_kwargs: {
            "text": '{"reply":"Ready.","intent":"execute","values":{},"tool_call":null}'
        }),
    )
    saved = []
    monkeypatch.setattr(
        session_module.SessionManager, "execute",
        classmethod(lambda cls, *args, **kwargs: saved.append((args, kwargs)) or {"ok": True}),
    )
    delivered = []
    monkeypatch.setattr(
        tools_module.AgentWorkflowTools, "execute",
        classmethod(lambda cls, tool, arguments, **kwargs:
                    delivered.append((tool, arguments, kwargs)) or {"ok": True, "delivered": True}),
    )

    settings = {
        "interaction_mode": "telegram_workflow", "prompt_source": "define_below",
        "prompt": "Handle turn", "required_fields": ["movie_title"],
        "confirmation_required": True,
        "__cliptora_ui_target_handles": {
            "model": "chat_model", "memory": "memory", "tools": "tool",
        },
    }
    outputs = {
        "trigger": {
            "trigger": {"type": "telegram", "status": "received"},
            "chat_id": 42, "message_id": 8, "original_message": "Confirm",
            "values": {},
        },
        "model": {"chat_model": {"provider": "gemini", "model": "gemini-3.8-flash",
                                   "credential_id": 1}},
        "memory": {"agent_memory": {
            "scope": "telegram_conversation", "values": {"draft": {"movie_title": "Arrival"}},
            "session_key": "movie", "credential_id": 42, "chat_id": 42,
            "retention_days": 30, "max_messages": 8,
        }},
        "tools": {"agent_tools": {
            "enabled": ["reply_message"], "credential_id": 42,
            "allowed_chat_ids": [42], "confirmation_required": True,
        }},
    }
    result = AIAgentNode().execute_operation(
        "ai.agent", {"settings": settings, "_agent_tool_specs": {}},
        outputs, None, tmp_path,
    )
    assert result["workflow_input"]["ready"] is True
    assert result["workflow_input"]["values"]["movie_title"] == "Arrival"
    assert saved
    assert delivered[0][0] == "reply_message"


def test_project_reads_shared_contract_without_telegram_dependency():
    result = telegram_inputs({
        "unified": {"active_trigger": "form", "values": {"movie_title": "Dune"},
                    "telegram": None},
    })
    assert result["values"] == {"movie_title": "Dune"}
    assert result["attachments"] == []


def test_new_nodes_are_registered():
    types = discovered()
    assert "core.unified_input" in types
    assert "core.workflow_result" in types
    assert "ai.agent_tools" in types
    assert "telegram.send_message" in types
    assert "media.select_input" in types
    assert "media.download_input" in types
    assert "media.import_input" in types
    assert "media.resolve_thumbnail" in types
    assert "publish.validate_assets" in types
    assert "publish.verify_browser" in types
