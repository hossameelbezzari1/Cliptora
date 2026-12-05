from __future__ import annotations

import json
import hashlib
import hmac
import time
import uuid
import base64
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.Database import Base
from app.core.Encryption import encrypt
from app.models import (
    BrowserAccount,
    BrowserAuditLog,
    BrowserConnection,
    BrowserJob,
    Credential,
    User,
)
from app.services.BrowserBridgeService import (
    DOMAINS,
    OPERATIONS,
    BrowserBridgeService,
    PairingStore,
    PROTOCOL_VERSION,
    EXPECTED_EXTENSION_ID,
)
from app.workflows.engine.Registry import node_metadata


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def bridge_db():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(
        engine,
        tables=[
            User.__table__, Credential.__table__, BrowserConnection.__table__,
            BrowserAccount.__table__, BrowserJob.__table__, BrowserAuditLog.__table__,
        ],
    )
    with Session(engine) as db:
        db.add(User(
            id=1, email="bridge@example.test", display_name="Bridge Test",
            password_hash="not-used",
        ))
        db.add(BrowserConnection(
            id="11111111-1111-4111-8111-111111111111", user_id=1,
            name="Test Chrome", installation_id="test-installation-001",
            encrypted_secret=encrypt({"pairing_secret": "s" * 48}), status="online",
        ))
        db.commit()
        yield db


def test_multiple_accounts_and_channels_create_reference_credentials(bridge_db):
    service = BrowserBridgeService()
    connection = bridge_db.get(BrowserConnection, "11111111-1111-4111-8111-111111111111")
    rows = service.register_accounts(bridge_db, connection, "youtube", [
        {"account_id": "google-a", "account_name": "Account A", "channel_id": "UC-one", "channel_name": "Channel One", "verified": True},
        {"account_id": "google-a", "account_name": "Account A", "channel_id": "UC-two", "channel_name": "Channel Two", "verified": True},
    ])

    assert [row["channel_id"] for row in rows] == ["UC-one", "UC-two"]
    assert len({row["credential_id"] for row in rows}) == 2
    credentials = bridge_db.query(Credential).all()
    assert len(credentials) == 2
    assert all(row.auth_type == "browser_bridge" for row in credentials)


def test_dispatch_is_idempotent_sequential_per_platform_and_parallel_between_platforms(bridge_db):
    service = BrowserBridgeService()
    common = dict(
        db=bridge_db, user_id=1,
        connection_id="11111111-1111-4111-8111-111111111111",
        parameters={}, node_id="test", timeout_seconds=120,
    )
    first = service.create_job(
        **common, provider="youtube", operation="get_my_videos",
        idempotency_key="same-request",
    )
    duplicate = service.create_job(
        **common, provider="youtube", operation="get_my_videos",
        idempotency_key="same-request",
    )
    second = service.create_job(
        **common, provider="youtube", operation="get_video",
        idempotency_key="second-youtube",
    )
    instagram = service.create_job(
        **common, provider="instagram", operation="get_account",
        idempotency_key="first-instagram",
    )

    assert duplicate.id == first.id
    dispatched = service.next_jobs(
        bridge_db,
        bridge_db.get(BrowserConnection, "11111111-1111-4111-8111-111111111111"),
    )
    assert {row.id for row in dispatched} == {first.id, instagram.id}
    bridge_db.refresh(second)
    assert second.state == "queued"


def test_hmac_auth_rejects_replay_and_media_token_tampering(bridge_db):
    service = BrowserBridgeService()
    connection_id = "11111111-1111-4111-8111-111111111111"
    timestamp = int(time.time())
    nonce = uuid.uuid4().hex
    signature = hmac.new(
        ("s" * 48).encode(), f"{connection_id}:{timestamp}:{nonce}".encode(), hashlib.sha256
    ).hexdigest()

    assert service.authenticate(bridge_db, connection_id, timestamp, nonce, signature).id == connection_id
    with pytest.raises(HTTPException) as replay:
        service.authenticate(bridge_db, connection_id, timestamp, nonce, signature)
    assert replay.value.status_code == 409

    job = BrowserJob(id=str(uuid.uuid4()), user_id=1)
    token = service.media_token(job, 120)
    service.validate_media_token(job, token)
    with pytest.raises(HTTPException):
        service.validate_media_token(job, token[:-1] + ("0" if token[-1] != "0" else "1"))


def test_pairing_codes_are_one_time_and_case_insensitive():
    store = PairingStore()
    code = store.issue(12, "My Chrome")

    assert store.consume(code.lower()) == (12, "My Chrome")
    with pytest.raises(HTTPException) as reused:
        store.consume(code)
    assert reused.value.status_code == 422


def test_social_publish_nodes_are_discoverable_and_browser_backed():
    metadata = node_metadata()
    expected = {
        "publish.youtube_upload": "youtube",
        "publish.tiktok_upload": "tiktok",
        "publish.instagram_upload_reel": "instagram",
        "publish.facebook_upload_video": "facebook",
    }

    for node_type, provider in expected.items():
        node = metadata[node_type]
        assert node["credentials"] == [provider]
        assert node["settings"]["connection_method"] in {
            "browser_bridge", "browser_session"
        }


def test_operation_and_domain_allowlists_cover_each_platform():
    for provider in ("youtube", "tiktok", "instagram", "facebook"):
        assert "discover_accounts" in OPERATIONS[provider]
        assert "verify_account" in OPERATIONS[provider]
        assert DOMAINS[provider]
        assert all(domain.endswith((".com", ".google")) for domain in DOMAINS[provider])


def test_extension_is_manifest_v3_without_cookie_or_remote_code_permissions():
    manifest = json.loads((ROOT / "extension" / "manifest.json").read_text("utf-8"))
    assert manifest["manifest_version"] == 3
    assert manifest["background"]["type"] == "module"
    assert "cookies" not in manifest["permissions"]
    assert "debugger" in manifest["permissions"]

    executable_sources = [
        ROOT / "extension" / "background.js",
        ROOT / "extension" / "popup" / "popup.js",
        *(ROOT / "extension" / "core").rglob("*.js"),
        *(ROOT / "extension" / "commands").rglob("*.js"),
        *(ROOT / "extension" / "macro").rglob("*.js"),
    ]
    source = "\n".join(path.read_text("utf-8") for path in executable_sources)
    assert "eval(" not in source
    assert "new Function" not in source
    assert "chrome.cookies" not in source
    assert "document.cookie" not in source
    debugger_users = [
        path.relative_to(ROOT).as_posix()
        for path in (ROOT / "extension").rglob("*.js")
        if "chrome.debugger.sendCommand" in path.read_text("utf-8")
    ]
    assert debugger_users == ["extension/core/FileInputController.js"]
    file_controller = (ROOT / debugger_users[0]).read_text("utf-8")
    for method in ("DOM.getDocument", "DOM.querySelector", "DOM.describeNode", "DOM.setFileInputFiles"):
        assert method in file_controller
    assert "message.method" not in file_controller
    digest = hashlib.sha256(base64.b64decode(manifest["key"])).digest()[:16]
    alphabet = "abcdefghijklmnop"
    derived = "".join(alphabet[nibble] for byte in digest for nibble in (byte >> 4, byte & 15))
    assert derived == EXPECTED_EXTENSION_ID


def test_generic_command_protocol_is_strict_correlated_and_duplicate_safe():
    service = BrowserBridgeService()
    with pytest.raises(ValueError, match="Unsupported browser command"):
        service.validate_command("evaluate", {"code": "alert(1)"})
    with pytest.raises(ValueError, match="Unsupported browser command parameters"):
        service.validate_command("click", {"target": "button", "javascript": "x"})

    item = service.queue_command(
        connection_id="connection-1", session_id="session-1", command="get_title",
        parameters={}, allowed_hosts=["example.com"], command_id="cmd_test",
    )
    duplicate = service.queue_command(
        connection_id="connection-1", session_id="session-1", command="get_title",
        parameters={}, allowed_hosts=["example.com"], command_id="cmd_test",
    )
    assert duplicate is item
    [payload] = service.pending_commands("connection-1")
    assert payload["protocol_version"] == PROTOCOL_VERSION
    assert payload["command_id"] == "cmd_test"
    service.apply_command_event("connection-1", {
        "type": "browser_command_ack", "command_id": "cmd_test",
    })
    service.apply_command_event("connection-1", {
        "type": "browser_command_result", "command_id": "cmd_test",
        "status": "completed", "result": {"title": "Example"},
    })
    assert service.wait_for_command(item, 100) == {"title": "Example"}


def test_cml_macro_is_dispatched_realtime_over_the_browser_command_socket():
    service = BrowserBridgeService()
    source = 'VERSION 1.0\nURL GOTO="https://example.com"\nGETTITLE AS=title'
    item = service.queue_command(
        connection_id="connection-1",
        session_id="macro-session",
        command="macro_run",
        parameters={"source": source, "inputs": {"requested_by": "workflow"}},
        allowed_hosts=["example.com"],
        command_id="macro_test",
    )

    [payload] = service.pending_commands("connection-1")
    assert item.payload == payload
    assert payload["type"] == "browser_command"
    assert payload["protocol_version"] == PROTOCOL_VERSION
    assert payload["command_id"] == "macro_test"
    assert payload["job_id"] == "macro_test"
    assert payload["session_id"] == "macro-session"
    assert payload["command"] == "macro_run"
    assert payload["parameters"] == {
        "source": source, "inputs": {"requested_by": "workflow"},
    }
    assert payload["allowed_hosts"] == ["example.com"]
    assert payload["timeout_ms"] == 15_000

    with pytest.raises(ValueError, match="Macro source"):
        service.validate_command("macro_run", {"source": ""})
    with pytest.raises(ValueError, match="Macro inputs"):
        service.validate_command("macro_run", {"source": "VERSION 1.0", "inputs": []})


def test_connection_loss_never_retries_ambiguous_browser_mutations():
    service = BrowserBridgeService()
    mutation = service.queue_command(
        connection_id="connection-1", session_id="session-1", command="click",
        parameters={"target": "#publish"}, allowed_hosts=["example.com"],
    )
    read = service.queue_command(
        connection_id="connection-1", session_id="session-1", command="get_url",
        parameters={}, allowed_hosts=["example.com"],
    )
    assert len(service.pending_commands("connection-1")) == 2
    service.connection_lost("connection-1")

    assert mutation.status == "awaiting_user_action"
    assert mutation.error["code"] == "reconciliation_required"
    assert read.status == "queued"
    assert service.pending_commands("connection-1")[0]["command"] == "get_url"


def test_command_sequences_are_validated_before_dispatch():
    service = BrowserBridgeService()
    item = service.queue_sequence(
        connection_id="connection-1", session_id="session-1",
        allowed_hosts=["example.com"], commands=[
            {"command": "get_url", "parameters": {}},
            {"command": "exists", "parameters": {"target": "main"}},
        ], sequence_id="seq_test",
    )
    [payload] = service.pending_commands("connection-1")
    assert payload["type"] == "browser_command_sequence"
    assert [row["command"] for row in payload["commands"]] == ["get_url", "exists"]
    assert item.payload["command_id"] == "seq_test"


def test_generic_commands_persist_across_service_processes(bridge_db, monkeypatch):
    import app.core.Database as database

    factory = sessionmaker(bind=bridge_db.get_bind(), expire_on_commit=False)
    monkeypatch.setattr(database, "SessionLocal", factory)
    worker_service = BrowserBridgeService()
    socket_service = BrowserBridgeService()
    item = worker_service.queue_command(
        connection_id="11111111-1111-4111-8111-111111111111",
        session_id="session-cross-process", command="get_title",
        parameters={}, allowed_hosts=["example.com"],
        command_id="cmd_cross_process_000000000000001",
    )
    [payload] = socket_service.pending_commands(
        "11111111-1111-4111-8111-111111111111"
    )
    assert payload["command_id"] == item.payload["command_id"]
    socket_service.apply_command_event(
        "11111111-1111-4111-8111-111111111111",
        {"type": "browser_command_result", "command_id": payload["command_id"],
         "status": "completed", "result": {"title": "Persisted"}},
    )
    assert worker_service.wait_for_command(item, 500) == {"title": "Persisted"}


def test_command_media_tokens_are_owner_bound_and_tamper_evident():
    service = BrowserBridgeService()
    token = service.command_media_token(42, 7, 120)
    assert service.validate_command_media_token(42, token) == 7
    with pytest.raises(HTTPException):
        service.validate_command_media_token(43, token)


def test_backend_account_profiles_are_declarative_and_bounded():
    from app.services.BrowserAccountProfiles import PROFILES, account_profile, normalize_identity

    service = BrowserBridgeService()
    assert set(PROFILES) == {"youtube", "tiktok", "instagram", "facebook"}
    for provider in PROFILES:
        profile = account_profile(provider)
        assert profile["home_url"].startswith("https://")
        assert isinstance(profile["current"]["fields"], dict)
        assert len(json.dumps(profile)) < 20_000
        assert service.validate_command(
            "get_current_account", {"provider": provider, "profile": profile}
        )["profile"] == profile

    with pytest.raises(ValueError, match="profile field"):
        service.validate_command("get_current_account", {
            "profile": {"bad-field": "selector"},
        })

    assert normalize_identity("instagram", "/real_creator/") == "real_creator"
    assert normalize_identity("instagram", "/forgot_password/") == ""
    assert normalize_identity("facebook", "https://web.facebook.com/real.profile/") == "real.profile"
    assert normalize_identity("facebook", "https://web.facebook.com/friends/") == ""
    assert normalize_identity("facebook", "https://l.facebook.com/l.php?u=https://example.com") == ""


def test_new_connection_is_flushed_before_its_audit_row(bridge_db):
    service = BrowserBridgeService()
    result = service._persist_connection(
        bridge_db, user_id=1, installation_id="fresh-installation",
        name="Fresh Chrome", extension_version="2.1.0", browser_name="chrome",
        rotate_secret=False, event="extension.auto_authorized",
    )

    assert bridge_db.get(BrowserConnection, result["connection_id"]) is not None
    audit = bridge_db.query(BrowserAuditLog).filter_by(
        connection_id=result["connection_id"], event="extension.auto_authorized"
    ).one()
    assert audit.user_id == 1
