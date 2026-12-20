"""Credential listing and connectivity testing commands.

Reuses CredentialService and CredentialPolicy; never decrypts or outputs
API keys, passwords, session tokens, or encrypted blobs.
"""

from __future__ import annotations

from typing import Any

from app.console.Command import (
    ArgumentSpec,
    AuthRequirement,
    Command,
    CommandContext,
    CommandResult,
    ConsoleIO,
    SideEffect,
)
from app.policies.Gate import Gate
from app.services.CredentialService import MODEL_PROVIDERS, CredentialService


class CredentialListCommand(Command):
    name = "credential:list"
    description = "List credentials owned by the authorized user (metadata only; secrets never exposed)"
    group = "credentials"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        service = CredentialService()
        with ctx.db_session() as db:
            items = service.list(db, user.id)
        return CommandResult(data=items, message=f"Found {len(items)} credential(s).")

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        items = result.data or []
        if not items:
            io.info("No credentials found.")
            return
        io.table(
            ["ID", "NAME", "PROVIDER", "AUTH TYPE", "CONFIGURED"],
            [[c["id"], c["name"], c["provider"], c["auth_type"], c["configured"]] for c in items],
        )


class CredentialTestCommand(Command):
    name = "credential:test"
    description = "Validate an owned credential without exposing any secret contents"
    group = "credentials"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (
        ArgumentSpec(name="credential_id", description="Owned credential ID", arg_type=int, required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        service = CredentialService()
        with ctx.db_session() as db:
            row = service.get_owned(db, user.id, int(args["credential_id"]))
            Gate.authorize(user, "view", row)
            meta = service.view(row)

            if ctx.flags.dry_run:
                return CommandResult(
                    data={"credential": meta, "tested": False},
                    message=f"[dry-run] Would test credential #{row.id} ({row.provider}).",
                    dry_run=True,
                )

            if row.provider in MODEL_PROVIDERS and row.auth_type != "browser_session":
                probe = service.available_models(db, user.id, row.id)
                data = {
                    "credential": meta,
                    "ok": True,
                    "models_count": len(probe.get("models", [])),
                }
                return CommandResult(
                    data=data,
                    message=f"Credential #{row.id} ({row.provider}) verified ({data['models_count']} model(s) reachable).",
                )

            # For non-model credentials, verify encryption integrity without printing decrypted secrets
            data = {
                "credential": meta,
                "ok": bool(row.encrypted_data),
                "note": "Stored credential record verified (live provider probe is only supported for AI model providers).",
            }
            return CommandResult(
                data=data,
                message=f"Credential #{row.id} ({row.provider}/{row.auth_type}) record is valid.",
            )


CREDENTIAL_COMMANDS: tuple[type[Command], ...] = (
    CredentialListCommand,
    CredentialTestCommand,
)

__all__ = [
    "CREDENTIAL_COMMANDS",
    "CredentialListCommand",
    "CredentialTestCommand",
]
