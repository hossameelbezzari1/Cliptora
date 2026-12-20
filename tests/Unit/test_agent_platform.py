"""Comprehensive tests for the Phase 3 Agent-Native Control Platform."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import create_engine
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.console.Audit import ConsoleAuditLogger
from app.console.Command import ExitCode
from app.console.Events import (
    ErrorCategory,
    RunProgressObserver,
    TerminalProgressRenderer,
    classify_error,
)
from app.console.Kernel import create_default_kernel, create_default_registry
from app.console.McpServer import McpServerAdapter
from app.console.WorkflowKernel import create_workflow_kernel, create_workflow_registry
from app.core.Database import Base
from app.core.Security import new_session, password_hash
from app.models import Project, User, WorkflowRun
from app.workflows.storage.WorkflowArtifactStore import WorkflowNodeArtifact


@compiles(LONGTEXT, "sqlite")
def _compile_longtext_sqlite(_element: Any, _compiler: Any, **_kw: Any) -> str:
    return "TEXT"


@pytest.fixture()
def agent_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CLIPTORA_STORAGE_ROOT", str(tmp_path / "storage"))
    db_path = tmp_path / "agent_platform_test.sqlite"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionFactory = sessionmaker(engine, expire_on_commit=False)
    audit_path = tmp_path / "audit.jsonl"
    audit_logger = ConsoleAuditLogger(log_path=audit_path)

    with SessionFactory() as db:
        owner = User(
            email="agent-owner@example.com",
            display_name="Agent Owner",
            password_hash=password_hash.hash("secret-pass-123"),
        )
        other = User(
            email="agent-other@example.com",
            display_name="Other Agent",
            password_hash=password_hash.hash("other-pass-456"),
        )
        db.add_all([owner, other])
        db.commit()
        db.refresh(owner)
        db.refresh(other)
        project = Project(owner_id=owner.id, name="Agent Studio", width=1920, height=1080, fps=30)
        db.add(project)
        db.commit()
        db.refresh(project)
        owner_token = new_session(db, owner)
        other_token = new_session(db, other)

    def invoke_app(argv: list[str], *, stdin_text: str = "") -> tuple[int, str, str]:
        out, err, inp = io.StringIO(), io.StringIO(), io.StringIO(stdin_text)
        kernel = create_default_kernel(
            db_factory=SessionFactory,
            stdout=out,
            stderr=err,
            stdin=inp,
            audit_logger=audit_logger,
        )
        return kernel.run(argv), out.getvalue(), err.getvalue()

    def invoke_wf(argv: list[str], *, stdin_text: str = "") -> tuple[int, str, str]:
        out, err, inp = io.StringIO(), io.StringIO(), io.StringIO(stdin_text)
        kernel = create_workflow_kernel(
            db_factory=SessionFactory,
            stdout=out,
            stderr=err,
            stdin=inp,
            audit_logger=audit_logger,
        )
        return kernel.run(argv), out.getvalue(), err.getvalue()

    yield {
        "invoke_app": invoke_app,
        "invoke_wf": invoke_wf,
        "session_factory": SessionFactory,
        "owner": owner,
        "other": other,
        "project": project,
        "owner_token": owner_token,
        "other_token": other_token,
        "audit_path": audit_path,
        "audit_logger": audit_logger,
        "tmp_path": tmp_path,
    }
    engine.dispose()


def test_structured_error_classification_and_progress_observer() -> None:
    rate_err = classify_error("HTTP 429 rate limit exceeded", status_code=429, run_id=65, node_id="gemini", attempt=2)
    assert rate_err.type == ErrorCategory.RATE_LIMIT
    assert rate_err.retryable is True
    assert rate_err.status_code == 429
    assert rate_err.attempt == 2

    auth_err = classify_error("Forbidden", code="forbidden", status_code=403)
    assert auth_err.type == ErrorCategory.AUTHORIZATION_FAILURE
    assert auth_err.retryable is False

    timeout_err = classify_error("Request timed out after 30s")
    assert timeout_err.type == ErrorCategory.TIMEOUT
    assert timeout_err.retryable is True

    # Progress observer: determinate, indeterminate (percent=None), retrying, completed, skipped
    obs = RunProgressObserver(run_id=42, workflow_id=15)
    ev1 = obs.observe(
        run_state="running",
        global_progress=35,
        current_node="transcribe",
        results_summary={
            "extract": {"state": "completed", "progress": 100, "elapsed_seconds": 2.1},
            "transcribe": {
                "state": "running",
                "stage": "transcribing",
                "progress": 67.4,
                "processed_seconds": 299.24,
                "total_seconds": 443.99,
                "unit": "seconds",
                "eta_seconds": 65,
            },
            "ai_step": {"state": "running", "stage": "inferring", "progress": None},
            "optional": {"state": "skipped", "message": "condition false"},
        },
    )
    event_names = [e.event for e in ev1]
    assert "run.started" in event_names
    assert "run.progress" in event_names
    assert "node.completed" in event_names
    assert "node.started" in event_names
    assert "node.progress" in event_names
    assert "node.skipped" in event_names

    # Verify indeterminate progress preserves percent=None (never fabricated!)
    ai_prog = next(e for e in ev1 if e.event == "node.progress" and getattr(e, "node_id", "") == "ai_step")
    assert ai_prog.to_dict()["percent"] is None

    # Terminal progress renderer handles determinate, indeterminate, waiting, failed, skipped
    rendered = TerminalProgressRenderer.format_snapshot(
        workflow_label="Workflow #15",
        run_id=42,
        run_state="running",
        global_progress=63,
        nodes=[{"id": "extract"}, {"id": "transcribe"}, {"id": "ai_step"}, {"id": "render"}],
        results_summary={
            "extract": {"state": "completed", "progress": 100},
            "transcribe": {"state": "running", "stage": "transcribing", "progress": 72, "eta_seconds": 14},
            "ai_step": {"state": "running", "stage": "inferring", "progress": None},
        },
        elapsed_seconds=12.4,
    )
    assert "Global progress: 63%" in rendered
    assert "[####################] 100%" in rendered
    assert "72%" in rendered
    assert "indeterminate" in rendered
    assert "Waiting" in rendered


def test_ndjson_events_and_full_io_inspectors(agent_env) -> None:
    invoke_wf = agent_env["invoke_wf"]
    tok = agent_env["owner_token"]
    project_id = agent_env["project"].id

    # Standalone node execution with --events=ndjson emits pure NDJSON lines on stdout
    rc, out, _ = invoke_wf(["node:execute", "core.manual_trigger", "--events=ndjson"])
    assert rc == ExitCode.OK
    lines = [line for line in out.strip().splitlines() if line.strip()]
    assert len(lines) >= 1
    parsed_events = [json.loads(line) for line in lines]
    assert all("event" in ev for ev in parsed_events)

    # Seed a run with large list output + nested object + secret key
    with agent_env["session_factory"]() as db:
        nodes = [
            {"id": "n1", "type": "core.manual_trigger", "depends_on": [], "settings": {"api_key": "top-secret"}},
            {"id": "n2", "type": "core.workflow_result", "depends_on": ["n1"], "settings": {"input_path": "n1.label"}},
        ]
        big_items = [{"index": i, "text": f"item-{i}"} for i in range(50)]
        results = {
            "n1": {"label": "from-upstream", "access_token": "leak-me-not"},
            "n2": {"items": big_items, "summary": {"count": 50, "secret": "hidden"}},
        }
        run = WorkflowRun(
            user_id=agent_env["owner"].id,
            project_id=project_id,
            workflow_id=99,
            workflow_json=json.dumps(nodes),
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
            user_id=agent_env["owner"].id,
            project_id=project_id,
            workflow_id=99,
            node_id="n2",
            node_type="core.workflow_result",
            payload_json=payload_str,
            payload_sha256=hashlib.sha256(payload_str.encode("utf-8")).hexdigest(),
        )
        db.add(art)
        db.commit()
        run_id = run.id

    # Full Input Inspector with --resolved and --path
    rc, out, _ = invoke_wf(["node:input", str(run_id), "n2", "--resolved", "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK
    assert "leak-me-not" not in out
    data = json.loads(out)["data"]
    assert data["resolved_settings"]["__resolved_input_path"] == "from-upstream"
    assert "input_schema" in data

    # Full Output Inspector with --port, --offset, --limit pagination
    rc, out, _ = invoke_wf(
        ["node:output", str(run_id), "n2", "--port=items", "--offset=5", "--limit=3", "--auth-token", tok, "--json"]
    )
    assert rc == ExitCode.OK
    out_data = json.loads(out)["data"]
    assert len(out_data["output"]) == 3
    assert out_data["output"][0]["index"] == 5
    assert out_data["metadata"]["pagination"]["total"] == 50
    assert out_data["metadata"]["truncated"] is True

    # Byte-bounded output truncation protection
    rc, out, _ = invoke_wf(
        ["node:output", str(run_id), "n2", "--max-bytes=120", "--auth-token", tok, "--json"]
    )
    assert rc == ExitCode.OK
    assert json.loads(out)["data"]["metadata"]["truncated"] is True
    assert "hidden" not in out

    # Watch completed run in NDJSON mode
    rc, out, _ = invoke_wf(["run:watch", str(run_id), "--events=ndjson", "--auth-token", tok])
    assert rc == ExitCode.OK
    watch_events = [json.loads(line)["event"] for line in out.strip().splitlines() if line.strip()]
    assert "run.completed" in watch_events


def test_queued_run_vs_completed_and_explicit_cancel_and_audit(agent_env) -> None:
    invoke_wf = agent_env["invoke_wf"]
    tok = agent_env["owner_token"]
    project_id = agent_env["project"].id

    nodes = [{"id": "start", "type": "core.manual_trigger", "depends_on": [], "when": "always", "settings": {}}]
    rc, out, _ = invoke_wf(
        ["create", str(project_id), "Queue Test WF", "--nodes", json.dumps(nodes), "--auth-token", tok, "--json"]
    )
    assert rc == ExitCode.OK
    wf_id = json.loads(out)["data"]["id"]

    # Queue run without blocking — must report state='queued' and queued=True
    rc, out, _ = invoke_wf(["run", str(wf_id), "--queue", "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK
    run_data = json.loads(out)["data"]
    assert run_data["state"] == "queued"
    assert run_data["queued"] is True
    run_id = run_data["id"]

    # Explicit cancellation transitions queued -> cancelling
    rc, out, _ = invoke_wf(["run:cancel", str(run_id), "--auth-token", tok, "--json"])
    assert rc == ExitCode.OK
    assert json.loads(out)["data"]["cancelled"] is True

    # Audit trail recorded mutating commands without leaking auth tokens
    audit_text = agent_env["audit_path"].read_text(encoding="utf-8")
    assert tok not in audit_text
    records = [json.loads(line) for line in audit_text.strip().splitlines()]
    assert any(r["command"] == "create" and r["actor_email"] == "agent-owner@example.com" for r in records)
    assert any(r["command"] == "run:cancel" for r in records)


def test_mcp_server_adapter_end_to_end(agent_env) -> None:
    adapter = McpServerAdapter(
        create_default_registry(),
        server_name="test-console-mcp",
        db_factory=agent_env["session_factory"],
        auth_token=agent_env["owner_token"],
        audit_logger=agent_env["audit_logger"],
    )

    init_resp = adapter.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init_resp is not None
    assert init_resp["result"]["serverInfo"]["name"] == "test-console-mcp"

    tools_resp = adapter.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    tools = tools_resp["result"]["tools"]
    tool_names = {t["name"] for t in tools}
    assert "project__create" in tool_names
    assert "project__list" in tool_names
    assert "mcp__serve" not in tool_names
    assert "serve" not in tool_names

    # Call project__create through MCP (delegates to ConsoleKernel -> ProjectsService)
    call_resp = adapter.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "project__create", "arguments": {"name": "MCP Created Project"}},
        }
    )
    assert call_resp["result"]["isError"] is False
    created = json.loads(call_resp["result"]["content"][0]["text"])
    assert created["ok"] is True
    assert created["data"]["name"] == "MCP Created Project"
    proj_id = created["data"]["id"]

    # Destructive delete without confirm=True must fail safely
    del_reject = adapter.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "project__delete", "arguments": {"project_id": proj_id}},
        }
    )
    assert del_reject["result"]["isError"] is True

    # With dry_run=True it succeeds without deleting
    del_dry = adapter.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {"name": "project__delete", "arguments": {"project_id": proj_id, "dry_run": True}},
        }
    )
    assert del_dry["result"]["isError"] is False

    # Workflow MCP adapter also works cleanly
    wf_adapter = McpServerAdapter(
        create_workflow_registry(),
        server_name="test-workflow-mcp",
        db_factory=agent_env["session_factory"],
        auth_token=agent_env["owner_token"],
        audit_logger=agent_env["audit_logger"],
    )
    wf_tools = {t["name"] for t in wf_adapter.list_tools()}
    assert "node__list" in wf_tools
    assert "node__schema" in wf_tools
    assert "mcp__serve" not in wf_tools
