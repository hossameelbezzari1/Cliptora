"""Comprehensive tests for the Dedicated Workflow Management Console (`python workflow`)."""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401 - register ORM models
from app.console.Command import ExitCode
from app.console.WorkflowKernel import create_workflow_kernel
from app.core.Config import PROJECT_ROOT
from app.core.Database import Base
from app.core.Encryption import encrypt
from app.core.Security import new_session, password_hash
from app.models import Credential, Project, User, WorkflowRun
from app.workflows.WorkflowFacade import ExecutionOptions, Workflow
from app.workflows.engine.Catalog import NODE_TYPES
from app.workflows.storage.WorkflowArtifactStore import WorkflowNodeArtifact


@compiles(LONGTEXT, "sqlite")
def _compile_longtext_sqlite(_element: Any, _compiler: Any, **_kw: Any) -> str:
    return "TEXT"


@pytest.fixture()
def wf_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CLIPTORA_STORAGE_ROOT", str(tmp_path / "storage"))
    db_path = tmp_path / "workflow_console_test.sqlite"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionFactory = sessionmaker(engine, expire_on_commit=False)

    with SessionFactory() as db:
        owner = User(
            email="wf-owner@example.com",
            display_name="WF Owner",
            password_hash=password_hash.hash("secret-pass-123"),
        )
        other = User(
            email="wf-other@example.com",
            display_name="WF Other",
            password_hash=password_hash.hash("other-pass-456"),
        )
        db.add_all([owner, other])
        db.commit()
        db.refresh(owner)
        db.refresh(other)

        project = Project(owner_id=owner.id, name="Workflow Studio", width=1920, height=1080, fps=30)
        db.add(project)
        db.commit()
        db.refresh(project)

        cred = Credential(
            user_id=owner.id,
            name="OpenAI Prod",
            provider="openai",
            auth_type="api_key",
            encrypted_data=encrypt({"api_key": "sk-super-secret-value-123456", "allow_paid_actions": False}),
        )
        db.add(cred)
        db.commit()
        db.refresh(cred)

        owner_token = new_session(db, owner)
        other_token = new_session(db, other)

    def invoke(argv: list[str], *, stdin_text: str = "") -> tuple[int, str, str]:
        out = io.StringIO()
        err = io.StringIO()
        inp = io.StringIO(stdin_text)
        kernel = create_workflow_kernel(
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
        "project": project,
        "cred": cred,
        "owner_token": owner_token,
        "other_token": other_token,
        "tmp_path": tmp_path,
    }
    engine.dispose()


def test_automatic_node_discovery_and_schemas(wf_env) -> None:
    invoke = wf_env["invoke"]

    rc, out, err = invoke(["node:list", "--json"])
    assert rc == ExitCode.OK
    assert err == ""
    nodes = json.loads(out)["data"]
    discovered_types = {n["type"] for n in nodes}
    assert discovered_types == set(NODE_TYPES.keys())
    assert len(discovered_types) >= 40

    # Verify major families are automatically discovered
    prefixes = {t.split(".", 1)[0] for t in discovered_types}
    for family in ("ai", "audio", "browser", "core", "media", "timeline"):
        assert family in prefixes, f"Expected family '{family}' in discovered nodes"

    rc, out, _ = invoke(["node:list", "--category=ai", "--json"])
    assert rc == ExitCode.OK
    ai_nodes = json.loads(out)["data"]
    assert any(n["type"] == "ai.gemini" for n in ai_nodes)

    rc, out, _ = invoke(["node:search", "transcribe", "--json"])
    assert rc == ExitCode.OK
    assert any("transcribe" in n["type"] for n in json.loads(out)["data"])

    rc, out, _ = invoke(["node:schema", "core.manual_trigger", "--json"])
    assert rc == ExitCode.OK
    schema = json.loads(out)["data"]
    assert schema["type"] == "core.manual_trigger"
    assert "parameters_schema" in schema
    assert "output_types" in schema

    for sub in ("node:show", "node:inputs", "node:outputs", "node:settings"):
        rc, out, _ = invoke([sub, "core.manual_trigger", "--json"])
        assert rc == ExitCode.OK


def test_direct_standalone_node_execution(wf_env) -> None:
    invoke = wf_env["invoke"]
    rc, out, err = invoke(["node:execute", "core.manual_trigger", "--json"])
    assert rc == ExitCode.OK
    assert err == ""
    payload = json.loads(out)
    assert payload["ok"] is True

    # Dry-run standalone execution
    rc, out, _ = invoke(["node:execute", "core.manual_trigger", "--dry-run", "--json"])
    assert rc == ExitCode.OK
    assert json.loads(out)["dry_run"] is True


def test_headless_workflow_builder_versioning_and_import_export(wf_env) -> None:
    invoke = wf_env["invoke"]
    tok = wf_env["owner_token"]
    other_tok = wf_env["other_token"]
    project_id = wf_env["project"].id
    tmp_path = wf_env["tmp_path"]

    # Create workflow
    rc, out, _ = invoke(["create", str(project_id), "CLI Pipeline", "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK, out
    wf_id = json.loads(out)["data"]["id"]

    # Other user cannot inspect or modify it
    rc, _, _ = invoke(["show", str(wf_id), "--auth-token", other_tok, "--json"])
    assert rc in (ExitCode.UNAUTHORIZED, ExitCode.NOT_FOUND)

    # Add two nodes, connect, configure, move, pin, condition, rename, duplicate
    rc, out, _ = invoke(["node:add", str(wf_id), "start", "core.manual_trigger", "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK

    rc, out, _ = invoke(
        [
            "node:add",
            str(wf_id),
            "step1",
            "core.workflow_result",
            "--after",
            "start",
            "--x",
            "240",
            "--y",
            "120",
            "--auth-token",
            tok,
            "--json",
        ]
    )
    assert rc == ExitCode.OK

    rc, out, _ = invoke(["node:move", str(wf_id), "step1", "--x", "320", "--y", "160", "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK

    rc, out, _ = invoke(["node:condition", str(wf_id), "step1", "always", "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK

    rc, out, _ = invoke(["node:pin", str(wf_id), "start", "--data", '{"text":"hello"}', "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK

    rc, out, _ = invoke(["node:unpin", str(wf_id), "start", "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK

    rc, out, _ = invoke(["node:rename", str(wf_id), "step1", "final_out", "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK

    rc, out, _ = invoke(["node:disable", str(wf_id), "final_out", "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK

    rc, out, _ = invoke(["node:enable", str(wf_id), "final_out", "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK

    # Validate & inspect & graph & dependencies
    rc, out, _ = invoke(["validate", str(wf_id), "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK
    assert json.loads(out)["data"]["valid"] is True

    rc, out, _ = invoke(["graph", str(wf_id), "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK
    assert len(json.loads(out)["data"]["edges"]) == 1

    # Export -> Validate file -> Import dry-run -> Diff
    export_file = tmp_path / "exported_wf.json"
    rc, out, _ = invoke(["export", str(wf_id), "--file", str(export_file), "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK
    assert export_file.is_file()

    rc, out, _ = invoke(["validate", str(export_file), "--json"])
    assert rc == ExitCode.OK
    assert json.loads(out)["data"]["valid"] is True

    rc, out, _ = invoke(["import", str(export_file), "--project", str(project_id), "--dry-run", "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK
    assert json.loads(out)["dry_run"] is True

    rc, out, _ = invoke(["diff", str(export_file), str(export_file), "--json"])
    assert rc == ExitCode.OK
    assert json.loads(out)["data"]["identical"] is True

    # Version history & compare & restore
    rc, out, _ = invoke(["version:list", str(wf_id), "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK
    versions = json.loads(out)["data"]
    assert len(versions) >= 3

    rc, out, _ = invoke(["version:compare", str(wf_id), "1", str(versions[0]["version"]), "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK

    rc, out, _ = invoke(["version:restore", str(wf_id), "2", "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK

    # OOP Workflow facade dry-run
    with wf_env["session_factory"]() as db:
        wf = Workflow.find(wf_id, db=db, user=wf_env["owner"])
        plan = wf.run(options=ExecutionOptions(use_cache=True, debug=True, dry_run=True))
        assert plan["dry_run"] is True
        assert plan["workflow_id"] == wf_id


def test_run_io_artifacts_forms_scheduler_and_credentials_security(wf_env) -> None:
    invoke = wf_env["invoke"]
    tok = wf_env["owner_token"]
    project_id = wf_env["project"].id
    tmp_path = wf_env["tmp_path"]

    # Create workflow with FormTrigger + ScheduleTrigger
    nodes = [
        {
            "id": "form",
            "type": "core.form_trigger",
            "depends_on": [],
            "when": "always",
            "retry_limit": 1,
            "cache": True,
            "settings": {
                "title": "Submit Job",
                "fields": [{"name": "topic", "label": "Topic", "type": "text", "required": True}],
            },
        },
        {
            "id": "sched",
            "type": "core.schedule_trigger",
            "depends_on": [],
            "when": "always",
            "retry_limit": 1,
            "cache": True,
            "settings": {
                "enabled": True,
                "timezone": "UTC",
                "rule": {"interval": [{"field": "minutes", "minutesInterval": 15}]},
            },
        },
    ]
    rc, out, _ = invoke(
        ["create", str(project_id), "Trigger Suite", "--nodes", json.dumps(nodes), "--auth-token", tok, "--json"]
    )
    assert rc == ExitCode.OK, out
    wf_id = json.loads(out)["data"]["id"]

    # Form schema & validation
    rc, out, _ = invoke(["form:schema", str(wf_id), "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK
    assert len(json.loads(out)["data"]["fields"]) == 1

    rc, out, _ = invoke(["form:validate", str(wf_id), "--values", '{"topic":"AI"}', "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK
    assert json.loads(out)["data"]["valid"] is True

    # Trigger & Schedule commands
    rc, out, _ = invoke(["trigger:list", "--workflow", str(wf_id), "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK
    assert len(json.loads(out)["data"]) == 2

    rc, out, _ = invoke(["schedule:next", str(wf_id), "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK

    rc, out, _ = invoke(["scheduler:diagnose", "--json"])
    assert rc == ExitCode.OK

    # Seed a completed run + artifact to test node:input --resolved, node:output --save, and artifact:verify
    with wf_env["session_factory"]() as db:
        run_nodes = [
            {"id": "n1", "type": "core.manual_trigger", "depends_on": [], "settings": {"api_key": "never-show"}},
            {"id": "n2", "type": "core.workflow_result", "depends_on": ["n1"], "settings": {"input_path": "n1.text"}},
        ]
        results = {"n1": {"text": "hello-expression", "token": "secret-tok"}, "n2": {"result": "hello-expression"}}
        run = WorkflowRun(
            user_id=wf_env["owner"].id,
            project_id=project_id,
            workflow_id=wf_id,
            workflow_json=json.dumps(run_nodes),
            state="completed",
            progress=100,
            results_json=json.dumps(results),
        )
        db.add(run)
        db.commit()
        db.refresh(run)

        payload_str = json.dumps(results["n2"], ensure_ascii=False)
        art = WorkflowNodeArtifact(
            run_id=run.id,
            user_id=wf_env["owner"].id,
            project_id=project_id,
            workflow_id=wf_id,
            node_id="n2",
            node_type="core.workflow_result",
            payload_json=payload_str,
            payload_sha256=hashlib.sha256(payload_str.encode("utf-8")).hexdigest(),
        )
        db.add(art)
        db.commit()
        db.refresh(art)
        run_id = run.id
        art_id = art.id

    # Expression resolution + secret redaction
    rc, out, _ = invoke(["node:input", str(run_id), "n2", "--resolved", "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK
    assert "secret-tok" not in out
    assert json.loads(out)["data"]["resolved_settings"]["__resolved_input_path"] == "hello-expression"

    saved_out = tmp_path / "node_out.json"
    rc, out, _ = invoke(["node:output", str(run_id), "n2", "--save", str(saved_out), "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK
    assert saved_out.is_file()

    # Artifact verify & usage
    rc, out, _ = invoke(["artifact:verify", str(art_id), "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK
    assert json.loads(out)["data"]["verified"] is True

    # Credentials never leak secrets
    rc, out, _ = invoke(["credential:list", "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK
    assert "sk-super-secret-value-123456" not in out

    rc, out, _ = invoke(["credential:providers", "--json"])
    assert rc == ExitCode.OK

    rc, out, _ = invoke(["model:list", "--json"])
    assert rc == ExitCode.OK

    rc, out, _ = invoke(["agent:list", "--json"])
    assert rc == ExitCode.OK

    rc, out, _ = invoke(["doctor", "--json"])
    assert rc == ExitCode.OK
    assert json.loads(out)["data"]["healthy"] is True

    rc, out, _ = invoke(["stats", "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK


def test_root_workflow_script_invocation() -> None:
    proc = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "workflow"), "health", "--json"],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["ok"] is True
    assert payload["data"]["registered_nodes"] >= 40
