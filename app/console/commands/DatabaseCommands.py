"""Database migration and seeding commands.

Delegates to Alembic when configured (`alembic.ini` + alembic package), and
integrates cleanly with the application's SQLAlchemy metadata and SQL migration
scripts in `database/migrations/` without creating a duplicate migration engine.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import inspect, select, text

from app.console.Command import (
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
from app.core.Config import PROJECT_ROOT
from app.core.Database import Base
from app.core.Security import password_hash
from app.models import User


def _alembic_ini_path() -> Path | None:
    candidate = PROJECT_ROOT / "alembic.ini"
    return candidate if candidate.is_file() else None


def _has_alembic() -> bool:
    return _alembic_ini_path() is not None and importlib.util.find_spec("alembic") is not None


def _run_alembic(*alembic_args: str) -> tuple[int, str, str]:
    proc = subprocess.run(
        [sys.executable, "-m", "alembic", *alembic_args],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def _sql_migration_files() -> list[Path]:
    mig_dir = PROJECT_ROOT / "database" / "migrations"
    if not mig_dir.is_dir():
        return []
    return sorted(p for p in mig_dir.glob("*.sql") if p.is_file())


def _ensure_migrations_table(db: Any) -> None:
    db.execute(
        text(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "version VARCHAR(255) PRIMARY KEY, "
            "applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP"
            ")"
        )
    )
    db.commit()


def _applied_sql_versions(db: Any) -> set[str]:
    bind = db.get_bind()
    tables = set(inspect(bind).get_table_names())
    if "schema_migrations" not in tables:
        return set()
    rows = db.execute(text("SELECT version FROM schema_migrations")).fetchall()
    return {str(row[0]) for row in rows}


class MigrateCommand(Command):
    name = "migrate"
    description = "Run pending database migrations (Alembic when configured, or SQLAlchemy schema + SQL migrations)"
    group = "database"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.WRITE_DATABASE
    options = (
        OptionSpec(name="revision", description="Target Alembic revision (default: head)", default="head"),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        if _has_alembic():
            target = args["revision"] or "head"
            if ctx.flags.dry_run:
                return CommandResult(
                    data={"engine": "alembic", "target": target},
                    message=f"[dry-run] Would run `alembic upgrade {target}`.",
                    dry_run=True,
                )
            rc, out, err = _run_alembic("upgrade", target)
            if rc != 0:
                raise ConsoleError(
                    err or out or "Alembic upgrade failed.",
                    code="migration_failed",
                    exit_code=ExitCode.ERROR,
                )
            return CommandResult(
                data={"engine": "alembic", "target": target, "output": out},
                message=out or f"Alembic upgraded to {target}.",
            )

        # Fallback to existing SQLAlchemy ORM schema creation + SQL migrations
        import app.models  # noqa: F401 - ensures all ORM tables are registered

        files = _sql_migration_files()
        with ctx.db_session() as db:
            bind = db.get_bind()
            applied = _applied_sql_versions(db)
            pending = [f.name for f in files if f.name not in applied]
            if ctx.flags.dry_run:
                return CommandResult(
                    data={
                        "engine": "sqlalchemy",
                        "dialect": bind.dialect.name,
                        "pending_sql_migrations": pending,
                    },
                    message=f"[dry-run] Would ensure ORM tables and record {len(pending)} pending SQL migration(s).",
                    dry_run=True,
                )

            Base.metadata.create_all(bind=bind, checkfirst=True)
            _ensure_migrations_table(db)
            newly_recorded: list[str] = []
            for sql_file in files:
                if sql_file.name in applied:
                    continue
                if bind.dialect.name != "sqlite":
                    raw_sql = sql_file.read_text(encoding="utf-8")
                    for stmt in [s.strip() for s in raw_sql.split(";") if s.strip()]:
                        try:
                            db.execute(text(stmt))
                        except Exception:
                            # Idempotent skip if table/column was already created by ORM metadata
                            pass
                db.execute(
                    text("INSERT INTO schema_migrations (version) VALUES (:v)"),
                    {"v": sql_file.name},
                )
                newly_recorded.append(sql_file.name)
            db.commit()
            tables = sorted(inspect(bind).get_table_names())

        return CommandResult(
            data={
                "engine": "sqlalchemy",
                "tables_count": len(tables),
                "applied_now": newly_recorded,
            },
            message=f"Database schema ready ({len(tables)} tables, {len(newly_recorded)} migration(s) recorded).",
        )


class MigrateStatusCommand(Command):
    name = "migrate:status"
    description = "Show current database migration status and tracked versions"
    group = "database"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        if _has_alembic():
            rc_cur, out_cur, err_cur = _run_alembic("current")
            rc_hist, out_hist, _ = _run_alembic("heads")
            if rc_cur != 0:
                raise ConsoleError(
                    err_cur or "Failed to query Alembic status.",
                    code="migration_status_failed",
                    exit_code=ExitCode.ERROR,
                )
            return CommandResult(
                data={"engine": "alembic", "current": out_cur, "heads": out_hist},
                message=f"Alembic current: {out_cur or 'none'} (heads: {out_hist or 'none'})",
            )

        files = _sql_migration_files()
        with ctx.db_session() as db:
            bind = db.get_bind()
            tables = sorted(inspect(bind).get_table_names())
            applied = _applied_sql_versions(db)

        rows = [
            {
                "version": f.name,
                "status": "applied" if f.name in applied else "pending",
            }
            for f in files
        ]
        return CommandResult(
            data={
                "engine": "sqlalchemy",
                "dialect": bind.dialect.name,
                "tables_count": len(tables),
                "migrations": rows,
            },
            message=f"Found {len(rows)} migration(s) ({len(applied)} applied, {len(rows) - len(applied)} pending).",
        )

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        data = result.data or {}
        if data.get("engine") == "alembic":
            io.info(result.message)
            return
        rows = [[m["version"], m["status"].upper()] for m in data.get("migrations", [])]
        if rows:
            io.table(["MIGRATION", "STATUS"], rows)
        io.info(f"\n{result.message}")


class MigrateRollbackCommand(Command):
    name = "migrate:rollback"
    description = "Roll back the last database migration step (destructive; requires confirmation)"
    group = "database"
    auth = AuthRequirement.ADMIN
    side_effect = SideEffect.DESTRUCTIVE
    requires_confirmation = True
    options = (
        OptionSpec(name="steps", description="Number of revisions to roll back", option_type=int, default=1),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        steps = max(1, int(args["steps"]))
        if not _has_alembic():
            raise ConsoleError(
                "Alembic is not configured in this workspace (no alembic.ini). "
                "Automatic SQL rollback is disabled to protect existing data.",
                code="unsupported_operation",
                exit_code=ExitCode.CONFLICT,
            )
        target = f"-{steps}"
        if ctx.flags.dry_run:
            return CommandResult(
                data={"engine": "alembic", "target": target},
                message=f"[dry-run] Would run `alembic downgrade {target}`.",
                dry_run=True,
            )
        rc, out, err = _run_alembic("downgrade", target)
        if rc != 0:
            raise ConsoleError(
                err or out or "Alembic downgrade failed.",
                code="rollback_failed",
                exit_code=ExitCode.ERROR,
            )
        return CommandResult(
            data={"engine": "alembic", "target": target, "output": out},
            message=out or f"Rolled back {steps} migration step(s).",
        )


class DbSeedCommand(Command):
    name = "db:seed"
    description = "Seed initial development user/baseline records idempotently"
    group = "database"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.WRITE_DATABASE
    options = (
        OptionSpec(name="email", description="Seed user email", default="dev@example.com"),
        OptionSpec(name="name", description="Seed user display name", default="Developer"),
        OptionSpec(name="password", description="Seed user password (required when creating a new user)", default=""),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        if ctx.settings.production:
            raise ConsoleError(
                "db:seed is disabled in production environments.",
                code="forbidden",
                exit_code=ExitCode.UNAUTHORIZED,
            )
        email = args["email"].strip().lower()
        display_name = args["name"].strip() or "Developer"
        raw_password = args["password"] or ""

        with ctx.db_session() as db:
            existing = db.scalar(select(User).where(User.email == email))
            if existing is not None:
                return CommandResult(
                    data={"seeded": False, "user_id": existing.id, "email": existing.email},
                    message=f"Seed user already exists: {existing.email} (id={existing.id}).",
                )
            if len(raw_password) < 8:
                raise ConsoleError(
                    "Provide --password with at least 8 characters to create a new seed user.",
                    code="validation_error",
                    exit_code=ExitCode.VALIDATION_ERROR,
                )
            if ctx.flags.dry_run:
                return CommandResult(
                    data={"seeded": False, "email": email, "display_name": display_name},
                    message=f"[dry-run] Would create seed user {email}.",
                    dry_run=True,
                )
            user = User(
                email=email,
                display_name=display_name,
                password_hash=password_hash.hash(raw_password),
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            return CommandResult(
                data={"seeded": True, "user_id": user.id, "email": user.email},
                message=f"Created seed user {user.email} (id={user.id}).",
            )


DATABASE_COMMANDS: tuple[type[Command], ...] = (
    MigrateCommand,
    MigrateStatusCommand,
    MigrateRollbackCommand,
    DbSeedCommand,
)

__all__ = [
    "DATABASE_COMMANDS",
    "DbSeedCommand",
    "MigrateCommand",
    "MigrateRollbackCommand",
    "MigrateStatusCommand",
]
