
from __future__ import annotations

import copy
import hashlib
import json
import math
import re
from pathlib import Path

from app.workflows.engine.Node import Node
from app.workflows.engine.InputResolver import resolve_input_path
from app.workflows.storage.MediaStorage import run_media_dir
from app.helpers import Media as media


class AudioNode(Node):
    family = "audio"
    group = "Audio"
    icon = "lucide:audio-lines"

    operations = {
        "audio.extract": {
            "icon": "lucide:audio-lines",
            "label": "Extract Audio",
            "settings": {
                "audio_track": "0",
                "output_format": "wav",
                "sample_rate": 16000,
                "channels": "mono",
                "trim_enabled": False,
            },
        },
        "audio.remove_original": {
            "icon": "lucide:volume-x",
            "label": "Remove Original Audio (Keep Voice-over)",
            "settings": {
                "input_path": "",
                "require_voiceover": True,
            },
            "input_types": ["json"],
            "output_types": ["json"],
        }
    }

    operations["audio.remove_original"]["input_contract"] = {
        "type": "object",
        "properties": {
            "clip_manifest": {
                "type": "object",
                "x-semantic": "clip_manifest",
                "x-contract-version": 1,
            },
        },
        "required": ["clip_manifest"],
    }
    operations["audio.remove_original"]["output_contract"] = {
        "type": "object",
        "properties": {
            "clip_manifest": {
                "type": "object",
                "x-semantic": "clip_manifest",
                "x-contract-version": 1,
            },
            "original_audio_removed": {"type": "boolean"},
            "voiceovers_preserved": {"type": "integer"},
        },
        "required": [
            "clip_manifest",
            "original_audio_removed",
            "voiceovers_preserved",
        ],
    }

    operations["audio.extract"]["inputs"] = [{
        "name": "video",
        "type": "media",
        "title": "Input video",
        "label": "Video source",
        "accepts": ["video"],
        "required": True,
        "binding": "workflow_source",
        "preview": True,
        "description": (
            "Extract audio from the selected workflow video "
            "without modifying it."
        ),
    }]

    operations["audio.extract"]["source_picker"] = True

    parameter_fields = {
        "audio.extract": {
            "audio_track": {
                "type": "string",
                "default": "0",
                "options": [
                    {"value": "all", "label": "All tracks"}
                ] + [
                    {
                        "value": str(i),
                        "label": f"Track {i}",
                    }
                    for i in range(8)
                ],
            },
            "output_format": {
                "type": "string",
                "enum": [
                    "wav", "mp3", "flac", "m4a", "copy"
                ],
            },
            "sample_rate": {
                "type": "integer",
                "default": 16000,
            },
            "channels": {
                "type": "string",
                "enum": [
                    "mono", "stereo", "original"
                ],
            },
            "trim_enabled": {"type": "boolean"},
            "start_seconds": {
                "type": "number",
                "default": 0,
            },
            "end_seconds": {
                "type": "number",
                "default": 0,
            },
            "output_filename": {
                "type": "string",
                "group": "Advanced",
            },
        },
        "audio.remove_original": {
            "input_path": {
                "type": "string",
                "title": "Edge TTS / Clip Manifest",
                "widget": "upstream",
                "accepts": ["json"],
            },
            "require_voiceover": {
                "type": "boolean",
                "title": "Require Edge TTS Voice-over",
                "default": True,
                "description": (
                    "Stops instead of creating a silent video when no "
                    "generated voice-over is attached."
                ),
            },
        },
    }

    @staticmethod
    def _remove_original_audio(
        node: dict,
        outputs: dict,
    ) -> dict:
        cfg = node.get("settings") or {}
        input_path = str(cfg.get("input_path") or "").strip()
        upstream: dict | None = None

        if input_path:
            selected = resolve_input_path(outputs, input_path)
            if (
                isinstance(selected, dict)
                and isinstance(selected.get("clip_manifest"), dict)
            ):
                upstream = selected
                manifest = selected["clip_manifest"]
            else:
                manifest = selected
        else:
            candidates = [
                value
                for value in outputs.values()
                if (
                    isinstance(value, dict)
                    and isinstance(value.get("clip_manifest"), dict)
                )
            ]
            if len(candidates) != 1:
                raise ValueError(
                    "Remove Original Audio requires exactly one connected "
                    "Edge TTS or clip manifest output"
                )
            upstream = candidates[0]
            manifest = upstream["clip_manifest"]

        if (
            not isinstance(manifest, dict)
            or manifest.get("version") != 1
            or not isinstance(manifest.get("groups"), list)
        ):
            raise ValueError(
                "Remove Original Audio requires clip_manifest version 1"
            )

        result_manifest = copy.deepcopy(manifest)
        voiceovers = 0
        for group in result_manifest["groups"]:
            if not isinstance(group, dict) or not isinstance(
                group.get("clips"), list
            ):
                raise ValueError("Invalid clip manifest group")
            if isinstance(group.get("voiceover"), dict):
                voiceovers += 1
            voiceovers += sum(
                isinstance(clip, dict)
                and isinstance(clip.get("voiceover"), dict)
                for clip in group["clips"]
            )

        if cfg.get("require_voiceover", True) and voiceovers == 0:
            raise ValueError(
                "No Edge TTS voice-over is attached; refusing to mute the "
                "original audio and create a silent video"
            )

        result_manifest["audio_policy"] = {
            "include_original_audio": False,
            "mode": "voiceover_only",
            "source_node_id": str(node.get("id") or "")[:48],
        }

        result = copy.deepcopy(upstream) if upstream is not None else {}
        result.update({
            "clip_manifest": result_manifest,
            "original_audio_removed": True,
            "voiceovers_preserved": voiceovers,
            "audio_policy": copy.deepcopy(result_manifest["audio_policy"]),
        })
        return result

    def execute_operation(
        self, operation, node, outputs, source, workdir
    ):
        if operation == "audio.remove_original":
            return self._remove_original_audio(node, outputs)

        if operation != "audio.extract":
            raise ValueError(f"Unsupported audio operation: {operation}")

        if source is None or not source.is_file():
            raise ValueError(
                "Extract Audio requires a selected source video"
            )

        cfg = node.get("settings") or {}
        fmt = str(cfg.get("output_format") or "wav")

        if fmt not in {
            "wav", "mp3", "flac", "m4a", "copy"
        }:
            raise ValueError(
                "Unsupported audio output format"
            )

        if fmt == "copy" and (
            cfg.get("normalize")
            or cfg.get(
                "sample_rate", "auto"
            ) not in ("auto", None)
            or cfg.get(
                "channels", "original"
            ) not in ("original", None)
        ):
            raise ValueError(
                "copy cannot normalize or resample audio"
            )

        start = (
            float(cfg.get("start_seconds") or 0)
            if cfg.get("trim_enabled")
            else 0.0
        )

        end = (
            float(cfg.get("end_seconds") or 0)
            if cfg.get("trim_enabled")
            else 0.0
        )

        if (
            not all(
                math.isfinite(n) and n >= 0
                for n in (start, end)
            )
            or (
                cfg.get("trim_enabled")
                and end <= start
            )
        ):
            raise ValueError(
                "Trim range must have end greater than start"
            )

        track_value = str(
            cfg.get("audio_track", "0")
        )

        if track_value != "all" and not (
            track_value.isdecimal()
            and 0 <= int(track_value) <= 255
        ):
            raise ValueError(
                "Audio track must be a nonnegative index or all"
            )

        details = media.probe(source)
        tracks = details.get("audio") or []

        choices = (
            list(range(len(tracks)))
            if track_value == "all"
            else [int(track_value)]
        )

        if not tracks or any(
            i >= len(tracks) for i in choices
        ):
            raise ValueError(
                "Audio track not available"
            )

        directory = (
            run_media_dir(workdir) / "audio"
        )
        directory.mkdir(
            parents=True, exist_ok=True
        )

        safe_id = re.sub(
            "[^A-Za-z0-9_-]",
            "_",
            str(node.get("id") or "audio"),
        )[:48]

        filename_base = re.sub(
            "[^A-Za-z0-9_-]",
            "_",
            str(
                cfg.get("output_filename")
                or safe_id
            ),
        )[:70].strip("_") or safe_id

        ext = "mka" if fmt == "copy" else fmt
        items = []

        for index in choices:
            target = (
                directory
                / f"{filename_base}_{index}.{ext}"
            )

            needs = (
                not target.is_file()
                or target.stat().st_mtime_ns
                < source.stat().st_mtime_ns
                or target.stat().st_size == 0
            )

            if needs:
                temp = target.with_name(
                    target.stem + ".part." + ext
                )

                args = [
                    "ffmpeg",
                    "-nostdin",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                ]

                if cfg.get("trim_enabled"):
                    args.extend(["-ss", str(start)])

                args.extend([
                    "-i", str(source),
                    "-map", f"0:a:{index}",
                    "-vn",
                ])

                if cfg.get("trim_enabled"):
                    args.extend([
                        "-t", str(end - start)
                    ])

                if fmt == "copy":
                    args.extend(["-c:a", "copy"])
                else:
                    codecs = {
                        "wav": "pcm_s16le",
                        "mp3": "libmp3lame",
                        "flac": "flac",
                        "m4a": "aac",
                    }

                    args.extend([
                        "-c:a", codecs[fmt]
                    ])

                    rate = cfg.get(
                        "sample_rate", 16000
                    )

                    if rate not in ("auto", None):
                        args.extend([
                            "-ar", str(int(rate))
                        ])

                    channels = cfg.get(
                        "channels", "mono"
                    )

                    if channels not in (
                        "original", None
                    ):
                        args.extend([
                            "-ac",
                            "1" if channels in (
                                "mono", 1, "1"
                            ) else "2",
                        ])

                args.extend([
                    "-f",
                    "matroska" if fmt == "copy"
                    else {"m4a": "ipod"}.get(
                        fmt, fmt
                    ),
                    str(temp),
                ])

                try:
                    media.tool(*args, timeout=900)

                    if (
                        not temp.is_file()
                        or temp.stat().st_size == 0
                    ):
                        raise RuntimeError(
                            "FFmpeg returned an empty audio file"
                        )

                    temp.replace(target)
                finally:
                    temp.unlink(missing_ok=True)

            match = re.search(
                r"/([0-9]+)/([0-9]+)/runs/([0-9]+)$",
                str(workdir).replace("\\", "/"),
            )

            url = (
                f"/api/v1/workflows/"
                f"{match.group(2)}/runs/"
                f"{match.group(3)}/audio/"
                f"{safe_id}/{index}"
                if match
                else None
            )

            item = {
                "path": str(target),
                "filename": target.name,
                "track": index,
                "format": ext,
                "codec": tracks[index].get(
                    "codec"
                ),
                "sample_rate": (
                    16000
                    if fmt != "copy"
                    and cfg.get(
                        "sample_rate", 16000
                    ) not in ("auto", None)
                    else tracks[index].get(
                        "sample_rate"
                    )
                ),
                "channels": (
                    1
                    if fmt != "copy"
                    and cfg.get(
                        "channels", "mono"
                    ) in ("mono", 1, "1")
                    else tracks[index].get(
                        "channels"
                    )
                ),
                "source_start_seconds": start,
                "duration": (
                    end - start
                    if cfg.get("trim_enabled")
                    else details.get("duration")
                ),
            }

            if url:
                item["url"] = url

            items.append(item)

        first = items[0]

        return {
            "status": "completed",
            "audio": first["path"],
            "audio_file": first,
            "audio_files": items,
            "audio_track": first["track"],
            "audio_path": first["path"],
        }
