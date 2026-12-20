"""Laravel Artisan-inspired code generators following the application's OOP architecture."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, ClassVar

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
from app.core.Config import PROJECT_ROOT

_IDENTIFIER_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")


def _validate_class_name(raw_name: str, suffix: str) -> str:
    name = raw_name.strip()
    if not _IDENTIFIER_RE.fullmatch(name):
        raise ConsoleError(
            f"Invalid class name: {raw_name!r}. Must be a valid Python identifier.",
            code="validation_error",
            exit_code=ExitCode.VALIDATION_ERROR,
        )
    if suffix and not name.endswith(suffix):
        name = f"{name}{suffix}"
    return name


def _to_snake(name: str) -> str:
    s1 = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s1).lower()


class _BaseMakeCommand(Command):
    group = "make"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.WRITE_LOCAL
    suffix: ClassVar[str] = ""
    target_dir: ClassVar[tuple[str, ...]] = ()
    arguments = (
        ArgumentSpec(name="name", description="Class name to generate", required=True),
    )
    options = (
        OptionSpec(name="force", description="Overwrite existing file", is_flag=True, default=False),
    )

    def render_source(self, class_name: str, args: dict[str, Any]) -> str:
        raise NotImplementedError

    def resolve_target(self, class_name: str) -> Path:
        return PROJECT_ROOT.joinpath(*self.target_dir, f"{class_name}.py")

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        class_name = _validate_class_name(args["name"], self.suffix)
        target = self.resolve_target(class_name)
        force = bool(args["force"])

        if target.exists() and not force:
            if not ctx.flags.dry_run and not ctx.io.confirm(f"File already exists: {target}. Overwrite?"):
                raise ConsoleError(
                    f"File already exists: {target} (pass --force or --yes to overwrite).",
                    code="conflict",
                    exit_code=ExitCode.CONFLICT,
                )

        content = self.render_source(class_name, args)
        if ctx.flags.dry_run:
            return CommandResult(
                data={"class": class_name, "path": str(target), "overwritten": target.exists()},
                message=f"[dry-run] Would create {target}",
                dry_run=True,
            )

        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return CommandResult(
            data={"class": class_name, "path": str(target)},
            message=f"Created {target}",
        )


class MakeControllerCommand(_BaseMakeCommand):
    name = "make:controller"
    description = "Generate an HTTP Controller inheriting Controller"
    suffix = "Controller"
    target_dir = ("app", "http", "controllers")

    def render_source(self, class_name: str, args: dict[str, Any]) -> str:
        return (
            f'"""HTTP controller `{class_name}`."""\n\n'
            "from __future__ import annotations\n\n"
            "from fastapi import Depends\n"
            "from sqlalchemy.orm import Session\n\n"
            "from app.core.Database import get_db\n"
            "from app.http.controllers.Controller import Controller\n\n\n"
            f"class {class_name}(Controller):\n"
            "    def index(self, db: Session = Depends(get_db)):\n"
            "        return []\n\n"
            "    def store(self, db: Session = Depends(get_db)):\n"
            "        return {}\n\n"
            "    def show(self, id: int, db: Session = Depends(get_db)):\n"
            '        return {"id": id}\n\n'
            "    def update(self, id: int, db: Session = Depends(get_db)):\n"
            '        return {"id": id}\n\n'
            "    def destroy(self, id: int, db: Session = Depends(get_db)):\n"
            '        return {"deleted": id}\n'
        )


class MakeModelCommand(_BaseMakeCommand):
    name = "make:model"
    description = "Generate a SQLAlchemy ORM model inheriting Base"
    suffix = ""
    target_dir = ("app", "models")

    def render_source(self, class_name: str, args: dict[str, Any]) -> str:
        table_name = f"{_to_snake(class_name)}s"
        return (
            f'"""ORM Model `{class_name}`."""\n\n'
            "from __future__ import annotations\n\n"
            "from datetime import datetime\n"
            "from sqlalchemy import DateTime, String\n"
            "from sqlalchemy.orm import Mapped, mapped_column\n\n"
            "from app.core.Database import Base\n"
            "from app.models.Timestamps import now\n\n\n"
            f"class {class_name}(Base):\n"
            f"    __tablename__ = '{table_name}'\n\n"
            "    id: Mapped[int] = mapped_column(primary_key=True)\n"
            "    name: Mapped[str] = mapped_column(String(160))\n"
            "    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)\n"
            "    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)\n"
        )


class MakeMiddlewareCommand(_BaseMakeCommand):
    name = "make:middleware"
    description = "Generate an HTTP Middleware inheriting Middleware"
    suffix = "Middleware"
    target_dir = ("app", "http", "middleware")

    def render_source(self, class_name: str, args: dict[str, Any]) -> str:
        return (
            f'"""HTTP Middleware `{class_name}`."""\n\n'
            "from __future__ import annotations\n\n"
            "from typing import Any\n\n"
            "from fastapi import Request, Response\n\n"
            "from app.http.middleware.Pipeline import Middleware, NextHandler\n\n\n"
            f"class {class_name}(Middleware):\n"
            "    async def handle(self, request: Request, call_next: NextHandler, **options: Any) -> Response:\n"
            "        return await call_next(request)\n"
        )


class MakeRequestCommand(_BaseMakeCommand):
    name = "make:request"
    description = "Generate a FormRequest inheriting FormRequest"
    suffix = "Request"
    target_dir = ("app", "http", "requests")

    def render_source(self, class_name: str, args: dict[str, Any]) -> str:
        return (
            f'"""FormRequest `{class_name}`."""\n\n'
            "from __future__ import annotations\n\n"
            "from app.http.requests.FormRequest import FormRequest\n\n\n"
            f"class {class_name}(FormRequest):\n"
            "    pass\n"
        )


class MakeResourceCommand(_BaseMakeCommand):
    name = "make:resource"
    description = "Generate an API Resource inheriting ApiResource"
    suffix = "Resource"
    target_dir = ("app", "http", "resources")

    def render_source(self, class_name: str, args: dict[str, Any]) -> str:
        return (
            f'"""API Resource `{class_name}`."""\n\n'
            "from __future__ import annotations\n\n"
            "from pydantic import BaseModel, ConfigDict\n\n"
            "from app.http.resources.ApiResource import ApiResource\n\n\n"
            f"class {class_name}Schema(BaseModel):\n"
            "    model_config = ConfigDict(from_attributes=True)\n"
            "    id: int\n\n\n"
            f"class {class_name}(ApiResource[{class_name}Schema]):\n"
            f"    schema = {class_name}Schema\n"
        )


class MakeServiceCommand(_BaseMakeCommand):
    name = "make:service"
    description = "Generate a domain Service class"
    suffix = "Service"
    target_dir = ("app", "services")

    def render_source(self, class_name: str, args: dict[str, Any]) -> str:
        return (
            f'"""Domain service `{class_name}`."""\n\n'
            "from __future__ import annotations\n\n"
            "from sqlalchemy.orm import Session\n\n\n"
            f"class {class_name}:\n"
            "    def execute(self, db: Session) -> dict[str, object]:\n"
            "        return {}\n"
        )


class MakePolicyCommand(_BaseMakeCommand):
    name = "make:policy"
    description = "Generate an Authorization Policy inheriting OwnedResourcePolicy"
    suffix = "Policy"
    target_dir = ("app", "policies")

    def render_source(self, class_name: str, args: dict[str, Any]) -> str:
        return (
            f'"""Authorization Policy `{class_name}`."""\n\n'
            "from __future__ import annotations\n\n"
            "from app.policies.Gate import OwnedResourcePolicy\n\n\n"
            f"class {class_name}(OwnedResourcePolicy):\n"
            '    owner_fields = ("owner_id", "user_id")\n'
        )


class MakeCommandCommand(_BaseMakeCommand):
    name = "make:command"
    description = "Generate a Console Command inheriting Command"
    suffix = "Command"
    target_dir = ("app", "console", "commands")

    def render_source(self, class_name: str, args: dict[str, Any]) -> str:
        cmd_name = _to_snake(class_name.removesuffix("Command")).replace("_", ":")
        return (
            f'"""Console Command `{class_name}`."""\n\n'
            "from __future__ import annotations\n\n"
            "from typing import Any\n\n"
            "from app.console.Command import (\n"
            "    AuthRequirement,\n"
            "    Command,\n"
            "    CommandContext,\n"
            "    CommandResult,\n"
            "    SideEffect,\n"
            ")\n\n\n"
            f"class {class_name}(Command):\n"
            f'    name = "{cmd_name}"\n'
            f'    description = "Execute {cmd_name}"\n'
            '    group = "custom"\n'
            "    auth = AuthRequirement.NONE\n"
            "    side_effect = SideEffect.READ_ONLY\n\n"
            "    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:\n"
            '        return CommandResult(data={}, message="Command executed.")\n'
        )


class MakeNodeCommand(_BaseMakeCommand):
    name = "make:node"
    description = "Generate a Workflow Node inheriting app.workflows.engine.Node"
    suffix = "Node"
    target_dir = ("app", "workflows", "nodes", "core")

    def render_source(self, class_name: str, args: dict[str, Any]) -> str:
        family = _to_snake(class_name.removesuffix("Node"))
        op_name = f"{family}.run"
        return (
            f'"""Workflow Node `{class_name}`."""\n\n'
            "from __future__ import annotations\n\n"
            "from pathlib import Path\n"
            "from typing import Any\n\n"
            "from app.workflows.engine.Node import Node\n\n\n"
            f"class {class_name}(Node):\n"
            f'    family = "{family}"\n'
            '    group = "Custom"\n'
            '    icon = "lucide:workflow"\n'
            "    operations = {\n"
            f'        "{op_name}": {{"label": "{class_name}", "icon": "lucide:workflow", "settings": {{}}}},\n'
            "    }\n\n"
            "    def execute_operation(\n"
            "        self,\n"
            "        operation: str,\n"
            "        node: dict[str, Any],\n"
            "        outputs: dict[str, Any],\n"
            "        source: Path | None,\n"
            "        workdir: Path,\n"
            "    ) -> dict[str, Any]:\n"
            f'        return {{"operation": operation, "ok": True}}\n'
        )


class MakeEventCommand(_BaseMakeCommand):
    name = "make:event"
    description = "Generate a typed immutable domain Event dataclass"
    suffix = "Event"
    target_dir = ("app", "events")

    def render_source(self, class_name: str, args: dict[str, Any]) -> str:
        return (
            f'"""Domain Event `{class_name}`."""\n\n'
            "from __future__ import annotations\n\n"
            "from dataclasses import dataclass, field\n"
            "from datetime import datetime, timezone\n\n\n"
            "@dataclass(frozen=True)\n"
            f"class {class_name}:\n"
            "    occurred_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))\n"
        )


class MakeListenerCommand(_BaseMakeCommand):
    name = "make:listener"
    description = "Generate a typed Event Listener class"
    suffix = "Listener"
    target_dir = ("app", "listeners")

    def render_source(self, class_name: str, args: dict[str, Any]) -> str:
        return (
            f'"""Event Listener `{class_name}`."""\n\n'
            "from __future__ import annotations\n\n"
            "from typing import Any\n\n\n"
            f"class {class_name}:\n"
            "    def handle(self, event: Any) -> None:\n"
            "        _ = event\n"
        )


class MakeJobCommand(_BaseMakeCommand):
    name = "make:job"
    description = "Generate a typed background Job class"
    suffix = "Job"
    target_dir = ("app", "jobs")

    def render_source(self, class_name: str, args: dict[str, Any]) -> str:
        return (
            f'"""Background Job `{class_name}`."""\n\n'
            "from __future__ import annotations\n\n"
            "from typing import Any\n\n\n"
            f"class {class_name}:\n"
            "    def handle(self, **payload: Any) -> dict[str, Any]:\n"
            '        return {"ok": True, "payload": payload}\n'
        )


MAKE_COMMANDS: tuple[type[Command], ...] = (
    MakeControllerCommand,
    MakeModelCommand,
    MakeMiddlewareCommand,
    MakeRequestCommand,
    MakeResourceCommand,
    MakeServiceCommand,
    MakePolicyCommand,
    MakeCommandCommand,
    MakeNodeCommand,
    MakeEventCommand,
    MakeListenerCommand,
    MakeJobCommand,
)

__all__ = [
    "MAKE_COMMANDS",
    "MakeCommandCommand",
    "MakeControllerCommand",
    "MakeEventCommand",
    "MakeJobCommand",
    "MakeListenerCommand",
    "MakeMiddlewareCommand",
    "MakeModelCommand",
    "MakeNodeCommand",
    "MakePolicyCommand",
    "MakeRequestCommand",
    "MakeResourceCommand",
    "MakeServiceCommand",
]
