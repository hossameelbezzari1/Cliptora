"""Video editor timeline control commands reusing TimelineService and React-compatible schemas.

All mutations validate through `TimelineIn` / `TrackIn` / `ClipIn` / `ClipProperties`
and persist via `TimelineService.put()` so changes stay 100% compatible with the React editor.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from uuid import uuid4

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
from app.http.requests.TimelineRequest import ClipIn, ClipProperties, TimelineIn, TrackIn
from app.models import MediaAsset, Project
from app.policies.Gate import Gate
from app.services.TimelineService import TimelineService
from app.services.storage import resolve_stored_path


def _owned_project(db: Any, user: Any, project_id: int, ability: str = "view") -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise ConsoleError(f"Project {project_id} not found.", code="not_found", exit_code=ExitCode.NOT_FOUND)
    Gate.authorize(user, ability, project, message="You are not authorized to access this project.")
    return project


def _load_timeline_model(db: Any, project: Project) -> TimelineIn:
    raw = TimelineService().get(project=project, db=db)
    return TimelineIn.model_validate(raw)


def _save_timeline_model(db: Any, project: Project, timeline: TimelineIn, *, dry_run: bool) -> dict[str, Any]:
    if dry_run:
        return timeline.model_dump(mode="json")
    return TimelineService().put(data=timeline, project=project, db=db)


def _find_track(timeline: TimelineIn, track_ref: str) -> TrackIn:
    for track in timeline.tracks:
        if track.client_id == track_ref or track.name.lower() == track_ref.lower():
            return track
    if track_ref.isdigit():
        idx = int(track_ref)
        for track in timeline.tracks:
            if track.position == idx:
                return track
    raise ConsoleError(
        f"Track '{track_ref}' not found (match by client_id, name, or position).",
        code="not_found",
        exit_code=ExitCode.NOT_FOUND,
    )


def _find_clip(timeline: TimelineIn, clip_id: str) -> tuple[TrackIn, ClipIn]:
    for track in timeline.tracks:
        for clip in track.clips:
            if clip.client_id == clip_id:
                return track, clip
    raise ConsoleError(f"Clip '{clip_id}' not found on timeline.", code="not_found", exit_code=ExitCode.NOT_FOUND)


class TimelineShowCommand(Command):
    name = "timeline:show"
    description = "Inspect a project's timeline tracks, clips, and revision"
    group = "timeline"
    auth = AuthRequirement.USER
    side_effect = SideEffect.READ_ONLY
    arguments = (
        ArgumentSpec(name="project_id", description="Project ID", arg_type=int, required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            project = _owned_project(db, user, int(args["project_id"]), "view")
            data = TimelineService().get(project=project, db=db)
        return CommandResult(
            data=data,
            message=f"Project #{project.id} timeline (revision {data['revision']}, {len(data['tracks'])} track(s)).",
        )

    def format_human(self, result: CommandResult, io: ConsoleIO) -> None:
        data = result.data or {}
        io.info(f"Timeline Revision: {data.get('revision')}")
        for track in data.get("tracks", []):
            flags = []
            if track.get("hidden"):
                flags.append("hidden")
            if track.get("muted"):
                flags.append("muted")
            if track.get("locked"):
                flags.append("locked")
            flag_str = f" [{', '.join(flags)}]" if flags else ""
            io.info(f"  Track #{track['position']} ({track['client_id']}): {track['name']} ({track['type']}){flag_str}")
            for clip in track.get("clips", []):
                io.info(
                    f"    - [{clip['client_id']}] {clip['name']} ({clip['type']}) "
                    f"{clip['start']}s -> {clip['start'] + clip['duration']:.2f}s (dur={clip['duration']}s)"
                )


class TimelineTrackAddCommand(Command):
    name = "timeline:track:add"
    description = "Add a new track to a project timeline"
    group = "timeline"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="project_id", description="Project ID", arg_type=int, required=True),
        ArgumentSpec(name="name", description="Track name", required=True),
    )
    options = (
        OptionSpec(name="type", description="Track type", default="mixed", choices=("mixed", "video", "audio", "text")),
        OptionSpec(name="position", description="Optional track position", option_type=int, default=None),
        OptionSpec(name="color", description="Background hex color (#RRGGBB)", default="#101214"),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            project = _owned_project(db, user, int(args["project_id"]), "update")
            timeline = _load_timeline_model(db, project)
            pos = int(args["position"]) if args["position"] is not None else len(timeline.tracks)
            new_track = TrackIn(
                client_id=str(uuid4()),
                name=args["name"],
                type=args["type"],
                position=pos,
                background_color=args["color"],
            )
            timeline.tracks.append(new_track)
            saved = _save_timeline_model(db, project, timeline, dry_run=ctx.flags.dry_run)
        return CommandResult(
            data={"track": new_track.model_dump(mode="json"), "revision": saved["revision"]},
            message=f"Added track '{new_track.name}' ({new_track.client_id}).",
            dry_run=ctx.flags.dry_run,
        )


class TimelineTrackRemoveCommand(Command):
    name = "timeline:track:remove"
    description = "Remove a track and its clips from a project timeline (destructive)"
    group = "timeline"
    auth = AuthRequirement.USER
    side_effect = SideEffect.DESTRUCTIVE
    requires_confirmation = True
    arguments = (
        ArgumentSpec(name="project_id", description="Project ID", arg_type=int, required=True),
        ArgumentSpec(name="track", description="Track client_id, name, or position", required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            project = _owned_project(db, user, int(args["project_id"]), "update")
            timeline = _load_timeline_model(db, project)
            target = _find_track(timeline, args["track"])
            timeline.tracks = [t for t in timeline.tracks if t.client_id != target.client_id]
            for idx, track in enumerate(timeline.tracks):
                track.position = idx
            saved = _save_timeline_model(db, project, timeline, dry_run=ctx.flags.dry_run)
        return CommandResult(
            data={"removed_track_id": target.client_id, "revision": saved["revision"]},
            message=f"Removed track '{target.name}' ({target.client_id}).",
            dry_run=ctx.flags.dry_run,
        )


class TimelineTrackRenameCommand(Command):
    name = "timeline:track:rename"
    description = "Rename a track on a project timeline"
    group = "timeline"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="project_id", description="Project ID", arg_type=int, required=True),
        ArgumentSpec(name="track", description="Track client_id, name, or position", required=True),
        ArgumentSpec(name="new_name", description="New track name", required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            project = _owned_project(db, user, int(args["project_id"]), "update")
            timeline = _load_timeline_model(db, project)
            target = _find_track(timeline, args["track"])
            old_name = target.name
            target.name = args["new_name"]
            saved = _save_timeline_model(db, project, timeline, dry_run=ctx.flags.dry_run)
        return CommandResult(
            data={"track_id": target.client_id, "old_name": old_name, "name": target.name, "revision": saved["revision"]},
            message=f"Renamed track '{old_name}' -> '{target.name}'.",
            dry_run=ctx.flags.dry_run,
        )


class TimelineClipAddCommand(Command):
    name = "timeline:clip:add"
    description = "Add a video, image, audio, text, or shape clip to a timeline track"
    group = "timeline"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="project_id", description="Project ID", arg_type=int, required=True),
        ArgumentSpec(name="track", description="Track client_id, name, or position", required=True),
    )
    options = (
        OptionSpec(name="name", description="Clip name", required=True),
        OptionSpec(name="type", description="Clip type", default="text", choices=("video", "image", "audio", "text")),
        OptionSpec(name="start", description="Start time in seconds", option_type=float, default=0.0),
        OptionSpec(name="duration", description="Duration in seconds", option_type=float, default=5.0),
        OptionSpec(name="source-offset", description="Source media offset in seconds", option_type=float, default=0.0),
        OptionSpec(name="media-id", description="Media asset ID (required for video/image/audio)", option_type=int, default=None),
        OptionSpec(name="text", description="Text content (for text clips)", default=None),
        OptionSpec(name="shape", description="Optional shape_kind (e.g. rectangle, circle, line)", default=None),
        OptionSpec(name="color", description="Clip hex color (#RRGGBB)", default="#5bff93"),
        OptionSpec(name="volume", description="Audio volume (0.0 to 1.0)", option_type=float, default=1.0),
        OptionSpec(name="muted", description="Mute clip audio", is_flag=True, default=False),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            project = _owned_project(db, user, int(args["project_id"]), "update")
            timeline = _load_timeline_model(db, project)
            track = _find_track(timeline, args["track"])
            props = ClipProperties(
                volume=float(args["volume"]),
                audio_muted=bool(args["muted"]),
                shape_kind=args["shape"],
            )
            clip = ClipIn(
                client_id=str(uuid4()),
                name=args["name"],
                type=args["type"],
                start=float(args["start"]),
                duration=float(args["duration"]),
                source_offset=float(args["source_offset"]),
                media_id=args["media_id"],
                text=args["text"],
                color=args["color"],
                props=props,
            )
            track.clips.append(clip)
            saved = _save_timeline_model(db, project, timeline, dry_run=ctx.flags.dry_run)
        return CommandResult(
            data={"clip": clip.model_dump(mode="json"), "track_id": track.client_id, "revision": saved["revision"]},
            message=f"Added {clip.type} clip '{clip.name}' ({clip.client_id}) at {clip.start}s.",
            dry_run=ctx.flags.dry_run,
        )


class TimelineClipMoveCommand(Command):
    name = "timeline:clip:move"
    description = "Move a clip to a new start time and optionally another track"
    group = "timeline"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="project_id", description="Project ID", arg_type=int, required=True),
        ArgumentSpec(name="clip_id", description="Clip client_id", required=True),
    )
    options = (
        OptionSpec(name="start", description="New start time in seconds", option_type=float, required=True),
        OptionSpec(name="track", description="Optional target track client_id, name, or position", default=None),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            project = _owned_project(db, user, int(args["project_id"]), "update")
            timeline = _load_timeline_model(db, project)
            src_track, clip = _find_clip(timeline, args["clip_id"])
            clip.start = float(args["start"])
            target_track = src_track
            if args["track"] is not None:
                target_track = _find_track(timeline, args["track"])
                if target_track.client_id != src_track.client_id:
                    src_track.clips = [c for c in src_track.clips if c.client_id != clip.client_id]
                    target_track.clips.append(clip)
            saved = _save_timeline_model(db, project, timeline, dry_run=ctx.flags.dry_run)
        return CommandResult(
            data={"clip_id": clip.client_id, "start": clip.start, "track_id": target_track.client_id, "revision": saved["revision"]},
            message=f"Moved clip '{clip.name}' to {clip.start}s on track '{target_track.name}'.",
            dry_run=ctx.flags.dry_run,
        )


class TimelineClipTrimCommand(Command):
    name = "timeline:clip:trim"
    description = "Trim a clip's duration and/or source offset"
    group = "timeline"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="project_id", description="Project ID", arg_type=int, required=True),
        ArgumentSpec(name="clip_id", description="Clip client_id", required=True),
    )
    options = (
        OptionSpec(name="duration", description="New duration in seconds", option_type=float, default=None),
        OptionSpec(name="source-offset", description="New source_offset in seconds", option_type=float, default=None),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            project = _owned_project(db, user, int(args["project_id"]), "update")
            timeline = _load_timeline_model(db, project)
            _, clip = _find_clip(timeline, args["clip_id"])
            if args["duration"] is not None:
                clip.duration = float(args["duration"])
            if args["source_offset"] is not None:
                clip.source_offset = float(args["source_offset"])
            saved = _save_timeline_model(db, project, timeline, dry_run=ctx.flags.dry_run)
        return CommandResult(
            data={"clip_id": clip.client_id, "duration": clip.duration, "source_offset": clip.source_offset, "revision": saved["revision"]},
            message=f"Trimmed clip '{clip.name}' (duration={clip.duration}s, source_offset={clip.source_offset}s).",
            dry_run=ctx.flags.dry_run,
        )


class TimelineClipSplitCommand(Command):
    name = "timeline:clip:split"
    description = "Split a clip at a timeline timestamp into two consecutive clips"
    group = "timeline"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="project_id", description="Project ID", arg_type=int, required=True),
        ArgumentSpec(name="clip_id", description="Clip client_id", required=True),
    )
    options = (
        OptionSpec(name="at", description="Timeline timestamp (seconds) where the split occurs", option_type=float, required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        split_at = float(args["at"])
        with ctx.db_session() as db:
            project = _owned_project(db, user, int(args["project_id"]), "update")
            timeline = _load_timeline_model(db, project)
            track, clip = _find_clip(timeline, args["clip_id"])
            if not (clip.start < split_at < clip.start + clip.duration):
                raise ConsoleError(
                    f"Split point {split_at}s must be strictly inside clip bounds ({clip.start}s..{clip.start + clip.duration}s).",
                    code="validation_error",
                    exit_code=ExitCode.VALIDATION_ERROR,
                )
            first_duration = round(split_at - clip.start, 6)
            second_duration = round(clip.duration - first_duration, 6)
            clip.duration = first_duration
            second_clip = clip.model_copy(
                deep=True,
                update={
                    "client_id": str(uuid4()),
                    "name": f"{clip.name} (part 2)"[:160],
                    "start": split_at,
                    "duration": second_duration,
                    "source_offset": round(clip.source_offset + first_duration, 6),
                },
            )
            track.clips.append(second_clip)
            saved = _save_timeline_model(db, project, timeline, dry_run=ctx.flags.dry_run)
        return CommandResult(
            data={
                "left_clip_id": clip.client_id,
                "right_clip_id": second_clip.client_id,
                "split_at": split_at,
                "revision": saved["revision"],
            },
            message=f"Split clip at {split_at}s -> created {second_clip.client_id}.",
            dry_run=ctx.flags.dry_run,
        )


class TimelineClipRemoveCommand(Command):
    name = "timeline:clip:remove"
    description = "Remove a clip from a project timeline (destructive)"
    group = "timeline"
    auth = AuthRequirement.USER
    side_effect = SideEffect.DESTRUCTIVE
    requires_confirmation = True
    arguments = (
        ArgumentSpec(name="project_id", description="Project ID", arg_type=int, required=True),
        ArgumentSpec(name="clip_id", description="Clip client_id", required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            project = _owned_project(db, user, int(args["project_id"]), "update")
            timeline = _load_timeline_model(db, project)
            track, clip = _find_clip(timeline, args["clip_id"])
            track.clips = [c for c in track.clips if c.client_id != clip.client_id]
            saved = _save_timeline_model(db, project, timeline, dry_run=ctx.flags.dry_run)
        return CommandResult(
            data={"removed_clip_id": clip.client_id, "revision": saved["revision"]},
            message=f"Removed clip '{clip.name}' ({clip.client_id}).",
            dry_run=ctx.flags.dry_run,
        )


class TimelineClipUpdateCommand(Command):
    name = "timeline:clip:update"
    description = "Update clip properties (transform, audio volume/mute, text, shape, lock, duration)"
    group = "timeline"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="project_id", description="Project ID", arg_type=int, required=True),
        ArgumentSpec(name="clip_id", description="Clip client_id", required=True),
    )
    options = (
        OptionSpec(name="name", description="Updated clip name", default=None),
        OptionSpec(name="start", description="Updated start time", option_type=float, default=None),
        OptionSpec(name="duration", description="Updated duration", option_type=float, default=None),
        OptionSpec(name="text", description="Updated text content", default=None),
        OptionSpec(name="shape", description="Updated shape_kind", default=None),
        OptionSpec(name="x", description="Transform X position", option_type=float, default=None),
        OptionSpec(name="y", description="Transform Y position", option_type=float, default=None),
        OptionSpec(name="width", description="Transform width %", option_type=float, default=None),
        OptionSpec(name="height", description="Transform height %", option_type=float, default=None),
        OptionSpec(name="scale", description="Transform scale", option_type=float, default=None),
        OptionSpec(name="rotation", description="Transform rotation degrees", option_type=float, default=None),
        OptionSpec(name="opacity", description="Opacity (0.0 to 1.0)", option_type=float, default=None),
        OptionSpec(name="volume", description="Audio volume (0.0 to 1.0)", option_type=float, default=None),
        OptionSpec(name="muted", description="Set audio muted (true/false)", option_type=bool, default=None),
        OptionSpec(name="locked", description="Set clip locked (true/false)", option_type=bool, default=None),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            project = _owned_project(db, user, int(args["project_id"]), "update")
            timeline = _load_timeline_model(db, project)
            _, clip = _find_clip(timeline, args["clip_id"])
            for field_name in ("name", "start", "duration", "text", "locked"):
                if args[field_name] is not None:
                    setattr(clip, field_name, args[field_name])
            prop_map = {
                "shape": "shape_kind",
                "x": "x",
                "y": "y",
                "width": "width",
                "height": "height",
                "scale": "scale",
                "rotation": "rotation",
                "opacity": "opacity",
                "volume": "volume",
                "muted": "audio_muted",
            }
            for opt_key, prop_key in prop_map.items():
                if args[opt_key] is not None:
                    setattr(clip.props, prop_key, args[opt_key])
            saved = _save_timeline_model(db, project, timeline, dry_run=ctx.flags.dry_run)
        return CommandResult(
            data={"clip": clip.model_dump(mode="json"), "revision": saved["revision"]},
            message=f"Updated clip '{clip.name}' ({clip.client_id}).",
            dry_run=ctx.flags.dry_run,
        )


class TimelineClipEffectAddCommand(Command):
    name = "timeline:clip:effect:add"
    description = "Attach an effect or transition entry to a clip's effect_stack"
    group = "timeline"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="project_id", description="Project ID", arg_type=int, required=True),
        ArgumentSpec(name="clip_id", description="Clip client_id", required=True),
        ArgumentSpec(name="effect_type", description="Effect or transition identifier (e.g. fade_in, blur, crossfade)", required=True),
    )
    options = (
        OptionSpec(name="params", description="JSON object of effect parameters", option_type=dict, default={}),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            project = _owned_project(db, user, int(args["project_id"]), "update")
            timeline = _load_timeline_model(db, project)
            _, clip = _find_clip(timeline, args["clip_id"])
            entry = {"id": str(uuid4()), "type": args["effect_type"], "params": args["params"] or {}}
            clip.props.effect_stack.append(entry)
            saved = _save_timeline_model(db, project, timeline, dry_run=ctx.flags.dry_run)
        return CommandResult(
            data={"clip_id": clip.client_id, "effect": entry, "revision": saved["revision"]},
            message=f"Added effect '{args['effect_type']}' to clip {clip.client_id}.",
            dry_run=ctx.flags.dry_run,
        )


class TimelineClipAnimationAddCommand(Command):
    name = "timeline:clip:animation:add"
    description = "Attach an animation keyframe/preset entry to a clip's animation_stack"
    group = "timeline"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="project_id", description="Project ID", arg_type=int, required=True),
        ArgumentSpec(name="clip_id", description="Clip client_id", required=True),
        ArgumentSpec(name="animation_type", description="Animation preset or property (e.g. zoom_in, slide_up)", required=True),
    )
    options = (
        OptionSpec(name="duration", description="Animation duration in seconds", option_type=float, default=0.5),
        OptionSpec(name="params", description="JSON object of animation parameters", option_type=dict, default={}),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            project = _owned_project(db, user, int(args["project_id"]), "update")
            timeline = _load_timeline_model(db, project)
            _, clip = _find_clip(timeline, args["clip_id"])
            entry = {
                "id": str(uuid4()),
                "type": args["animation_type"],
                "duration": float(args["duration"]),
                "params": args["params"] or {},
            }
            clip.props.animation_stack.append(entry)
            saved = _save_timeline_model(db, project, timeline, dry_run=ctx.flags.dry_run)
        return CommandResult(
            data={"clip_id": clip.client_id, "animation": entry, "revision": saved["revision"]},
            message=f"Added animation '{args['animation_type']}' to clip {clip.client_id}.",
            dry_run=ctx.flags.dry_run,
        )


class TimelineSubtitleAddCommand(Command):
    name = "timeline:subtitle:add"
    description = "Add a timed subtitle clip on a dedicated text track"
    group = "timeline"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_DATABASE
    arguments = (
        ArgumentSpec(name="project_id", description="Project ID", arg_type=int, required=True),
        ArgumentSpec(name="text", description="Subtitle text", required=True),
    )
    options = (
        OptionSpec(name="start", description="Start time in seconds", option_type=float, default=0.0),
        OptionSpec(name="duration", description="Duration in seconds", option_type=float, default=3.0),
        OptionSpec(name="track", description="Optional target track name/id (defaults to Subtitles track)", default="Subtitles"),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        with ctx.db_session() as db:
            project = _owned_project(db, user, int(args["project_id"]), "update")
            timeline = _load_timeline_model(db, project)
            track_name = args["track"] or "Subtitles"
            target_track = next(
                (t for t in timeline.tracks if t.client_id == track_name or t.name.lower() == track_name.lower()),
                None,
            )
            if target_track is None:
                target_track = TrackIn(
                    client_id=str(uuid4()),
                    name=track_name,
                    type="text",
                    position=len(timeline.tracks),
                )
                timeline.tracks.append(target_track)
            clip = ClipIn(
                client_id=str(uuid4()),
                name=f"Subtitle: {args['text'][:32]}",
                type="text",
                start=float(args["start"]),
                duration=float(args["duration"]),
                text=args["text"],
                color="#f59e0b",
            )
            target_track.clips.append(clip)
            saved = _save_timeline_model(db, project, timeline, dry_run=ctx.flags.dry_run)
        return CommandResult(
            data={"clip": clip.model_dump(mode="json"), "track_id": target_track.client_id, "revision": saved["revision"]},
            message=f"Added subtitle at {clip.start}s ({clip.duration}s) on track '{target_track.name}'.",
            dry_run=ctx.flags.dry_run,
        )


class TimelineRenderCommand(Command):
    name = "timeline:render"
    description = "Render a project timeline to an MP4 video file using FFmpeg"
    group = "timeline"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_LOCAL
    arguments = (
        ArgumentSpec(name="project_id", description="Project ID", arg_type=int, required=True),
        ArgumentSpec(name="output_file", description="Target rendered video path (e.g. export.mp4)", required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        out_path = Path(args["output_file"]).expanduser().resolve()
        with ctx.db_session() as db:
            project = _owned_project(db, user, int(args["project_id"]), "view")
            timeline = _load_timeline_model(db, project)
            media_clips = [
                c
                for t in timeline.tracks
                if not t.hidden
                for c in t.clips
                if c.type in ("video", "image") and c.media_id is not None
            ]
            media_clips.sort(key=lambda c: c.start)
            total_duration = max((c.start + c.duration for t in timeline.tracks for c in t.clips), default=0.0)
            if total_duration <= 0:
                raise ConsoleError("Timeline has no clips to render.", code="validation_error", exit_code=ExitCode.VALIDATION_ERROR)

            if media_clips:
                first_asset = db.get(MediaAsset, media_clips[0].media_id)
                if first_asset is None:
                    raise ConsoleError("Referenced media asset not found.", code="not_found", exit_code=ExitCode.NOT_FOUND)
                src_path = resolve_stored_path(first_asset.disk_path)
                ffmpeg_cmd = [
                    "ffmpeg",
                    "-y",
                    "-ss",
                    str(media_clips[0].source_offset),
                    "-t",
                    str(media_clips[0].duration),
                    "-i",
                    str(src_path),
                    "-vf",
                    f"scale={project.width}:{project.height}:force_original_aspect_ratio=decrease,pad={project.width}:{project.height}:(ow-iw)/2:(oh-ih)/2",
                    "-r",
                    str(project.fps),
                    "-c:v",
                    "libx264",
                    "-c:a",
                    "aac",
                    str(out_path),
                ]
            else:
                ffmpeg_cmd = [
                    "ffmpeg",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    f"color=c=black:s={project.width}x{project.height}:r={project.fps}:d={total_duration}",
                    "-c:v",
                    "libx264",
                    str(out_path),
                ]

        plan = {
            "project_id": project.id,
            "width": project.width,
            "height": project.height,
            "fps": project.fps,
            "duration": total_duration,
            "output_file": str(out_path),
            "command": ffmpeg_cmd,
        }
        if ctx.flags.dry_run:
            return CommandResult(
                data=plan,
                message=f"[dry-run] Would render project #{project.id} ({total_duration:.2f}s) -> {out_path}",
                dry_run=True,
            )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        media_helper.tool(*ffmpeg_cmd, timeout=1800)
        plan["size_bytes"] = out_path.stat().st_size
        return CommandResult(data=plan, message=f"Rendered project #{project.id} -> {out_path}")


class TimelineExportCommand(Command):
    name = "timeline:export"
    description = "Export a project's React-compatible timeline JSON to a file"
    group = "timeline"
    auth = AuthRequirement.USER
    side_effect = SideEffect.WRITE_LOCAL
    arguments = (
        ArgumentSpec(name="project_id", description="Project ID", arg_type=int, required=True),
        ArgumentSpec(name="destination", description="Target JSON file path", required=True),
    )

    def handle(self, ctx: CommandContext, args: dict[str, Any]) -> CommandResult:
        user = ctx.require_user()
        dst = Path(args["destination"]).expanduser().resolve()
        with ctx.db_session() as db:
            project = _owned_project(db, user, int(args["project_id"]), "view")
            data = TimelineService().get(project=project, db=db)
        if ctx.flags.dry_run:
            return CommandResult(
                data={"project_id": project.id, "destination": str(dst), "tracks": len(data["tracks"])},
                message=f"[dry-run] Would export timeline JSON for project #{project.id} -> {dst}",
                dry_run=True,
            )
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return CommandResult(
            data={"project_id": project.id, "destination": str(dst), "revision": data["revision"]},
            message=f"Exported timeline JSON -> {dst}",
        )


TIMELINE_COMMANDS: tuple[type[Command], ...] = (
    TimelineShowCommand,
    TimelineTrackAddCommand,
    TimelineTrackRemoveCommand,
    TimelineTrackRenameCommand,
    TimelineClipAddCommand,
    TimelineClipMoveCommand,
    TimelineClipTrimCommand,
    TimelineClipSplitCommand,
    TimelineClipRemoveCommand,
    TimelineClipUpdateCommand,
    TimelineClipEffectAddCommand,
    TimelineClipAnimationAddCommand,
    TimelineSubtitleAddCommand,
    TimelineRenderCommand,
    TimelineExportCommand,
)

__all__ = [
    "TIMELINE_COMMANDS",
    "TimelineClipAddCommand",
    "TimelineClipAnimationAddCommand",
    "TimelineClipEffectAddCommand",
    "TimelineClipMoveCommand",
    "TimelineClipRemoveCommand",
    "TimelineClipSplitCommand",
    "TimelineClipTrimCommand",
    "TimelineClipUpdateCommand",
    "TimelineExportCommand",
    "TimelineRenderCommand",
    "TimelineShowCommand",
    "TimelineSubtitleAddCommand",
    "TimelineTrackAddCommand",
    "TimelineTrackRemoveCommand",
    "TimelineTrackRenameCommand",
]
