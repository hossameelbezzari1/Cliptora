"""Direct Node Execution and Input/Output Inspection commands.

Uses the existing Workflow Engine (`run_graph`, `executor`, `InputResolver`),
`WorkflowNodeArtifact`, and `WorkflowFacade` while enforcing authorization and
redacting credential secrets.
"""

from __future__ import annotations

import json
import tempfile
from copy import deepcopy
from pathlib import Path
from typing import Any

from sqlalchemy import select

from app.console.Command import (
    ArgumentSpec,
    AuthRequirement,
    Command,
    CommandContext,
    CommandResult,
    ConsoleError,
    ExitCode,
    OptionSpec,
    SideEffect,
)
from app.models import WorkflowRun
from app.policies.Gate import Gate
from app.workflows.WorkflowFacade import ExecutionOptions, Workflow
from app.workflows.engine.Catalog import NODE_TYPES
from app.workflows.engine.Engine import run_graph
from app.workflows.engine.InputResolver import resolve_input_path
from app.workflows.engine.Validation import validate_workflow
from app.workflows.storage.WorkflowArtifactStore import WorkflowNodeArtifact

_SECRET_KEYS = {
    "api_key",
    "apiKey",
    "api_token",
    "secret",
    "client_secret",
    "password",
    "access_token",
    "refresh_token",
    "bot_token",
}


def _sanitize(obj: Any) -> Any:
    if isinstance(obj, dict):
        cleaned: dict[str, Any] = {}
        for k, v in obj.items():
            if str(k).lower() in _SECRET_KEYS or any(s in str(k).lower() for s in ("secret", "password", "token", "api_key")):
                cleaned[k] = "********"
            else:
                cleaned[k] = _sanitize(v)
        return cleaned
    if isinstance(obj, list):
        return [_sanitize(item) for item in obj]
    return obj


def _select_path(data: Any, path: str) -> Any:
    if not path:
        return data
    current = data
    for part in path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
            current = current[int(part)]
        else:
            raise ConsoleError(f"Path '{path}' not found in data.", code="not_found", exit_code=ExitCode.NOT_FOUND)
    return current


def _load_json_or_file(raw: str | dict[str, Any] | None) -> dict[str, Any]:
    if not raw:
        return {}
    if isinstance(raw, dict):
        return raw
    text = str(raw).strip()
    if not text:
        return {}
    candidate = Path(text)
    if candidate.is_file():
        parsed = json.loads(candidate.read_text(encoding="utf-8"))
    else:
        parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise ConsoleError("Expected a JSON object.", code="validation_error", exit_code=ExitCode.VALIDATION_ERROR)
    return parsed


def _owned_run(db: Any, user: Any, run_id: int) -> WorkflowRun:
    row = db.get(WorkflowRun, run_id)
    if row is None:
        raise ConsoleError(f"Workflow run #{run_id} not found.", code="not_found", exit_code=ExitCode.NOT_FOUND)
    Gate.authorize(user, "view", row)
    return row


class NodeExecuteCommand(Command):
    name = "node:execute"
    description = "Execute a registered node standalone or within a workflow/run context through the Workflow Engine"
    group = "execution"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.WRITE_EXTERNAL
    arguments = (
        ArgumentSpec(name="target", description="Node type ID (standalone) OR Workflow ID", required=True),
        ArgumentSpec(name="node_id", description="Node ID when executing inside a workflow", required=False, default=""),
    )
    options = (
        OptionSpec(name="settings", description="JSON object or path to settings.json", default=""),
        OptionSpec(name="input", description="JSON object or path to input.json (upstream outputs)", default=""),
        OptionSpec(name="run", description="Optional existing run ID for context reuse", option_type=int, default=None),
        OptionSpec(name="source", description="Optional local media source file path", default=""),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        target = str(args["target"]).strip()
        node_id_arg = (args["node_id"] or "").strip()

        # Mode A: Execute node inside an existing workflow (`workflow node:execute <workflow-id> <node-id>`)
        if target.isdigit():
            user = ctx.require_user()
            if not node_id_arg:
                raise ConsoleError(
                    "Provide <node-id> when executing a node inside a workflow.",
                    code="validation_error",
                    exit_code=ExitCode.VALIDATION_ERROR,
                )
            with ctx.db_session() as db:
                wf = Workflow.find(int(target), db=db, user=user)
                if not any(n.get("id") == node_id_arg for n in wf.nodes):
                    raise ConsoleError(
                        f"Node '{node_id_arg}' not found in workflow #{wf.id}.",
                        code="not_found",
                        exit_code=ExitCode.NOT_FOUND,
                    )
                opts = ExecutionOptions(
                    mode="step",
                    target_node_id=node_id_arg,
                    parent_run_id=args["run"],
                    dry_run=ctx.flags.dry_run,
                    inputs=_load_json_or_file(args["input"]),
                )
                result = wf.run(options=opts)
            return CommandResult(
                data=_sanitize(result),
                message=f"Executed node '{node_id_arg}' in workflow #{wf.id}.",
                dry_run=ctx.flags.dry_run,
            )

        # Mode B: Standalone node execution (`workflow node:execute <node-type> --settings=... --input=...`)
        if target not in NODE_TYPES:
            raise ConsoleError(
                f"Unknown node type: {target!r}. Run 'python workflow node:list' to see registered nodes.",
                code="not_found",
                exit_code=ExitCode.NOT_FOUND,
            )

        meta = NODE_TYPES[target]
        if meta.get("credentials") and ctx.user is None:
            raise ConsoleError(
                f"Node '{target}' requires credentials ({meta['credentials']}); authenticate with --auth-token or --actor-email.",
                code="unauthorized",
                exit_code=ExitCode.UNAUTHORIZED,
            )

        merged_settings = deepcopy(meta.get("settings", {}))
        merged_settings.update(_load_json_or_file(args["settings"]))
        upstream_inputs = _load_json_or_file(args["input"])

        node_spec = {
            "id": "cli_node",
            "type": target,
            "depends_on": [],
            "when": "always",
            "retry_limit": 1,
            "cache": False,
            "settings": merged_settings,
        }
        validate_workflow([node_spec], allow_empty=False)

        if ctx.flags.dry_run:
            return CommandResult(
                data={"node_type": target, "settings": _sanitize(merged_settings), "inputs": _sanitize(upstream_inputs)},
                message=f"[dry-run] Validated standalone execution plan for '{target}'.",
                dry_run=True,
            )

        source_path = Path(args["source"]).expanduser().resolve() if args["source"] else None
        if source_path is not None and not source_path.is_file():
            raise ConsoleError(f"Source file not found: {source_path}", code="not_found", exit_code=ExitCode.NOT_FOUND)

        with tempfile.TemporaryDirectory(prefix="wf_cli_node_") as tmp:
            outputs = run_graph(
                [node_spec],
                source=source_path,
                workspace=Path(tmp),
                update=lambda _p, _c, _r: None,
                cancelled=lambda: ctx.is_cancelled,
                reused=upstream_inputs or None,
            )
        node_out = outputs.get("cli_node", outputs)
        return CommandResult(
            data=_sanitize(node_out),
            message=f"Executed standalone node '{target}'.",
        )


class NodeInputCommand(Command):
    name = "node:input"
    description = "Inspect raw or expression-resolved inputs for a node in a workflow run"
    group = "execution"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (
        ArgumentSpec(name="run_id", description="Workflow run ID", arg_type=int, required=True),
        ArgumentSpec(name="node_id", description="Node ID", required=True),
    )
    options = (
        OptionSpec(name="resolved", description="Evaluate input expressions against upstream outputs", is_flag=True, default=False),
        OptionSpec(name="select", description="Optional dot-path selector into input data", default=""),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        node_id = args["node_id"].strip()
        with ctx.db_session() as db:
            run = _owned_run(db, user, int(args["run_id"]))
            nodes = json.loads(run.workflow_json or "[]")
            results = json.loads(run.results_json or "{}")

        node = next((n for n in nodes if isinstance(n, dict) and n.get("id") == node_id), None)
        if node is None:
            raise ConsoleError(f"Node '{node_id}' not found in run #{run.id}.", code="not_found", exit_code=ExitCode.NOT_FOUND)

        raw_settings = deepcopy(node.get("settings") or {})
        upstream = {dep: results.get(dep) for dep in (node.get("depends_on") or []) if dep in results}

        payload: dict[str, Any] = {
            "run_id": run.id,
            "node_id": node_id,
            "node_type": node.get("type"),
            "depends_on": node.get("depends_on") or [],
            "raw_settings": _sanitize(raw_settings),
            "upstream_inputs": _sanitize(upstream),
        }
        if args["resolved"]:
            def _resolve_value(val: Any) -> Any:
                if isinstance(val, str) and "{{" in val and "}}" in val:
                    try:
                        return resolve_input_path(results, val)
                    except Exception:
                        return val
                if isinstance(val, dict):
                    return {k: _resolve_value(v) for k, v in val.items()}
                if isinstance(val, list):
                    return [_resolve_value(item) for item in val]
                return val

            resolved = _resolve_value(raw_settings)
            if isinstance(raw_settings.get("input_path"), str) and raw_settings["input_path"].strip():
                try:
                    resolved["__resolved_input_path"] = resolve_input_path(results, raw_settings["input_path"])
                except Exception as exc:
                    payload["resolve_error"] = str(exc)
            payload["resolved_settings"] = _sanitize(resolved)

        selected = _select_path(payload, args["select"]) if args["select"] else payload
        return CommandResult(data=selected, message=f"Inputs for node '{node_id}' in run #{run.id}.")


class NodeOutputCommand(Command):
    name = "node:output"
    description = "Inspect or save a node's output payload and artifact reference from a workflow run"
    group = "execution"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (
        ArgumentSpec(name="run_id", description="Workflow run ID", arg_type=int, required=True),
        ArgumentSpec(name="node_id", description="Node ID", required=True),
    )
    options = (
        OptionSpec(name="save", description="Save sanitized JSON output to a file path", default=""),
        OptionSpec(name="select", description="Optional dot-path selector into output data", default=""),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        node_id = args["node_id"].strip()
        with ctx.db_session() as db:
            run = _owned_run(db, user, int(args["run_id"]))
            results = json.loads(run.results_json or "{}")
            artifact = db.scalar(
                select(WorkflowNodeArtifact).where(
                    WorkflowNodeArtifact.run_id == run.id,
                    WorkflowNodeArtifact.node_id == node_id,
                )
            )
            artifact_ref = (
                {
                    "artifact_id": artifact.id,
                    "sha256": artifact.payload_sha256,
                    "fingerprint": artifact.fingerprint,
                }
                if artifact is not None
                else None
            )
            if node_id not in results and artifact is not None:
                node_output = json.loads(artifact.payload_json or "{}")
            elif node_id in results:
                node_output = results[node_id]
            else:
                raise ConsoleError(
                    f"No output recorded for node '{node_id}' in run #{run.id}.",
                    code="not_found",
                    exit_code=ExitCode.NOT_FOUND,
                )

        sanitized = _sanitize(node_output)
        selected = _select_path(sanitized, args["select"]) if args["select"] else sanitized

        if args["save"] and not ctx.flags.dry_run:
            dst = Path(args["save"]).expanduser().resolve()
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(json.dumps(selected, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")

        data = {
            "run_id": run.id,
            "node_id": node_id,
            "state": run.state,
            "artifact": artifact_ref,
            "output": selected,
        }
        return CommandResult(data=data, message=f"Output for node '{node_id}' in run #{run.id}.")


NODE_EXECUTION_COMMANDS: tuple[type[Command], ...] = (
    NodeExecuteCommand,
    NodeInputCommand,
    NodeOutputCommand,
)

__all__ = ["NODE_EXECUTION_COMMANDS"]
