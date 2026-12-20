"""Headless CLI authorization and identity resolution.

Preserves application security without allowing arbitrary user impersonation.
Reuses existing `app.core.Security` session/password verification and `app.policies.Gate`.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.console.Command import AuthRequirement, Command, ConsoleError, ExitCode, GlobalFlags
from app.core.Security import password_hash, user_from_session
from app.models import User
from app.policies.Gate import Gate, user_has_permission, user_has_role


class ConsoleAuthResolver:
    """Resolves and authorizes the CLI execution identity safely."""

    def resolve_user(
        self,
        db: Session,
        flags: GlobalFlags,
        cfg: Any,
    ) -> User | None:
        # 1. Explicit session token (CLI flag or env var) — always validated against DB sessions
        token = (
            flags.auth_token
            or os.environ.get("CONSOLE_AUTH_TOKEN")
            or os.environ.get("APP_CONSOLE_TOKEN")
            or ""
        ).strip()
        if token:
            user = user_from_session(db, token)
            if user is None:
                raise ConsoleError(
                    "Invalid or expired console session token.",
                    code="unauthorized",
                    exit_code=ExitCode.UNAUTHORIZED,
                )
            return user

        # 2. Email + password verification (verified via Argon2 password_hash.verify)
        email = (flags.actor_email or os.environ.get("CONSOLE_USER_EMAIL") or "").strip().lower()
        password = flags.actor_password or os.environ.get("CONSOLE_USER_PASSWORD") or ""
        if email:
            user = db.scalar(select(User).where(User.email == email))
            if user is None:
                raise ConsoleError(
                    "Authentication failed for the specified console account.",
                    code="unauthorized",
                    exit_code=ExitCode.UNAUTHORIZED,
                )
            if password:
                if not password_hash.verify(password, user.password_hash):
                    raise ConsoleError(
                        "Invalid credentials for the specified console account.",
                        code="unauthorized",
                        exit_code=ExitCode.UNAUTHORIZED,
                    )
                return user
            raise ConsoleError(
                "Password verification (--actor-password or CONSOLE_USER_PASSWORD) or a valid "
                "session token (--auth-token or CONSOLE_AUTH_TOKEN) is required.",
                code="unauthorized",
                exit_code=ExitCode.UNAUTHORIZED,
            )

        # 3. Trusted local development operator env (explicitly disabled in production)
        if not getattr(cfg, "production", False):
            local_uid = os.environ.get("CONSOLE_LOCAL_USER_ID", "").strip()
            if local_uid.isdigit():
                user = db.get(User, int(local_uid))
                if user is not None:
                    return user

        return None

    def authorize_command(
        self,
        command_cls: type[Command],
        user: Any,
        cfg: Any,
    ) -> None:
        if command_cls.auth == AuthRequirement.NONE:
            return
        if user is None:
            raise ConsoleError(
                f"Command '{command_cls.name}' requires an authorized user identity. "
                "Supply --auth-token (CONSOLE_AUTH_TOKEN) or verified --actor-email + --actor-password.",
                code="unauthorized",
                exit_code=ExitCode.UNAUTHORIZED,
            )
        if command_cls.auth == AuthRequirement.ADMIN:
            is_admin = user_has_role(user, "admin") or (
                not getattr(cfg, "production", False)
                and os.environ.get("CONSOLE_ALLOW_LOCAL_ADMIN", "").strip().lower() in {"1", "true", "yes"}
            )
            if not is_admin:
                raise ConsoleError(
                    f"Command '{command_cls.name}' requires administrator privileges.",
                    code="forbidden",
                    exit_code=ExitCode.UNAUTHORIZED,
                )
        for perm in command_cls.required_permissions:
            if not user_has_permission(user, perm) and not user_has_role(user, "admin"):
                raise ConsoleError(
                    f"Missing required permission '{perm}' for command '{command_cls.name}'.",
                    code="forbidden",
                    exit_code=ExitCode.UNAUTHORIZED,
                )

    @staticmethod
    def authorize_resource(user: Any, ability: str, resource: Any, *, message: str | None = None) -> None:
        Gate.authorize(user, ability, resource, message=message)


__all__ = ["ConsoleAuthResolver"]
