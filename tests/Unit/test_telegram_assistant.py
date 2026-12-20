from __future__ import annotations

import importlib
import json
import sqlite3
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.http.requests.TelegramAssistantRequest import TelegramCommandWrite
from app.services.telegram.BotManager import BotManager
from app.services.telegram.MessageParser import MessageParser
from app.services.telegram.MetadataResolver import MetadataResolver
from app.services.telegram.AttachmentManager import AttachmentManager
from app.services.telegram.CommandRouter import CommandRouter
from app.workers.TelegramWorkflowRunner import _trigger
from app.workers.TelegramWorkflowRunner import _skip_waiting_input
from app.workers.TelegramWorkflowRunner import (
    BotConfig,
    _dispatch_pending,
    _reconcile_shadowed_pending,
    _expire_conversations,
    _report_completed,
)
from app.services.telegram.WorkflowSnapshot import render_workflow_snapshot
from app.workflows.nodes.core.Project import telegram_inputs
from app.workflows.nodes.ai.Gemini import GeminiNode
from app.workflows.nodes.browser.Browser import _interpolate_target
from app.models import TelegramMenu


def test_command_name_is_normalized_and_run_requires_workflow():
    body = TelegramCommandWrite(
        command="/Movie_2",
        description="Create a recap",
        action_type="run_workflow",
        target_workflow_id=12,
    )
    assert body.command == "movie_2"
    with pytest.raises(ValidationError):
        TelegramCommandWrite(command="movie", description="Run", action_type="run_workflow")


def test_command_input_mapping_accepts_safe_fields_only():
    body = TelegramCommandWrite(
        command="movie", description="Create", action_type="run_workflow",
        target_workflow_id=12, input_mapping={"movie_title": "title"},
    )
    assert body.input_mapping == {"movie_title": "title"}
    with pytest.raises(ValidationError):
        TelegramCommandWrite(
            command="movie", description="Create", action_type="run_workflow",
            target_workflow_id=12, input_mapping={"movie_title": "settings.title"},
        )


def test_default_catalog_does_not_claim_unavailable_operations():
    catalog = {item["command"]: item for item in BotManager.capability_catalog()}
    assert catalog["projects"]["available"] is True
    assert catalog["pause"]["available"] is False
    assert catalog["screenshot"]["available"] is True
    assert catalog["cancel"]["available"] is True
    assert catalog["retry"]["available"] is True
    assert catalog["resume"]["available"] is True
    assert catalog["skip"]["available"] is True


def test_workflow_snapshot_is_a_real_png_with_run_nodes(tmp_path):
    run = SimpleNamespace(
        workflow_json=json.dumps([
            {"id": "trigger", "type": "core.telegram_trigger", "depends_on": [],
             "position": {"x": 0, "y": 0}},
            {"id": "render", "type": "video.render", "depends_on": ["trigger"],
             "position": {"x": 300, "y": 120}},
        ]),
        results_json=json.dumps({"trigger": {"state": "completed"},
                                 "render": {"state": "running"}}),
        current_node="render", progress=48, state="running",
    )
    target = render_workflow_snapshot(run, tmp_path / "state.png")
    value = target.read_bytes()
    assert value.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(value) > 1000


def test_skip_control_answers_the_pending_run_once():
    queue = sqlite3.connect(":memory:")
    queue.execute("""CREATE TABLE conversations (
        id TEXT PRIMARY KEY, run_id INTEGER, response_json TEXT, created_at REAL
    )""")
    queue.execute("""CREATE TABLE conversation_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT,
        direction TEXT, payload_json TEXT, created_at REAL
    )""")
    queue.execute(
        "INSERT INTO conversations(id,run_id,response_json,created_at) VALUES (?,?,NULL,?)",
        ("question-1", 91, 1.0),
    )
    event = {"chat_id": 42, "sender_id": 42, "message_id": 8, "update_id": 9}
    assert _skip_waiting_input(queue, 91, event) is True
    assert _skip_waiting_input(queue, 91, event) is False
    response = json.loads(queue.execute(
        "SELECT response_json FROM conversations WHERE id='question-1'"
    ).fetchone()[0])
    assert response["value"] == "skip"
    assert queue.execute("SELECT COUNT(*) FROM conversation_messages").fetchone()[0] == 1


def test_busy_workflow_consumes_trigger_instead_of_replaying_it(monkeypatch):
    runner = importlib.import_module("app.workers.TelegramWorkflowRunner")
    queue = sqlite3.connect(":memory:")
    queue.execute("""CREATE TABLE incoming (
        update_id INTEGER PRIMARY KEY, workflow_id INTEGER NOT NULL,
        chat_id INTEGER NOT NULL, payload_json TEXT NOT NULL,
        state TEXT NOT NULL, run_id INTEGER
    )""")
    event = {"chat_id": 42, "text": "/recap", "command": "/recap"}
    queue.execute(
        "INSERT INTO incoming(update_id,workflow_id,chat_id,payload_json,state) "
        "VALUES (?,?,?,?,?)", (1, 8, 42, json.dumps(event), "pending"),
    )
    definition = SimpleNamespace(
        id=8, user_id=1,
        nodes_json=json.dumps([{
            "id": "telegram", "type": "core.telegram_trigger", "depends_on": [],
            "settings": {"enabled": True, "allowed_chat_ids": [42]},
        }]),
    )

    class FakeDb:
        def __enter__(self): return self
        def __exit__(self, *_args): return None
        def get(self, _model, identifier): return definition if identifier == 8 else None

    def busy(*_args, **_kwargs):
        from fastapi import HTTPException
        raise HTTPException(409, "Workflow already has active run #99")

    messages = []
    monkeypatch.setattr(runner, "SessionLocal", FakeDb)
    monkeypatch.setattr(runner, "launch_external_event", busy)
    monkeypatch.setattr(runner, "_notify", lambda _token, chat, text, *_args: messages.append((chat, text)))
    bot = BotConfig(key="bot", token="1234:" + "a" * 24, workflow_sources={8: (1, None)})
    _dispatch_pending(queue, object(), bot)
    assert queue.execute("SELECT state FROM incoming WHERE update_id=1").fetchone()[0] == "consumed"
    assert len(messages) == 1
    assert "Workflow" in messages[0][1]


def test_startup_reconciliation_routes_answer_shadowed_by_active_run():
    conversation = importlib.import_module("app.services.telegram.ConversationManager")
    queue = sqlite3.connect(":memory:")
    queue.execute("""CREATE TABLE incoming (
        update_id INTEGER PRIMARY KEY, workflow_id INTEGER NOT NULL,
        chat_id INTEGER NOT NULL, payload_json TEXT NOT NULL,
        state TEXT NOT NULL, run_id INTEGER
    )""")
    conversation.ensure_table(queue)
    queue.execute(
        "INSERT INTO conversations "
        "(id,chat_id,kind,created_at,expires_at,choices_json,response_json,run_id,session_key) "
        "VALUES ('q',42,'text',1,9999999999,'{}',NULL,99,'source')"
    )
    answer = json.dumps({
        "update_id": 11, "chat_id": 42, "chat_type": "private",
        "chat": {"id": 42, "type": "private"}, "sender_id": 42,
        "sender": {"id": 42}, "message_id": 7, "date": 2_000_000_000,
        "text": "https://example.com/video",
    })
    queue.executemany(
        "INSERT INTO incoming VALUES (?,?,?,?,?,?)",
        [
            (10, 8, 42, "{}", "started", 99),
            (11, 8, 42, answer, "pending", None),
            (12, 8, 77, "{}", "pending", None),
            (13, 9, 42, "{}", "pending", None),
        ],
    )

    assert _reconcile_shadowed_pending(queue) == 1
    states = dict(queue.execute("SELECT update_id,state FROM incoming").fetchall())
    assert states == {10: "started", 11: "consumed", 12: "pending", 13: "pending"}
    response = json.loads(queue.execute(
        "SELECT response_json FROM conversations WHERE id='q'"
    ).fetchone()[0])
    assert response["value"] == "https://example.com/video"


def test_expired_interaction_notifies_once_and_is_not_reported_again(monkeypatch):
    runner = importlib.import_module("app.workers.TelegramWorkflowRunner")
    queue = sqlite3.connect(":memory:")
    queue.execute("""CREATE TABLE incoming (
        update_id INTEGER PRIMARY KEY, workflow_id INTEGER NOT NULL,
        chat_id INTEGER NOT NULL, payload_json TEXT NOT NULL,
        state TEXT NOT NULL, run_id INTEGER
    )""")
    queue.execute("""CREATE TABLE conversations (
        id TEXT PRIMARY KEY, chat_id INTEGER, response_json TEXT,
        expires_at REAL, run_id INTEGER
    )""")
    queue.execute(
        "INSERT INTO incoming VALUES (1,8,42,'{}','started',99)"
    )
    queue.execute(
        "INSERT INTO conversations VALUES ('q',42,NULL,?,99)", (0,),
    )
    run = SimpleNamespace(id=99, state="waiting_input", error=None, finished_at=None)

    class FakeDb:
        def __enter__(self): return self
        def __exit__(self, *_args): return None
        def get(self, _model, identifier): return run if identifier == 99 else None
        def commit(self): return None

    messages = []
    monkeypatch.setattr(runner, "SessionLocal", FakeDb)
    monkeypatch.setattr(runner, "_notify", lambda _token, chat, text, *_args: messages.append((chat, text)))
    bot = BotConfig(key="bot", token="1234:" + "a" * 24)
    _expire_conversations(queue, bot)
    _report_completed(queue, bot)
    assert run.state == "failed"
    assert queue.execute("SELECT state FROM incoming WHERE run_id=99").fetchone()[0] == "failed"
    assert len(messages) == 1
    assert "expired" in messages[0][1]


def test_multilingual_key_value_parser_and_multiline_description():
    parsed = MessageParser.parse(
        "/recap\n\nاسم الفيلم: Inception\nTitre: Un rêve partagé\nالوصف: السطر الأول\nالسطر الثاني\nLangue: Arabic\nCompte: karim",
        {"input_format": "key_value"},
    )
    assert parsed["values"]["movie_title"] == "Inception"
    assert parsed["values"]["title"] == "Un rêve partagé"
    assert parsed["values"]["description"] == "السطر الأول\nالسطر الثاني"
    assert parsed["values"]["language"] == "Arabic"
    assert parsed["values"]["account_name"] == "karim"
    assert parsed["original_message"].startswith("/recap")


def test_text_mode_auto_detects_named_runtime_inputs():
    parsed = MessageParser.parse(
        "/recap\nMovie: Inception\nLanguage: Arabic\nVisibility: private",
        {"input_format": "text"},
    )
    assert parsed["values"] == {
        "movie_title": "Inception",
        "language": "Arabic",
        "visibility": "private",
    }


def test_project_runtime_inputs_preserve_values_and_map_downloaded_media():
    result = telegram_inputs({
        "telegram": {
            "trigger": {"type": "telegram"},
            "parameters": {"language": "Arabic", "visibility": "private"},
            "values": {"movie_title": "Inception"},
            "attachments": [
                {"type": "photo", "local_path": "C:/media/poster.jpg"},
                {"type": "video", "local_path": "C:/media/source.mp4"},
                {"type": "voice", "local_path": "C:/media/voice.ogg"},
            ],
            "original_message": "/recap Movie: Inception",
            "chat_id": 42,
            "message_id": 7,
        }
    })
    assert result["values"]["movie_title"] == "Inception"
    assert result["values"]["language"] == "Arabic"
    assert result["values"]["thumbnail"] == "C:/media/poster.jpg"
    assert result["values"]["source_video"] == "C:/media/source.mp4"
    assert result["values"]["narration"] == "C:/media/voice.ogg"
    assert result["chat_id"] == 42


def test_project_runtime_inputs_merge_persisted_conversation_values():
    result = telegram_inputs({
        "trigger": {
            "trigger": {"type": "telegram"}, "values": {},
            "film_name": "A cinematic desert story", "chat_id": 42,
        },
        "collect": {
            "fields_completed": 3,
            "values": {"title": "My title", "language": "Arabic", "visibility": "PUBLIC"},
        },
    })
    assert result["values"]["movie_title"] == "A cinematic desert story"
    assert result["values"]["title"] == "My title"
    assert result["values"]["visibility"] == "PUBLIC"


def test_gemini_video_prompt_uses_safe_workflow_expressions(tmp_path, monkeypatch):
    captured = {}
    monkeypatch.setattr(GeminiNode, "_paid_guard", staticmethod(lambda *_: None))
    monkeypatch.setattr(GeminiNode, "_model", staticmethod(lambda *_args, **_kwargs: "gemini-omni-1.1-flash"))

    def request(_url, _cfg, method="GET", data=None):
        captured.update(data or {})
        return {"id": "interaction-1", "status": "pending"}

    monkeypatch.setattr(GeminiNode, "_json_call", staticmethod(request))
    result = GeminiNode._generate_video(
        {
            "prompt": "Create {{ collect.values.title }} in {{ collect.values.language }}",
            "video_model": "gemini-omni-1.1-flash", "video_aspect_ratio": "16:9",
        },
        {"collect": {"values": {"title": "My film", "language": "Arabic"}}},
        None, tmp_path, {"id": "generate"},
    )
    assert captured["input"] == "Create My film in Arabic"
    assert result["interaction_id"] == "interaction-1"


def test_browser_targets_support_existing_safe_expression_syntax():
    target = _interpolate_target(
        {"strategy": "css", "value": "button[name={{ project.metadata.visibility }}]"},
        {"project": {"metadata": {"visibility": "PRIVATE"}}},
    )
    assert target == {"strategy": "css", "value": "button[name=PRIVATE]"}


def test_attachment_content_validation_rejects_spoofed_extension(tmp_path):
    spoofed = tmp_path / "spoofed.jpg"
    spoofed.write_bytes(b"not-a-jpeg")
    with pytest.raises(ValueError, match="JPEG content is invalid"):
        AttachmentManager._validate_content(spoofed, ".jpg")

    valid = tmp_path / "valid.jpg"
    valid.write_bytes(b"\xff\xd8\xff" + b"content")
    AttachmentManager._validate_content(valid, ".jpg")


def test_conversation_releases_worker_and_resumes_from_persisted_reply(tmp_path, monkeypatch):
    module = importlib.import_module("app.services.telegram.ConversationManager")
    database = tmp_path / "conversation.sqlite3"

    def connect():
        db = sqlite3.connect(database)
        module.ensure_table(db)
        db.commit()
        return db

    monkeypatch.setattr(module, "connect", connect)
    monkeypatch.setattr(module, "current_run_id", lambda: 99)
    session_id = module.ConversationManager.open(42, "text", 60, session_key="question")
    with pytest.raises(module.ConversationPending):
        module.ConversationManager.wait(session_id)

    with connect() as db:
        resumed = module.route_update(db, {
            "update_id": 7,
            "message": {
                "message_id": 8, "date": 2_000_000_000, "text": "Inception",
                "chat": {"id": 42, "type": "private"},
                "from": {"id": 42},
            },
        })
        db.commit()
    assert resumed == 99
    assert module.ConversationManager.wait(session_id)["value"] == "Inception"
    module.ConversationManager.close(session_id)


def test_collect_input_sessions_keep_each_completed_field_across_resumes(tmp_path, monkeypatch):
    module = importlib.import_module("app.services.telegram.ConversationManager")
    database = tmp_path / "fields.sqlite3"

    def connect():
        db = sqlite3.connect(database)
        module.ensure_table(db)
        db.commit()
        return db

    monkeypatch.setattr(module, "connect", connect)
    monkeypatch.setattr(module, "current_run_id", lambda: 101)
    title_session = module.ConversationManager.open(42, "text", 60, session_key="collect:title")
    with connect() as db:
        assert module.route_update(db, {
            "update_id": 1,
            "message": {"message_id": 1, "date": 2_000_000_000, "text": "My title",
                        "chat": {"id": 42, "type": "private"}, "from": {"id": 42}},
        }) == 101
        db.commit()
    assert module.ConversationManager.wait(title_session)["value"] == "My title"
    assert module.ConversationManager.open(42, "text", 60, session_key="collect:title") == title_session
    link_session = module.ConversationManager.open(42, "text", 60, session_key="collect:source_link")
    assert link_session != title_session
    assert module.ConversationManager.run_session_exists("collect:title") is True
    module.ConversationManager.close_run_sessions("collect:")
    assert module.ConversationManager.run_session_exists("collect:title") is False


def test_media_group_is_queued_as_one_event_with_all_attachments(monkeypatch):
    runner = importlib.import_module("app.workers.TelegramWorkflowRunner")
    queue = sqlite3.connect(":memory:")
    queue.execute("""CREATE TABLE incoming (
        update_id INTEGER PRIMARY KEY, workflow_id INTEGER NOT NULL,
        chat_id INTEGER NOT NULL, payload_json TEXT NOT NULL,
        state TEXT NOT NULL, run_id INTEGER
    )""")
    monkeypatch.setattr(runner, "_registered_response", lambda *_: None)
    monkeypatch.setattr(runner, "_candidate", lambda event, _bot: (12, event))

    def update(update_id, file_id, caption=""):
        return {
            "update_id": update_id,
            "message": {
                "message_id": update_id, "date": 2_000_000_000,
                "caption": caption, "media_group_id": "album-1",
                "chat": {"id": 42, "type": "private"},
                "from": {"id": 42},
                "photo": [{"file_id": file_id, "file_unique_id": f"u-{file_id}", "width": 100, "height": 100}],
            },
        }

    runner._store_updates(
        queue,
        [update(10, "file-a", "/recap\nTitle: Custom"), update(11, "file-b")],
        object(),
        object(),
    )
    rows = queue.execute("SELECT update_id,state,payload_json FROM incoming ORDER BY update_id").fetchall()
    assert [(row[0], row[1]) for row in rows] == [(10, "pending"), (11, "consumed")]
    import json
    payload = json.loads(rows[0][2])
    assert payload["attachments_count"] == 2
    assert [item["file_id"] for item in payload["attachments"]] == ["file-a", "file-b"]


def test_menu_builder_renders_native_paginated_inline_keyboard():
    row = TelegramMenu(
        id=3, user_id=1, bot_id=2, name="Main", message="Hello {{name}}",
        keyboard_type="inline", enabled=True, favorite=True, page_size=1,
        items_json='[{"label":"Start","value":"start","action":"command","row":1,"column":1},{"label":"Help","value":"help","action":"command","row":1,"column":2}]',
        advanced_json="{}",
    )
    rendered = BotManager.render_menu_row(row, {"name": "Karim"}, page=1)
    assert rendered["text"] == "Hello Karim"
    assert rendered["pages"] == 2
    callback = rendered["reply_markup"]["inline_keyboard"][0][0]
    assert callback["text"] == "Start"
    assert callback["callback_data"].startswith("mn:3:")
    assert callback["callback_data"].endswith(":0:1")
    assert rendered["reply_markup"]["inline_keyboard"][-1][0]["callback_data"].endswith(":page:2")


def test_smart_merge_precedence_and_ai_only_receives_missing_fields():
    calls = []

    def generate(fields, context):
        calls.append((fields, context))
        return {"description": "Generated", "title": "Must not replace manual"}

    result = MetadataResolver.resolve(
        mode="smart_merge",
        user_values={"title": "Manual title"},
        project_values={"language": "Arabic"},
        workflow_defaults={"visibility": "private"},
        required_fields=["title", "description", "language", "visibility"],
        ai_generate=generate,
    )
    assert calls[0][0] == ["description"]
    assert result["values"]["title"] == "Manual title"
    assert result["fields"]["title"] == {"value": "Manual title", "source": "telegram", "locked": True}
    assert result["fields"]["description"]["source"] == "ai"
    assert result["complete"] is True


def test_smart_merge_skips_ai_when_every_required_field_exists():
    def unexpected(*_):
        pytest.fail("AI must not run when required metadata is complete")

    result = MetadataResolver.resolve(
        mode="smart_merge",
        user_values={"title": "T", "description": "D"},
        required_fields=["title", "description"],
        ai_generate=unexpected,
    )
    assert result["complete"] is True


def test_ask_if_missing_reports_missing_without_inventing_operational_values():
    result = MetadataResolver.resolve(
        mode="ask_if_missing",
        user_values={"title": "T"},
        required_fields=["title", "account_name", "project_id"],
    )
    assert result["missing"] == ["account_name", "project_id"]
    assert result["needs_user_input"] is True


def test_permission_checks_are_tool_specific_and_admin_is_explicitly_privileged():
    assert CommandRouter.permits({"role": "operator", "permissions": ["workflows.read"]}, "workflows.read")
    assert not CommandRouter.permits({"role": "operator", "permissions": ["workflows.read"]}, "workflows.run")
    assert CommandRouter.permits({"role": "admin", "permissions": []}, "workflows.run")


def test_disabled_telegram_roots_do_not_make_active_trigger_ambiguous():
    class Definition:
        nodes_json = """[
          {"id":"active","type":"core.telegram_trigger","depends_on":[],"settings":{"enabled":true}},
          {"id":"disabled","type":"telegram.command_trigger","depends_on":[],"settings":{"enabled":false}}
        ]"""

    assert _trigger(Definition())["id"] == "active"
