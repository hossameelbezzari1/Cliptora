"""Project management commands reusing ProjectsService and ProjectPolicy."""

from __future__ import annotations

from typing import Any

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
from app.http.requests.ProjectRequest import ProjectIn
from app.http.resources.ProjectResource import ProjectOut
from app.models import Project
from app.policies.Gate import Gate
from app.services.ProjectsService import ProjectsService


def _serialize_project(project: Project) -> dict[str, Any]:
    return ProjectOut.model_validate(project).model_dump(mode="json")


def _load_authorized_project(db: Any, user: Any, project_id: int, ability: str) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise ConsoleError(
            f"Project {project_id} not found.",
            code="not_found",
            exit_code=ExitCode.NOT_FOUND,
        )
    Gate.authorize(user, ability, project, message="You are not authorized to access this project.")
    return project


class ProjectListCommand(Command):
    name = "project:list"
    description = "List projects owned by the authorized user"
    group = "projects"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        service = ProjectsService()
        with ctx.db_session() as db:
            projects = service.listing(db=db, user=user)
            items = [_serialize_project(p) for p in projects]
        return CommandResult(data=items, message=f"Found {len(items)} project(s).")

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        items = result.data or []
        if not items:
            io.info("No projects found.")
            return
        io.table(
            ["ID", "NAME", "RESOLUTION", "FPS", "REVISION"],
            [[p["id"], p["name"], f"{p['width']}x{p['height']}", p["fps"], p["revision"]] for p in items],
        )


class ProjectCreateCommand(Command):
    name = "project:create"
    description = "Create a new video project using ProjectsService"
    group = "projects"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="name", description="Project display name", required=True),
    )
    options = (
        OptionSpec(name="width", description="Canvas width in pixels", option_type=int, default=1920),
        OptionSpec(name="height", description="Canvas height in pixels", option_type=int, default=1080),
        OptionSpec(name="fps", description="Frames per second", option_type=int, default=30),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        payload = ProjectIn(
            name=args["name"],
            width=int(args["width"]),
            height=int(args["height"]),
            fps=int(args["fps"]),
        )
        if ctx.flags.dry_run:
            return CommandResult(
                data=payload.model_dump(),
                message=f"[dry-run] Would create project '{payload.name}' ({payload.width}x{payload.height} @ {payload.fps}fps).",
                dry_run=True,
            )
        service = ProjectsService()
        with ctx.db_session() as db:
            project = service.create(data=payload, db=db, user=user)
            serialized = _serialize_project(project)
        return CommandResult(
            data=serialized,
            message=f"Created project #{serialized['id']}: {serialized['name']}",
        )


class ProjectShowCommand(Command):
    name = "project:show"
    description = "Show details of a single owned project"
    group = "projects"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (
        ArgumentSpec(name="project_id", description="Project ID", arg_type=int, required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        service = ProjectsService()
        with ctx.db_session() as db:
            project = _load_authorized_project(db, user, int(args["project_id"]), "view")
            loaded = service.get(project=project)
            serialized = _serialize_project(loaded)
        return CommandResult(data=serialized, message=f"Project #{serialized['id']}: {serialized['name']}")

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        data = result.data or {}
        for key, value in data.items():
            io.info(f"  {key:<14} {value}")


class ProjectUpdateCommand(Command):
    name = "project:update"
    description = "Update an existing owned project's name, resolution, or FPS"
    group = "projects"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="project_id", description="Project ID", arg_type=int, required=True),
    )
    options = (
        OptionSpec(name="name", description="Updated project name", default=None),
        OptionSpec(name="width", description="Updated canvas width", option_type=int, default=None),
        OptionSpec(name="height", description="Updated canvas height", option_type=int, default=None),
        OptionSpec(name="fps", description="Updated frames per second", option_type=int, default=None),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        service = ProjectsService()
        with ctx.db_session() as db:
            project = _load_authorized_project(db, user, int(args["project_id"]), "update")
            payload = ProjectIn(
                name=args["name"] if args["name"] is not None else project.name,
                width=int(args["width"]) if args["width"] is not None else project.width,
                height=int(args["height"]) if args["height"] is not None else project.height,
                fps=int(args["fps"]) if args["fps"] is not None else project.fps,
            )
            if ctx.flags.dry_run:
                return CommandResult(
                    data={"id": project.id, **payload.model_dump()},
                    message=f"[dry-run] Would update project #{project.id}.",
                    dry_run=True,
                )
            updated = service.update(data=payload, project=project, db=db)
            serialized = _serialize_project(updated)
        return CommandResult(data=serialized, message=f"Updated project #{serialized['id']}: {serialized['name']}")


class ProjectDuplicateCommand(Command):
    name = "project:duplicate"
    description = "Duplicate an existing owned project"
    group = "projects"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="project_id", description="Source project ID", arg_type=int, required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        service = ProjectsService()
        with ctx.db_session() as db:
            project = _load_authorized_project(db, user, int(args["project_id"]), "view")
            if ctx.flags.dry_run:
                return CommandResult(
                    data={"source_id": project.id, "clone_name": f"{project.name} (copy)"[:160]},
                    message=f"[dry-run] Would duplicate project #{project.id}.",
                    dry_run=True,
                )
            clone = service.duplicate(project=project, db=db)
            serialized = _serialize_project(clone)
        return CommandResult(
            data=serialized,
            message=f"Duplicated project #{project.id} -> #{serialized['id']}: {serialized['name']}",
        )


class ProjectDeleteCommand(Command):
    name = "project:delete"
    description = "Permanently delete an owned project (destructive; requires confirmation)"
    group = "projects"
    auth = AuthRequirement.USER
    side_effect = SideEffect.DESTRUCTIVE
    requires_confirmation = True
    arguments = (
        ArgumentSpec(name="project_id", description="Project ID to delete", arg_type=int, required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        service = ProjectsService()
        with ctx.db_session() as db:
            project = _load_authorized_project(db, user, int(args["project_id"]), "delete")
            info = {"id": project.id, "name": project.name}
            if ctx.flags.dry_run:
                return CommandResult(
                    data=info,
                    message=f"[dry-run] Would delete project #{project.id}: {project.name}",
                    dry_run=True,
                )
            service.remove(project=project, db=db)
        return CommandResult(data={"deleted": info["id"], "name": info["name"]}, message=f"Deleted project #{info['id']}.")


PROJECT_COMMANDS: tuple[type[Command], ...] = (
    ProjectListCommand,
    ProjectCreateCommand,
    ProjectShowCommand,
    ProjectUpdateCommand,
    ProjectDuplicateCommand,
    ProjectDeleteCommand,
)

__all__ = [
    "PROJECT_COMMANDS",
    "ProjectCreateCommand",
    "ProjectDeleteCommand",
    "ProjectDuplicateCommand",
    "ProjectListCommand",
    "ProjectShowCommand",
    "ProjectUpdateCommand",
]
