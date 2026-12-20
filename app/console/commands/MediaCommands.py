"""Media management commands reusing MediaService, StorageManager, and Media helpers."""

from __future__ import annotations

import mimetypes
import shutil
import uuid
from pathlib import Path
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
from app.helpers import Media as media_helper
from app.http.resources.MediaResource import MediaOut
from app.models import MediaAsset, Project
from app.policies.Gate import Gate
from app.services.MediaService import ALLOWED, MediaService
from app.services.storage import Storage, resolve_stored_path, to_portable_path


def _serialize_media(asset: MediaAsset) -> dict[str, Any]:
    return MediaOut.model_validate(asset).model_dump(mode="json")


def _owned_project(db: Any, user: Any, project_id: int, ability: str = "view") -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise ConsoleError(
            f"Project {project_id} not found.",
            code="not_found",
            exit_code=ExitCode.NOT_FOUND,
        )
    Gate.authorize(user, ability, project, message="You are not authorized to access this project.")
    return project


def _owned_media(db: Any, user: Any, media_id: int, ability: str = "view") -> MediaAsset:
    asset = db.get(MediaAsset, media_id)
    if asset is None:
        raise ConsoleError(
            f"Media asset {media_id} not found.",
            code="not_found",
            exit_code=ExitCode.NOT_FOUND,
        )
    project = db.get(Project, asset.project_id)
    if project is None:
        raise ConsoleError(
            f"Parent project for media {media_id} not found.",
            code="not_found",
            exit_code=ExitCode.NOT_FOUND,
        )
    Gate.authorize(user, ability, project, message="You are not authorized to access this media asset.")
    return asset


class MediaListCommand(Command):
    name = "media:list"
    description = "List media assets for an owned project"
    group = "media"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (
        ArgumentSpec(name="project_id", description="Project ID", arg_type=int, required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        service = MediaService()
        with ctx.db_session() as db:
            project = _owned_project(db, user, int(args["project_id"]), "view")
            assets = service.listing(project=project, db=db)
            items = [_serialize_media(a) for a in assets]
        return CommandResult(data=items, message=f"Found {len(items)} media asset(s) in project #{project.id}.")

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        items = result.data or []
        if not items:
            io.info("No media assets found.")
            return
        io.table(
            ["ID", "NAME", "KIND", "MIME", "BYTES"],
            [[m["id"], m["name"], m["kind"], m["mime"], m["size_bytes"]] for m in items],
        )


class MediaImportCommand(Command):
    name = "media:import"
    description = "Import a local media file into a project using StorageManager"
    group = "media"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="project_id", description="Target project ID", arg_type=int, required=True),
        ArgumentSpec(name="source_path", description="Local file path to import", required=True),
    )
    options = (
        OptionSpec(name="name", description="Optional display name override", default=""),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        src = Path(args["source_path"]).expanduser().resolve()
        if not src.is_file():
            raise ConsoleError(f"Source file not found: {src}", code="not_found", exit_code=ExitCode.NOT_FOUND)
        size = src.stat().st_size
        if size <= 0:
            raise ConsoleError("Cannot import an empty file.", code="validation_error", exit_code=ExitCode.VALIDATION_ERROR)

        max_bytes = ctx.settings.max_upload_mb * 1024 * 1024
        if size > max_bytes:
            raise ConsoleError(
                f"File exceeds {ctx.settings.max_upload_mb} MB limit.",
                code="validation_error",
                exit_code=ExitCode.VALIDATION_ERROR,
            )

        mime, _ = mimetypes.guess_type(str(src))
        mime = (mime or "").lower()
        if mime not in ALLOWED:
            raise ConsoleError(
                f"Unsupported media MIME type '{mime or 'unknown'}'. "
                "Supported formats: MP4, WebM, MOV, MKV, M4V, JPG, PNG, WebP, MP3, WAV, OGG, M4A.",
                code="validation_error",
                exit_code=ExitCode.VALIDATION_ERROR,
            )
        kind, extension = ALLOWED[mime]
        display_name = (args["name"] or src.name).strip()[:255]

        with ctx.db_session() as db:
            project = _owned_project(db, user, int(args["project_id"]), "update")
            if ctx.flags.dry_run:
                return CommandResult(
                    data={
                        "project_id": project.id,
                        "name": display_name,
                        "kind": kind,
                        "mime": mime,
                        "size_bytes": size,
                    },
                    message=f"[dry-run] Would import '{display_name}' ({kind}, {size} bytes) into project #{project.id}.",
                    dry_run=True,
                )

            disk = Storage.disk("projects")
            rel_key = f"{int(project.owner_id)}/{int(project.id)}/{uuid.uuid4().hex}{extension}"
            dest = disk.path(rel_key)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)

            asset = MediaAsset(
                project_id=project.id,
                name=display_name,
                kind=kind,
                mime=mime,
                disk_path=to_portable_path(dest),
                size_bytes=size,
            )
            try:
                db.add(asset)
                db.commit()
                db.refresh(asset)
            except Exception:
                dest.unlink(missing_ok=True)
                raise
            serialized = _serialize_media(asset)
        return CommandResult(
            data=serialized,
            message=f"Imported media #{serialized['id']}: {serialized['name']} ({serialized['size_bytes']} bytes)",
        )


class MediaProbeCommand(Command):
    name = "media:probe"
    description = "Inspect media metadata using FFprobe (by owned media ID or local file path)"
    group = "media"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.READ_ONLY
    arguments = (
        ArgumentSpec(name="target", description="Media asset ID or local file path", required=True),
    )
    options = (
        OptionSpec(name="mode", description="Inspection mode (quick or standard)", default="standard", choices=("quick", "standard")),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        raw_target = str(args["target"]).strip()
        if raw_target.isdigit():
            user = ctx.require_user()
            with ctx.db_session() as db:
                asset = _owned_media(db, user, int(raw_target), "view")
                path = resolve_stored_path(asset.disk_path)
        else:
            path = Path(raw_target).expanduser().resolve()
        if not path.is_file():
            raise ConsoleError(f"Media file not found: {path}", code="not_found", exit_code=ExitCode.NOT_FOUND)
        info = media_helper.probe(path, mode=args["mode"])
        return CommandResult(
            data=info,
            message=f"Probed {path.name}: {info.get('width', 0)}x{info.get('height', 0)}, {info.get('duration', 0)}s",
        )


class MediaConvertCommand(Command):
    name = "media:convert"
    description = "Convert a media asset or local file using shared FFmpeg helper"
    group = "media"
    auth = AuthRequirement.NONE
    side_effect = SideEffect.WRITE_LOCAL
    arguments = (
        ArgumentSpec(name="source", description="Owned media ID or local source path", required=True),
        ArgumentSpec(name="destination", description="Target output file path", required=True),
    )
    options = (
        OptionSpec(name="video-codec", description="Optional FFmpeg video codec (e.g. libx264)", default=""),
        OptionSpec(name="audio-codec", description="Optional FFmpeg audio codec (e.g. aac)", default=""),
        OptionSpec(name="overwrite", description="Overwrite destination if it exists", is_flag=True, default=False),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        raw_source = str(args["source"]).strip()
        if raw_source.isdigit():
            user = ctx.require_user()
            with ctx.db_session() as db:
                asset = _owned_media(db, user, int(raw_source), "view")
                src_path = resolve_stored_path(asset.disk_path)
        else:
            src_path = Path(raw_source).expanduser().resolve()

        if not src_path.is_file():
            raise ConsoleError(f"Source media file not found: {src_path}", code="not_found", exit_code=ExitCode.NOT_FOUND)

        dst_path = Path(args["destination"]).expanduser().resolve()
        if dst_path.exists() and not args["overwrite"]:
            raise ConsoleError(
                f"Destination already exists: {dst_path} (pass --overwrite to replace).",
                code="conflict",
                exit_code=ExitCode.CONFLICT,
            )

        ffmpeg_cmd = ["ffmpeg", "-y" if args["overwrite"] else "-n", "-i", str(src_path)]
        if args["video_codec"]:
            ffmpeg_cmd.extend(["-c:v", args["video_codec"]])
        if args["audio_codec"]:
            ffmpeg_cmd.extend(["-c:a", args["audio_codec"]])
        ffmpeg_cmd.append(str(dst_path))

        if ctx.flags.dry_run:
            return CommandResult(
                data={"source": str(src_path), "destination": str(dst_path), "command": ffmpeg_cmd},
                message=f"[dry-run] Would convert {src_path.name} -> {dst_path}",
                dry_run=True,
            )

        dst_path.parent.mkdir(parents=True, exist_ok=True)
        media_helper.tool(*ffmpeg_cmd, timeout=600)
        return CommandResult(
            data={"source": str(src_path), "destination": str(dst_path), "size_bytes": dst_path.stat().st_size},
            message=f"Converted {src_path.name} -> {dst_path}",
        )


class MediaDownloadCommand(Command):
    name = "media:download"
    description = "Export an owned media asset to a local destination path"
    group = "media"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_LOCAL
    arguments = (
        ArgumentSpec(name="media_id", description="Owned media asset ID", arg_type=int, required=True),
        ArgumentSpec(name="destination", description="Target file or directory path", required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            asset = _owned_media(db, user, int(args["media_id"]), "view")
            src = resolve_stored_path(asset.disk_path)
            if not src.is_file():
                raise ConsoleError("Stored media file is missing on disk.", code="not_found", exit_code=ExitCode.NOT_FOUND)
            dst = Path(args["destination"]).expanduser().resolve()
            if dst.is_dir():
                dst = dst / asset.name
            if ctx.flags.dry_run:
                return CommandResult(
                    data={"media_id": asset.id, "destination": str(dst), "size_bytes": asset.size_bytes},
                    message=f"[dry-run] Would export media #{asset.id} to {dst}",
                    dry_run=True,
                )
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            return CommandResult(
                data={"media_id": asset.id, "name": asset.name, "destination": str(dst), "size_bytes": dst.stat().st_size},
                message=f"Exported media #{asset.id} ({asset.name}) -> {dst}",
            )


class MediaDeleteCommand(Command):
    name = "media:delete"
    description = "Delete an owned media asset using MediaService (destructive; requires confirmation)"
    group = "media"
    auth = AuthRequirement.USER
    side_effect = SideEffect.DESTRUCTIVE
    requires_confirmation = True
    arguments = (
        ArgumentSpec(name="media_id", description="Owned media asset ID", arg_type=int, required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        service = MediaService()
        with ctx.db_session() as db:
            asset = _owned_media(db, user, int(args["media_id"]), "delete")
            info = {"id": asset.id, "name": asset.name, "project_id": asset.project_id}
            if ctx.flags.dry_run:
                return CommandResult(
                    data=info,
                    message=f"[dry-run] Would delete media #{asset.id}: {asset.name}",
                    dry_run=True,
                )
            service.delete_media(media_id=asset.id, db=db, user=user)
        return CommandResult(data={"deleted": info["id"], "name": info["name"]}, message=f"Deleted media #{info['id']}.")


MEDIA_COMMANDS: tuple[type[Command], ...] = (
    MediaListCommand,
    MediaImportCommand,
    MediaProbeCommand,
    MediaConvertCommand,
    MediaDownloadCommand,
    MediaDeleteCommand,
)

__all__ = [
    "MEDIA_COMMANDS",
    "MediaConvertCommand",
    "MediaDeleteCommand",
    "MediaDownloadCommand",
    "MediaImportCommand",
    "MediaListCommand",
    "MediaProbeCommand",
]
