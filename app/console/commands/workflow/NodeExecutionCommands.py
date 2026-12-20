"""Direct Node Execution and Full Input/Output Inspector commands.

Uses the existing Workflow Engine (`run_graph`, `InputResolver`),
`WorkflowNodeArtifact`, `RunProgressObserver`, `TerminalProgressRenderer`,
and `WorkflowFacade` while enforcing authorization, pagination, and secret redaction.
"""

from __future__ import annotations

import json
import tempfile
import time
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
from app.console.Events import (
    EventStreamEmitter,
    RunProgressObserver,
    TerminalProgressRenderer,
)
from app.models import WorkflowRun
from app.policies.Gate import Gate
from app.workflows.WorkflowFacade import ExecutionOptions, Workflow
from app.workflows.engine.Catalog import NODE_TYPES
from app.workflows.engine.Engine import run_graph
from app.workflows.engine.InputResolver import resolve_input_path
from app.workflows.engine.Schemas import node_catalog_entry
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
    # Use deterministic, safe InputResolver path parser when data is a dict
    if isinstance(data, dict):
        try:
            return resolve_input_path(data, path)
        except Exception as exc:
            raise ConsoleError(f"Invalid or missing data path '{path}': {exc}", code="not_found", exit_code=ExitCode.NOT_FOUND) from exc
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


def _paginate_and_bound(
    value: Any,
    *,
    offset: int = 0,
    limit: int | None = None,
    max_bytes: int = 65536,
) -> tuple[Any, dict[str, Any]]:
    meta: dict[str, Any] = {"truncated": False}
    result = value
    if isinstance(value, list):
        total = len(value)
        start = max(0, offset)
        end = start + limit if limit is not None and limit >= 0 else total
        result = value[start:end]
        meta["pagination"] = {"offset": start, "limit": limit, "returned": len(result), "total": total}
        if len(result) < total:
            meta["truncated"] = True

    serialized = json.dumps(result, ensure_ascii=False, default=str)
    byte_len = len(serialized.encode("utf-8"))
    meta["bytes"] = byte_len
    if max_bytes > 0 and byte_len > max_bytes:
        meta["truncated"] = True
        meta["max_bytes"] = max_bytes
        if isinstance(result, str):
            result = result[:max_bytes] + "...[truncated]"
        else:
            result = {
                "_truncated": True,
                "total_bytes": byte_len,
                "preview": serialized[: min(2048, max_bytes)],
                "hint": "Use --path, --limit/--offset, or --save=<file> to inspect large outputs safely.",
            }
    return result, meta


class NodeExecuteCommand(Command):
    name = "node:execute"
    description = "Execute a registered node standalone or within a workflow/run context through the Workflow Engine"
    group = "execution"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.WRITE_EXTERNAL
    supports_progress = True
    execution_modes = ("sync", "watch", "ndjson")
    arguments = (
        ArgumentSpec(name="target", description="Node type ID (standalone) OR Workflow ID", required=True),
        ArgumentSpec(name="node_id", description="Node ID when executing inside a workflow", required=False, default=""),
    )
    options = (
        OptionSpec(name="settings", description="JSON object or path to settings.json", default=""),
        OptionSpec(name="input", description="JSON object or path to input.json (upstream outputs)", default=""),
        OptionSpec(name="run", description="Optional existing run ID for context reuse", option_type=int, default=None),
        OptionSpec(name="source", description="Optional local media source file path", default=""),
        OptionSpec(name="watch", description="Render live terminal progress during execution", is_flag=True, default=False),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        target = str(args["target"]).strip()
        node_id_arg = (args["node_id"] or "").strip()
        ndjson = ctx.flags.events_mode == "ndjson"
        emitter = EventStreamEmitter(ctx.io.stdout) if ndjson else None

        # Mode A: Execute node inside an existing workflow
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
            if emitter is not None:
                obs = RunProgressObserver(run_id=result.get("id"), workflow_id=wf.id)
                for ev in obs.observe(
                    run_state=str(result.get("state") or "completed"),
                    global_progress=result.get("progress"),
                    current_node=node_id_arg,
                    results_summary=result.get("results") or {},
                    error_text=result.get("error"),
                ):
                    emitter.emit(ev)
            return CommandResult(
                data=_sanitize(result),
                message=f"Executed node '{node_id_arg}' in workflow #{wf.id}.",
                dry_run=ctx.flags.dry_run,
            )

        # Mode B: Standalone node execution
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

        observer = RunProgressObserver(run_id=None)
        started_at = time.monotonic()

        def on_progress(pct: int, current: str, summary: dict[str, Any]) -> None:
            events = observer.observe(
                run_state="running",
                global_progress=pct,
                current_node=current,
                results_summary=summary,
            )
            if emitter is not None:
                for ev in events:
                    emitter.emit(ev)
            elif args["watch"] and not ctx.flags.quiet:
                rendered = TerminalProgressRenderer.format_snapshot(
                    workflow_label=f"Node {target}",
                    run_id=None,
                    run_state="running",
                    global_progress=pct,
                    nodes=[node_spec],
                    results_summary=summary,
                    elapsed_seconds=round(time.monotonic() - started_at, 1),
                )
                print(rendered + "\n", file=ctx.io.stderr, flush=True)

        with tempfile.TemporaryDirectory(prefix="wf_cli_node_") as tmp:
            outputs = run_graph(
                [node_spec],
                source=source_path,
                workspace=Path(tmp),
                update=on_progress,
                cancelled=lambda: ctx.is_cancelled,
                reused=upstream_inputs or None,
            )

        if emitter is not None:
            for ev in observer.observe(
                run_state="completed",
                global_progress=100,
                current_node="cli_node",
                results_summary={"cli_node": {"state": "completed", "progress": 100}},
            ):
                emitter.emit(ev)

        node_out = outputs.get("cli_node", outputs)
        return CommandResult(
            data=_sanitize(node_out),
            message=f"Executed standalone node '{target}'.",
        )


class NodeInputCommand(Command):
    name = "node:input"
    description = "Full Input Inspector: raw inputs, resolved expressions, schemas, upstream artifacts, and validation"
    group = "execution"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (
        ArgumentSpec(name="run_id", description="Workflow run ID", arg_type=int, required=True),
        ArgumentSpec(name="node_id", description="Node ID", required=True),
    )
    options = (
        OptionSpec(name="resolved", description="Evaluate input expressions against upstream outputs", is_flag=True, default=False),
        OptionSpec(name="path", description="Safe deterministic dot/bracket path selector into input data", default=""),
        OptionSpec(name="select", description="Alias for --path", default=""),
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
            deps = list(node.get("depends_on") or [])
            upstream_artifacts = [
                {
                    "node_id": a.node_id,
                    "artifact_id": a.id,
                    "sha256": a.payload_sha256,
                }
                for a in db.scalars(
                    select(WorkflowNodeArtifact).where(
                        WorkflowNodeArtifact.run_id == run.id,
                        WorkflowNodeArtifact.node_id.in_(deps),
                    )
                ).all()
            ] if deps else []

        raw_settings = deepcopy(node.get("settings") or {})
        pinned = raw_settings.get("__pinned_output")
        upstream = {dep: results.get(dep) for dep in deps if dep in results}
        node_type = str(node.get("type") or "")
        catalog_meta = node_catalog_entry(node_type, NODE_TYPES[node_type]) if node_type in NODE_TYPES else {}

        validation_errors: list[str] = []
        try:
            validate_workflow([node], allow_empty=False)
        except Exception as exc:
            validation_errors.append(str(exc))

        payload: dict[str, Any] = {
            "run_id": run.id,
            "node_id": node_id,
            "node_type": node_type,
            "depends_on": deps,
            "input_ports": catalog_meta.get("input_types", []),
            "input_schema": catalog_meta.get("parameters_schema", {}),
            "raw_settings": _sanitize(raw_settings),
            "upstream_inputs": _sanitize(upstream),
            "artifact_references": upstream_artifacts,
            "pinned_data": _sanitize(pinned) if pinned is not None else None,
            "validation_errors": validation_errors,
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

        selector = (args["path"] or args["select"] or "").strip()
        selected = _select_path(payload, selector) if selector else payload
        return CommandResult(data=selected, message=f"Inputs for node '{node_id}' in run #{run.id}.")


class NodeOutputCommand(Command):
    name = "node:output"
    description = "Full Output Inspector: port/path selection, pagination, byte bounding, artifact refs, and export"
    group = "execution"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (
        ArgumentSpec(name="run_id", description="Workflow run ID", arg_type=int, required=True),
        ArgumentSpec(name="node_id", description="Node ID", required=True),
    )
    options = (
        OptionSpec(name="port", description="Optional output port key (e.g. main, items, text)", default=""),
        OptionSpec(name="path", description="Safe deterministic dot/bracket path selector into output data", default=""),
        OptionSpec(name="select", description="Alias for --path", default=""),
        OptionSpec(name="offset", description="Pagination offset for list outputs", option_type=int, default=0),
        OptionSpec(name="limit", description="Pagination limit for list outputs", option_type=int, default=None),
        OptionSpec(name="max-bytes", description="Maximum output bytes returned on stdout (default: 65536)", option_type=int, default=65536),
        OptionSpec(name="save", description="Save full sanitized JSON output to a file path", default=""),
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
        port = (args["port"] or "").strip()
        if port and isinstance(sanitized, dict):
            if port in sanitized:
                sanitized = sanitized[port]
            elif port != "main":
                raise ConsoleError(f"Output port '{port}' not found on node '{node_id}'.", code="not_found", exit_code=ExitCode.NOT_FOUND)

        selector = (args["path"] or args["select"] or "").strip()
        selected = _select_path(sanitized, selector) if selector else sanitized

        if args["save"] and not ctx.flags.dry_run:
            dst = Path(args["save"]).expanduser().resolve()
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(json.dumps(selected, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")

        bounded, meta = _paginate_and_bound(
            selected,
            offset=int(args["offset"] or 0),
            limit=args["limit"],
            max_bytes=int(args["max_bytes"] or 65536),
        )

        data = {
            "run_id": run.id,
            "node_id": node_id,
            "state": run.state,
            "port": port or "main",
            "artifact": artifact_ref,
            "metadata": meta,
            "output": bounded,
        }
        return CommandResult(data=data, message=f"Output for node '{node_id}' in run #{run.id}.")


NODE_EXECUTION_COMMANDS: tuple[type[Command], ...] = (
    NodeExecuteCommand,
    NodeInputCommand,
    NodeOutputCommand,
)

__all__ = ["NODE_EXECUTION_COMMANDS"]
