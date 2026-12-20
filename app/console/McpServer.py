"""Optional MCP (Model Context Protocol) JSON-RPC 2.0 stdio adapter.

Exposes authorized commands from the shared `CommandRegistry` as typed MCP tools.
Zero duplicated business logic: every `tools/call` delegates directly to `ConsoleKernel`
with the same authorization, policies, dry-run protection, and audit trail.
Never exposes unrestricted shell or arbitrary Python execution.
"""

from __future__ import annotations

import io
import json
import sys
from collections.abc import Callable
from typing import Any, TextIO

from app.console.Audit import ConsoleAuditLogger
from app.console.Command import (
    AuthRequirement,
    Command,
    CommandContext,
    CommandResult,
    ExitCode,
    OptionSpec,
    SideEffect,
)
from app.console.Kernel import ConsoleKernel
from app.console.Registry import CommandRegistry

_EXCLUDED_MCP_COMMANDS = frozenset({
    "mcp:serve",
    "serve",
    "worker:start",
    "scheduler:start",
})

_EXTERNAL_SIDE_EFFECTS = frozenset({
    SideEffect.WRITE_EXTERNAL,
    SideEffect.EXTERNAL_COMMUNICATION,
    SideEffect.EXTERNAL_PUBLICATION,
})


def _tool_name_for(command_name: str) -> str:
    return command_name.replace(":", "__")


class McpServerAdapter:
    """Thin JSON-RPC 2.0 MCP server wrapping a validated CommandRegistry."""

    PROTOCOL_VERSION = "2024-11-05"

    def __init__(
        self,
        registry: CommandRegistry,
        *,
        server_name: str = "application-console",
        server_version: str = "1.0.0",
        db_factory: Callable[[], Any] | None = None,
        settings_provider: Callable[[], Any] | None = None,
        app_loader: Callable[[], Any] | None = None,
        auth_token: str | None = None,
        audit_logger: ConsoleAuditLogger | None = None,
    ) -> None:
        self.registry = registry
        self.server_name = server_name
        self.server_version = server_version
        self.db_factory = db_factory
        self.settings_provider = settings_provider
        self.app_loader = app_loader
        self.auth_token = auth_token
        self.audit_logger = audit_logger or ConsoleAuditLogger()
        self._tool_to_command: dict[str, type[Command]] = {
            _tool_name_for(cmd.name): cmd
            for cmd in registry.all()
            if cmd.name not in _EXCLUDED_MCP_COMMANDS
        }

    def list_tools(self) -> list[dict[str, Any]]:
        tools: list[dict[str, Any]] = []
        for tool_name in sorted(self._tool_to_command):
            cmd_cls = self._tool_to_command[tool_name]
            desc = cmd_cls.describe()
            input_schema = dict(desc["input_schema"])
            props = dict(input_schema.get("properties") or {})
            props["dry_run"] = {"type": "boolean", "description": "Preview without side effects", "default": False}
            if cmd_cls.requires_confirmation:
                props["confirm"] = {"type": "boolean", "description": "Explicitly confirm destructive action", "default": False}
            input_schema["properties"] = props
            tools.append(
                {
                    "name": tool_name,
                    "description": f"[{cmd_cls.group}] {cmd_cls.description}",
                    "inputSchema": input_schema,
                    "annotations": {
                        "readOnlyHint": cmd_cls.side_effect == SideEffect.READ_ONLY,
                        "destructiveHint": cmd_cls.side_effect == SideEffect.DESTRUCTIVE,
                        "openWorldHint": cmd_cls.side_effect in _EXTERNAL_SIDE_EFFECTS,
                    },
                }
            )
        return tools

    def call_tool(self, tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        cmd_cls = self._tool_to_command.get(tool_name)
        if cmd_cls is None:
            return {
                "isError": True,
                "content": [{"type": "text", "text": json.dumps({"error": f"Unknown MCP tool: {tool_name}"})}],
            }

        raw_args = dict(arguments or {})
        dry_run = bool(raw_args.pop("dry_run", False))
        confirm = bool(raw_args.pop("confirm", False))

        argv = [cmd_cls.name, "--json", "--no-interaction", "--input", "-"]
        if dry_run:
            argv.append("--dry-run")
        if confirm:
            argv.append("--yes")
        if self.auth_token:
            argv.extend(["--auth-token", self.auth_token])

        out_buf = io.StringIO()
        err_buf = io.StringIO()
        in_buf = io.StringIO(json.dumps(raw_args, ensure_ascii=False))

        kernel_kwargs: dict[str, Any] = {
            "stdout": out_buf,
            "stderr": err_buf,
            "stdin": in_buf,
            "surface": "mcp",
            "audit_logger": self.audit_logger,
        }
        if self.db_factory is not None:
            kernel_kwargs["db_factory"] = self.db_factory
        if self.settings_provider is not None:
            kernel_kwargs["settings_provider"] = self.settings_provider
        if self.app_loader is not None:
            kernel_kwargs["app_loader"] = self.app_loader

        rc = ConsoleKernel(self.registry, **kernel_kwargs).run(argv)
        text = out_buf.getvalue().strip() or json.dumps({"ok": rc == ExitCode.OK, "exit_code": rc})
        return {
            "isError": rc != ExitCode.OK,
            "content": [{"type": "text", "text": text}],
        }

    def handle_request(self, request: dict[str, Any]) -> dict[str, Any] | None:
        req_id = request.get("id")
        method = str(request.get("method") or "")
        params = request.get("params") or {}

        if method == "notifications/initialized":
            return None

        if method == "initialize":
            result: dict[str, Any] = {
                "protocolVersion": self.PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": self.server_name, "version": self.server_version},
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": self.list_tools()}
        elif method == "tools/call":
            result = self.call_tool(str(params.get("name") or ""), params.get("arguments"))
        else:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }

        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    def serve_stdio(self, *, stdin: TextIO | None = None, stdout: TextIO | None = None) -> None:
        in_stream = stdin or sys.stdin
        out_stream = stdout or sys.stdout
        for line in in_stream:
            stripped = line.strip()
            if not stripped:
                continue
            try:
                req = json.loads(stripped)
            except json.JSONDecodeError:
                resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
            else:
                resp = self.handle_request(req)
            if resp is not None:
                print(json.dumps(resp, ensure_ascii=False), file=out_stream, flush=True)


class McpServeCommand(Command):
    name = "mcp:serve"
    description = "Start the optional stdio MCP server exposing registered console commands as structured tools"
    group = "agent"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY
    options = (
        OptionSpec(name="name", description="MCP server identifier", default="application-console"),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        adapter = McpServerAdapter(
            ctx.registry,
            server_name=args["name"],
            server_version=getattr(ctx.settings, "app_version", "1.0.0"),
            db_factory=ctx.db_factory,
            app_loader=ctx.app_loader,
            auth_token=ctx.flags.auth_token,
        )
        if ctx.flags.dry_run:
            return CommandResult(
                data={"server": args["name"], "tools_count": len(adapter.list_tools())},
                message=f"[dry-run] MCP server '{args['name']}' ready with {len(adapter.list_tools())} tool(s).",
                dry_run=True,
            )
        adapter.serve_stdio(stdin=ctx.io.stdin, stdout=ctx.io.stdout)
        return CommandResult(data={"stopped": True}, message="MCP server stopped.")


__all__ = ["McpServeCommand", "McpServerAdapter"]
