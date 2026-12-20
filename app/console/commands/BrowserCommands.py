"""Browser Bridge & Browser Session inspection commands.

Reuses BrowserBridgeService and BrowserAccount/BrowserConnection models with
strict ownership checks and never exposes cookies, tokens, or credentials.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from app.console.Command import (
    ArgumentSpec,
    AuthRequirement,
    Command,
    CommandContext,
    CommandResult,
    ConsoleError,
    ConsoleIO,
    ExitCode,
    OptionSpec,
    SideEffect,
)
from app.models import BrowserAccount, BrowserConnection
from app.policies.Gate import Gate
from app.services.BrowserBridgeService import (
    account_view,
    browser_bridge,
    connection_view,
)


class BrowserConnectionsCommand(Command):
    name = "browser:connections"
    description = "List authorized browser bridge connections owned by the current user"
    group = "browser"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            rows = db.scalars(
                select(BrowserConnection)
                .where(BrowserConnection.user_id == user.id)
                .order_by(BrowserConnection.id.desc())
            ).all()
            items = [connection_view(row) for row in rows]
        return CommandResult(data=items, message=f"Found {len(items)} browser connection(s).")

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        items = result.data or []
        if not items:
            io.info("No browser connections found.")
            return
        io.table(
            ["ID", "NAME", "STATUS", "EXTENSION", "LAST SEEN"],
            [
                [c["id"], c["name"], c["status"], c.get("extension_version", ""), c.get("last_seen_at") or ""]
                for c in items
            ],
        )


class BrowserSessionListCommand(Command):
    name = "browser:session:list"
    description = "List owned browser accounts and session summaries (no secrets or cookies exposed)"
    group = "browser"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    options = (
        OptionSpec(name="provider", description="Optional provider filter (e.g. youtube, tiktok)", default=""),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        provider_filter = (args.get("provider") or "").strip().lower()
        with ctx.db_session() as db:
            stmt = select(BrowserAccount).where(BrowserAccount.user_id == user.id)
            if provider_filter:
                stmt = stmt.where(BrowserAccount.provider == provider_filter)
            rows = db.scalars(stmt.order_by(BrowserAccount.id.desc())).all()
            items = [account_view(row) for row in rows]
        return CommandResult(data=items, message=f"Found {len(items)} browser account session(s).")

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        items = result.data or []
        if not items:
            io.info("No browser sessions found.")
            return
        io.table(
            ["ID", "PROVIDER", "ACCOUNT", "STATUS", "ACTIVE"],
            [
                [s["id"], s["provider"], s.get("account_name") or s.get("username") or "", s.get("session_status"), s.get("active")]
                for s in items
            ],
        )


class BrowserSessionStatusCommand(Command):
    name = "browser:session:status"
    description = "Inspect status and capabilities of a specific owned browser connection"
    group = "browser"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (
        ArgumentSpec(name="connection_id", description="Browser connection ID", required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            conn = browser_bridge.owned_connection(db, user.id, args["connection_id"])
            Gate.authorize(user, "view", conn)
            view = connection_view(conn)
            caps = browser_bridge.capabilities(conn.id)
            accounts = db.scalars(
                select(BrowserAccount).where(
                    BrowserAccount.user_id == user.id,
                    BrowserAccount.connection_id == conn.id,
                )
            ).all()
            data = {
                "connection": view,
                "capabilities": caps,
                "accounts": [account_view(a) for a in accounts],
            }
        return CommandResult(data=data, message=f"Connection '{view['name']}' status: {view['status']}")


class BrowserTabsCommand(Command):
    name = "browser:tabs"
    description = "Query open tabs from an active owned browser bridge connection"
    group = "browser"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (
        ArgumentSpec(name="connection_id", description="Browser connection ID", required=True),
    )
    options = (
        OptionSpec(name="timeout-ms", description="Command timeout in milliseconds", option_type=int, default=5000),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            conn = browser_bridge.owned_connection(db, user.id, args["connection_id"])
            Gate.authorize(user, "view", conn)
            if conn.status != "connected":
                raise ConsoleError(
                    f"Browser connection '{conn.id}' is not connected (status={conn.status}).",
                    code="conflict",
                    exit_code=ExitCode.CONFLICT,
                )
        if ctx.flags.dry_run:
            return CommandResult(
                data={"connection_id": conn.id, "command": "list_tabs"},
                message=f"[dry-run] Would query open tabs on connection '{conn.id}'.",
                dry_run=True,
            )
        item = browser_bridge.queue_command(
            connection_id=conn.id,
            user_id=user.id,
            command="list_tabs",
            parameters={},
        )
        outcome = browser_bridge.wait_for_command(item, timeout_ms=int(args["timeout_ms"]))
        return CommandResult(data=outcome, message=f"Retrieved tabs for connection '{conn.id}'.")


BROWSER_COMMANDS: tuple[type[Command], ...] = (
    BrowserConnectionsCommand,
    BrowserSessionListCommand,
    BrowserSessionStatusCommand,
    BrowserTabsCommand,
)

__all__ = [
    "BROWSER_COMMANDS",
    "BrowserConnectionsCommand",
    "BrowserSessionListCommand",
    "BrowserSessionStatusCommand",
    "BrowserTabsCommand",
]
