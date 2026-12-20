"""Authorized workflow controls exposed to AI Agent tool connections."""
from __future__ import annotations

import json
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from sqlalchemy import select

from app.core.Database import SessionLocal
from app.models import WorkflowRun
from app.services.telegram.BotClient import BotClient
from app.services.telegram.FileManager import FileManager
from app.services.telegram.WorkflowSnapshot import render_workflow_snapshot
from app.services.WorkflowService import project_dir
from app.workflows.storage.MediaStorage import run_media_dir
from app.workflows.utils.Credentials import _owner, bind_for_node


READ_TOOLS = {"get_progress", "get_screenshot", "get_result"}
CONSEQUENTIAL_TOOLS = {"cancel_execution", "retry_failed_node", "send_video"}


class _WorkerTasks:
    def add_task(self, function, *args, **kwargs):
        threading.Thread(
            target=function, args=args, kwargs=kwargs,
            name="cliptora-agent-tool", daemon=True,
        ).start()


def _integer(value: Any, name: str) -> int | None:
    if value is None or value == "":
        return None
    if type(value) is int and value > 0:
        return value
    if isinstance(value, str) and value.isdecimal() and int(value) > 0:
        return int(value)
    raise ValueError(f"{name} must be a positive integer")


class AgentWorkflowTools:
    @staticmethod
    def _authorize(db, cfg: dict, chat_id: int, tool: str) -> int:
        owner_id = _owner.get()
        if type(owner_id) is not int or owner_id < 1:
            raise ValueError("Agent tool execution requires a workflow owner")
        allowed = cfg.get("allowed_chat_ids") or []
        if chat_id not in allowed:
            raise PermissionError("Telegram chat is not authorized for agent tools")
        credential_id = cfg.get("credential_id")
        if type(credential_id) is not int or credential_id < 1:
            raise ValueError("Agent tools require a Telegram credential")

        # The trigger's explicit private-chat allowlist is the primary
        # authorization boundary for workflow-scoped tools.  Bot-profile
        # permissions, when used by the global Telegram manager, remain an
        # additional boundary there and are not duplicated in this node.
        return owner_id

    @staticmethod
    def _run(db, owner_id: int, args: dict, current_run_id: int | None) -> WorkflowRun:
        requested = _integer(args.get("run_id"), "run_id")
        statement = select(WorkflowRun).where(WorkflowRun.user_id == owner_id)
        if requested is not None:
            statement = statement.where(WorkflowRun.id == requested)
        elif current_run_id is not None:
            statement = statement.where(WorkflowRun.id != current_run_id)
        row = db.scalar(statement.order_by(WorkflowRun.id.desc()).limit(1))
        if row is None:
            raise ValueError("No authorized workflow execution was found")
        return row

    @staticmethod
    def _client(tool_node: dict):
        return bind_for_node(tool_node)

    @classmethod
    def execute(
        cls, tool: str, arguments: dict[str, Any], *, cfg: dict[str, Any],
        chat_id: int, workdir: Path, confirmed: bool,
    ) -> dict[str, Any]:
        enabled = cfg.get("enabled") or []
        if tool not in enabled:
            raise PermissionError(f"Agent tool is disabled: {tool}")
        if tool in CONSEQUENTIAL_TOOLS and cfg.get("confirmation_required") is True and not confirmed:
            return {"ok": False, "confirmation_required": True, "tool": tool}
        current_run_id = int(workdir.name) if workdir.name.isdecimal() else None
        tool_node = {"type": "ai.agent_tools", "settings": {
            "credential_id": cfg.get("credential_id")
        }}

        with SessionLocal() as db:
            owner_id = cls._authorize(db, cfg, chat_id, tool)

            if tool == "reply_message":
                text = str(arguments.get("text") or "").strip()[:3900]
                if not text:
                    raise ValueError("reply_message requires text")
                with cls._client(tool_node):
                    BotClient.from_credentials().call("sendMessage", {"chat_id": chat_id, "text": text})
                return {"ok": True, "delivered": True}

            run = cls._run(db, owner_id, arguments, current_run_id)
            if tool == "get_progress":
                return {
                    "ok": True, "run_id": run.id, "workflow_id": run.workflow_id,
                    "state": run.state, "progress": run.progress,
                    "current_node": run.current_node, "error": str(run.error or "")[:500],
                }
            if tool == "get_result":
                return {
                    "ok": True, "run_id": run.id, "workflow_id": run.workflow_id,
                    "state": run.state, "progress": run.progress,
                    "error": str(run.error or "")[:500],
                    "completed": run.state == "completed",
                }
            if tool == "cancel_execution":
                if run.state in {"queued", "waiting_input"}:
                    run.state = "cancelled"
                elif run.state == "running":
                    run.state = "cancelling"
                else:
                    return {"ok": True, "run_id": run.id, "state": run.state, "changed": False}
                db.commit()
                return {"ok": True, "run_id": run.id, "state": run.state, "changed": True}

            workspace = project_dir(run.user_id, run.project_id) / "runs" / str(run.id)
            if tool == "get_screenshot":
                from app.services.WorkflowBrowserPreview import scan_browser_frames
                frames = scan_browser_frames(workspace)
                target = frames[-1][1] if frames else render_workflow_snapshot(
                    run, workspace / "telegram-workflow-state.png"
                )
                with cls._client(tool_node):
                    FileManager(BotClient.from_credentials(), workspace).send(
                        "sendPhoto", "photo", "local_file", target,
                        {"chat_id": chat_id, "caption": f"Run #{run.id} · {run.state} · {run.progress}%"},
                    )
                return {"ok": True, "delivered": True, "run_id": run.id}

            if tool == "send_video":
                target = run_media_dir(workspace) / "videos" / "final.mp4"
                if not target.is_file():
                    target = workspace / "final.mp4"
                if not target.is_file():
                    raise ValueError("Rendered workflow video is not available")
                with cls._client(tool_node):
                    FileManager(BotClient.from_credentials(), workspace).send(
                        "sendVideo", "video", "local_file", target,
                        {"chat_id": chat_id, "caption": f"CLIPTORA result · Run #{run.id}"},
                    )
                return {"ok": True, "delivered": True, "run_id": run.id}

            if tool == "retry_failed_node":
                if run.state not in {"failed", "cancelled"}:
                    raise ValueError("Only a failed or cancelled execution can be retried")
                node_id = str(arguments.get("node_id") or run.current_node or "").strip()
                if not node_id:
                    raise ValueError("retry_failed_node requires node_id")
                from app.http.requests.WorkflowRequest import StartRun
                from app.services.WorkflowExecutionService import WorkflowExecutionService
                result = WorkflowExecutionService().start_run(
                    project_id=run.project_id,
                    body=StartRun(
                        workflow_id=run.workflow_id, source_id=run.source_id,
                        execution_mode="from_node", resume_run_id=run.id,
                        target_node_id=node_id,
                    ),
                    background=_WorkerTasks(), db=db,
                    user=SimpleNamespace(id=owner_id),
                )
                return {"ok": True, "run_id": result["id"], "retried_node": node_id}

        raise ValueError(f"Unsupported agent tool: {tool}")
