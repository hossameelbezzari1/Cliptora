"""Comprehensive tests for the Laravel Artisan-inspired Application Console."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker


@compiles(LONGTEXT, "sqlite")
def _compile_longtext_sqlite(_element: Any, _compiler: Any, **_kw: Any) -> str:
    return "TEXT"

import app.models  # noqa: F401 - register ORM models
from app.console.Command import (
    ArgumentSpec,
    AuthRequirement,
    Command,
    CommandContext,
    CommandResult,
    ExitCode,
    SideEffect,
)
from app.console.Kernel import ConsoleKernel, create_default_kernel, create_default_registry
from app.console.Registry import CommandRegistry
from app.core.Config import PROJECT_ROOT, settings
from app.core.Database import Base
from app.core.Security import new_session, password_hash
from app.models import BrowserConnection, Credential, User
from app.core.Encryption import encrypt


@pytest.fixture()
def console_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Isolated SQLite database + storage root for end-to-end Console tests."""
    monkeypatch.setenv("CLIPTORA_STORAGE_ROOT", str(tmp_path / "storage"))
    db_path = tmp_path / "console_test.sqlite"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionFactory = sessionmaker(engine, expire_on_commit=False)

    with SessionFactory() as db:
        owner = User(
            email="owner@example.com",
            display_name="Owner",
            password_hash=password_hash.hash("secret-pass-123"),
        )
        other = User(
            email="other@example.com",
            display_name="Other User",
            password_hash=password_hash.hash("other-pass-456"),
        )
        db.add_all([owner, other])
        db.commit()
        db.refresh(owner)
        db.refresh(other)
        owner_token = new_session(db, owner)
        other_token = new_session(db, other)

        # Add a credential and a browser connection for owner
        cred = Credential(
            user_id=owner.id,
            name="My Gemini Key",
            provider="gemini",
            auth_type="api_key",
            encrypted_data=encrypt({"api_key": "SUPER-SECRET-API-KEY-9999", "allow_paid_actions": False}),
        )
        conn = BrowserConnection(
            id="conn-test-1",
            user_id=owner.id,
            name="Chrome Desktop",
            installation_id="inst-1",
            encrypted_secret="encrypted-secret-value-123",
            status="offline",
            extension_version="2.0.0",
        )
        db.add_all([cred, conn])
        db.commit()
        db.refresh(cred)

    def invoke(argv: list[str], *, stdin_text: str = "") -> tuple[int, str, str]:
        out = io.StringIO()
        err = io.StringIO()
        inp = io.StringIO(stdin_text)
        kernel = create_default_kernel(
            db_factory=SessionFactory,
            stdout=out,
            stderr=err,
            stdin=inp,
        )
        rc = kernel.run(argv)
        return rc, out.getvalue(), err.getvalue()

    yield {
        "invoke": invoke,
        "session_factory": SessionFactory,
        "owner": owner,
        "other": other,
        "owner_token": owner_token,
        "other_token": other_token,
        "cred_id": cred.id,
        "tmp_path": tmp_path,
    }
    engine.dispose()


def test_registry_validates_direct_command_classes() -> None:
    registry = CommandRegistry()
    with pytest.raises(TypeError):
        registry.register("NotAClass")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        registry.register(Command)

    class AsyncPingCommand(Command):
        name = "test:async-ping"
        description = "Async ping command"
        group = "test"
        arguments = (ArgumentSpec(name="label", default="pong", required=False),)

        async def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
            return CommandResult(data={"reply": args["label"]}, message=f"Reply: {args['label']}")

    registry.register(AsyncPingCommand)
    assert registry.resolve("test:async-ping") is AsyncPingCommand

    out = io.StringIO()
    err = io.StringIO()
    kernel = ConsoleKernel(registry, stdout=out, stderr=err)
    rc = kernel.run(["test:async-ping", "hello", "--json"])
    assert rc == ExitCode.OK
    payload = json.loads(out.getvalue())
    assert payload["ok"] is True
    assert payload["data"]["reply"] == "hello"
    assert err.getvalue() == ""


def test_discovery_and_capabilities_schemas(console_env) -> None:
    invoke = console_env["invoke"]
    rc, out, err = invoke(["capabilities", "--json"])
    assert rc == ExitCode.OK
    assert err == ""
    payload = json.loads(out)
    assert payload["ok"] is True
    names = {c["name"] for c in payload["data"]["commands"]}
    for expected in (
        "about",
        "health",
        "doctor",
        "serve",
        "config:show",
        "config:validate",
        "middleware:list",
        "migrate",
        "migrate:status",
        "migrate:rollback",
        "db:seed",
        "route:list",
        "route:export",
        "route:cache",
        "route:clear",
        "project:list",
        "project:create",
        "project:show",
        "project:update",
        "project:duplicate",
        "project:delete",
        "media:list",
        "media:import",
        "media:probe",
        "media:convert",
        "media:download",
        "media:delete",
        "timeline:show",
        "timeline:track:add",
        "timeline:clip:add",
        "timeline:clip:move",
        "timeline:clip:trim",
        "timeline:clip:split",
        "timeline:render",
        "browser:connections",
        "browser:session:list",
        "browser:session:status",
        "browser:tabs",
        "credential:list",
        "credential:test",
        "storage:list",
        "storage:usage",
        "storage:clean",
        "storage:link",
        "cache:status",
        "cache:clear",
        "cache:prune",
        "make:controller",
        "make:model",
        "make:middleware",
        "make:request",
        "make:resource",
        "make:service",
        "make:policy",
        "make:command",
        "make:node",
        "make:event",
        "make:listener",
        "make:job",
    ):
        assert expected in names, f"Missing expected command: {expected}"

    rc2, out2, _ = invoke(["command:describe", "project:create", "--json"])
    assert rc2 == ExitCode.OK
    desc = json.loads(out2)["data"]
    assert desc["name"] == "project:create"
    assert desc["auth"] == AuthRequirement.USER.value
    assert desc["side_effect"] == SideEffect.WRITE_DATABASE.value
    assert "input_schema" in desc and "name" in desc["input_schema"]["properties"]


def test_application_and_database_commands(console_env) -> None:
    invoke = console_env["invoke"]

    rc, out, _ = invoke(["about", "--json"])
    assert rc == ExitCode.OK
    assert json.loads(out)["data"]["console"]["registered_commands"] >= 50

    rc, out, _ = invoke(["health", "--json"])
    assert rc == ExitCode.OK
    assert json.loads(out)["data"]["checks"]["database"]["status"] == "ok"

    rc, out, _ = invoke(["config:validate", "--json"])
    assert rc == ExitCode.OK
    assert json.loads(out)["data"]["valid"] is True

    rc, out, _ = invoke(["config:show", "--json"])
    assert rc == ExitCode.OK
    assert "not-for-production" not in out

    rc, out, _ = invoke(["migrate:status", "--json"])
    assert rc == ExitCode.OK
    assert json.loads(out)["data"]["engine"] == "sqlalchemy"

    rc, out, _ = invoke(["migrate", "--dry-run", "--json"])
    assert rc == ExitCode.OK
    assert json.loads(out)["dry_run"] is True

    rc, out, _ = invoke(["serve", "--dry-run", "--port", "9001", "--json"])
    assert rc == ExitCode.OK
    assert json.loads(out)["data"]["port"] == 9001


def test_project_and_timeline_lifecycle_with_ownership_enforcement(console_env) -> None:
    invoke = console_env["invoke"]
    owner_tok = console_env["owner_token"]
    other_tok = console_env["other_token"]

    # Unauthenticated request must be rejected
    rc, out, _ = invoke(["project:list", "--json"])
    assert rc == ExitCode.UNAUTHORIZED

    # Create project via JSON stdin + auth token
    rc, out, _ = invoke(
        ["project:create", "--input", "-", "--auth-token", owner_tok, "--json"],
        stdin_text=json.dumps({"name": "CLI Film", "width": 1280, "height": 720, "fps": 24}),
    )
    assert rc == ExitCode.OK
    project = json.loads(out)["data"]
    project_id = project["id"]
    assert project["name"] == "CLI Film"
    assert project["width"] == 1280

    # Other user cannot view or delete owner's project (ownership policy enforced)
    rc, _, _ = invoke(["project:show", str(project_id), "--auth-token", other_tok, "--json"])
    assert rc == ExitCode.UNAUTHORIZED

    # Add track, add text clip, split clip, move clip, trim clip, add effect & animation & subtitle
    rc, out, _ = invoke(["timeline:track:add", str(project_id), "Overlay", "--type", "text", "--auth-token", owner_tok, "--json"])
    assert rc == ExitCode.OK
    track_id = json.loads(out)["data"]["track"]["client_id"]

    rc, out, _ = invoke(
        [
            "timeline:clip:add",
            str(project_id),
            track_id,
            "--name",
            "Intro Title",
            "--type",
            "text",
            "--start",
            "0",
            "--duration",
            "10",
            "--text",
            "Welcome",
            "--auth-token",
            owner_tok,
            "--json",
        ]
    )
    assert rc == ExitCode.OK
    clip_id = json.loads(out)["data"]["clip"]["client_id"]

    rc, out, _ = invoke(
        ["timeline:clip:split", str(project_id), clip_id, "--at", "4", "--auth-token", owner_tok, "--json"]
    )
    assert rc == ExitCode.OK
    split_data = json.loads(out)["data"]
    right_clip_id = split_data["right_clip_id"]

    rc, out, _ = invoke(
        ["timeline:clip:move", str(project_id), right_clip_id, "--start", "6", "--auth-token", owner_tok, "--json"]
    )
    assert rc == ExitCode.OK
    assert json.loads(out)["data"]["start"] == 6.0

    rc, out, _ = invoke(
        ["timeline:clip:trim", str(project_id), clip_id, "--duration", "3.5", "--auth-token", owner_tok, "--json"]
    )
    assert rc == ExitCode.OK
    assert json.loads(out)["data"]["duration"] == 3.5

    rc, out, _ = invoke(
        [
            "timeline:clip:effect:add",
            str(project_id),
            clip_id,
            "fade_in",
            "--params",
            '{"duration":0.5}',
            "--auth-token",
            owner_tok,
            "--json",
        ]
    )
    assert rc == ExitCode.OK

    rc, out, _ = invoke(
        [
            "timeline:clip:animation:add",
            str(project_id),
            clip_id,
            "zoom_in",
            "--duration",
            "1.0",
            "--auth-token",
            owner_tok,
            "--json",
        ]
    )
    assert rc == ExitCode.OK

    rc, out, _ = invoke(
        [
            "timeline:subtitle:add",
            str(project_id),
            "Hello world subtitle",
            "--start",
            "1",
            "--duration",
            "2",
            "--auth-token",
            owner_tok,
            "--json",
        ]
    )
    assert rc == ExitCode.OK

    # Dry-run render
    rc, out, _ = invoke(
        [
            "timeline:render",
            str(project_id),
            str(console_env["tmp_path"] / "render.mp4"),
            "--dry-run",
            "--auth-token",
            owner_tok,
            "--json",
        ]
    )
    assert rc == ExitCode.OK
    assert json.loads(out)["dry_run"] is True

    # Destructive delete without --yes must fail in non-interactive/json mode
    rc, out, _ = invoke(["project:delete", str(project_id), "--auth-token", owner_tok, "--json"])
    assert rc == ExitCode.VALIDATION_ERROR

    # With --yes it succeeds
    rc, out, _ = invoke(["project:delete", str(project_id), "--yes", "--auth-token", owner_tok, "--json"])
    assert rc == ExitCode.OK
    assert json.loads(out)["data"]["deleted"] == project_id


def test_media_import_download_and_delete(console_env) -> None:
    invoke = console_env["invoke"]
    owner_tok = console_env["owner_token"]
    tmp_path = console_env["tmp_path"]

    rc, out, _ = invoke(["project:create", "Media Project", "--auth-token", owner_tok, "--json"])
    assert rc == ExitCode.OK
    project_id = json.loads(out)["data"]["id"]

    sample_png = tmp_path / "sample.png"
    sample_png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)

    rc, out, _ = invoke(
        ["media:import", str(project_id), str(sample_png), "--auth-token", owner_tok, "--json"]
    )
    assert rc == ExitCode.OK
    media_id = json.loads(out)["data"]["id"]

    rc, out, _ = invoke(["media:list", str(project_id), "--auth-token", owner_tok, "--json"])
    assert rc == ExitCode.OK
    assert len(json.loads(out)["data"]) == 1

    export_dest = tmp_path / "exported.png"
    rc, out, _ = invoke(
        ["media:download", str(media_id), str(export_dest), "--auth-token", owner_tok, "--json"]
    )
    assert rc == ExitCode.OK
    assert export_dest.is_file()

    rc, out, _ = invoke(
        ["media:delete", str(media_id), "--yes", "--auth-token", owner_tok, "--json"]
    )
    assert rc == ExitCode.OK


def test_credentials_and_browser_never_leak_secrets(console_env) -> None:
    invoke = console_env["invoke"]
    owner_tok = console_env["owner_token"]
    other_tok = console_env["other_token"]

    rc, out, _ = invoke(["credential:list", "--auth-token", owner_tok, "--json"])
    assert rc == ExitCode.OK
    assert "SUPER-SECRET-API-KEY-9999" not in out
    items = json.loads(out)["data"]
    assert len(items) == 1
    assert items[0]["name"] == "My Gemini Key"

    # Other user cannot test owner's credential
    rc, _, _ = invoke(["credential:test", str(console_env["cred_id"]), "--auth-token", other_tok, "--json"])
    assert rc == ExitCode.NOT_FOUND

    # Browser connections listing
    rc, out, _ = invoke(["browser:connections", "--auth-token", owner_tok, "--json"])
    assert rc == ExitCode.OK
    conns = json.loads(out)["data"]
    assert len(conns) == 1
    assert conns[0]["id"] == "conn-test-1"
    assert "encrypted-secret-value-123" not in out

    rc, out, _ = invoke(["browser:session:status", "conn-test-1", "--auth-token", owner_tok, "--json"])
    assert rc == ExitCode.OK
    assert json.loads(out)["data"]["connection"]["status"] == "offline"


def test_storage_cache_and_make_dry_run(console_env) -> None:
    invoke = console_env["invoke"]

    rc, out, _ = invoke(["storage:link", "--json"])
    assert rc == ExitCode.OK

    rc, out, _ = invoke(["storage:list", "--json"])
    assert rc == ExitCode.OK
    assert len(json.loads(out)["data"]) >= 8

    rc, out, _ = invoke(["storage:clean", "--disk", "temp", "--dry-run", "--json"])
    assert rc == ExitCode.OK
    assert json.loads(out)["dry_run"] is True

    rc, out, _ = invoke(["cache:status", "--json"])
    assert rc == ExitCode.OK

    rc, out, _ = invoke(["cache:prune", "--dry-run", "--json"])
    assert rc == ExitCode.OK
    assert json.loads(out)["dry_run"] is True

    for make_cmd, cls_name in (
        ("make:controller", "Demo"),
        ("make:model", "DemoItem"),
        ("make:middleware", "Demo"),
        ("make:request", "Demo"),
        ("make:resource", "Demo"),
        ("make:service", "Demo"),
        ("make:policy", "Demo"),
        ("make:command", "Demo"),
        ("make:node", "Demo"),
        ("make:event", "Demo"),
        ("make:listener", "Demo"),
        ("make:job", "Demo"),
    ):
        rc, out, _ = invoke([make_cmd, cls_name, "--dry-run", "--json"])
        assert rc == ExitCode.OK, f"{make_cmd} failed: {out}"
        assert json.loads(out)["dry_run"] is True


def test_root_console_script_invocation() -> None:
    proc = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "console"), "about", "--json"],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    assert payload["command"] == "about"
