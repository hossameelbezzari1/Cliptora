from __future__ import annotations

from pathlib import Path

from app.services.telegram.FileManager import (
    FileManager,
)

from .TelegramNodeBase import (
    TelegramNodeBase,
    COMMON,
    CHAT,
    metadata,
    string_field,
    integer_field,
    boolean_field,
    textarea_field,
    choice_field,
    object_field,
    chat_id,
    parse_mode,
)


SOURCE_TYPES = [
    "file_id",
    "url",
    "local_file",
]


MEDIA_FIELDS = {
    "chat_id": CHAT,

    "source_type": choice_field(
        "Media Source",
        SOURCE_TYPES,
        "local_file",
    ),

    "media": string_field(
        "File Path / URL / File ID"
    ),

    "caption": textarea_field(
        "Caption"
    ),

    "parse_mode": choice_field(
        "Parse Mode",
        ["plain", "HTML", "MarkdownV2"],
        "plain",
    ),

    "disable_notification": boolean_field(
        "Silent Notification"
    ),

    "protect_content": boolean_field(
        "Protect Content"
    ),

    "reply_markup": object_field(
        "Reply Markup"
    ),
}


VIDEO_FIELDS = {
    "duration": integer_field(
        "Duration (seconds)"
    ),
    "width": integer_field("Width"),
    "height": integer_field("Height"),
    "supports_streaming": boolean_field(
        "Supports Streaming",
        True,
    ),
}


AUDIO_FIELDS = {
    "duration": integer_field(
        "Duration (seconds)"
    ),
    "performer": string_field("Performer"),
    "title": string_field("Audio Title"),
}


MEDIA_GROUP = {
    "type": "array",
    "title": "Media Items",
    "default": [],
    "items": {
        "type": "object",
        "properties": {
            "type": choice_field(
                "Media Type",
                [
                    "photo",
                    "video",
                    "audio",
                    "document",
                ],
                "photo",
            ),
            "source_type": choice_field(
                "Media Source",
                SOURCE_TYPES,
                "local_file",
            ),
            "media": string_field(
                "File Path / URL / File ID"
            ),
            "caption": textarea_field(
                "Caption"
            ),
            "parse_mode": choice_field(
                "Parse Mode",
                ["plain", "HTML", "MarkdownV2"],
                "plain",
            ),
        },
    },
}


FIELDS = {
    "telegram.send_photo": {
        **MEDIA_FIELDS,
        "has_spoiler": boolean_field(
            "Hide with Spoiler"
        ),
    },

    "telegram.send_video": {
        **MEDIA_FIELDS,
        **VIDEO_FIELDS,
        "has_spoiler": boolean_field(
            "Hide with Spoiler"
        ),
    },

    "telegram.send_audio": {
        **MEDIA_FIELDS,
        **AUDIO_FIELDS,
    },

    "telegram.send_voice": {
        **MEDIA_FIELDS,
        "duration": integer_field(
            "Duration (seconds)"
        ),
    },

    "telegram.send_document": {
        **MEDIA_FIELDS,
        "disable_content_type_detection": (
            boolean_field(
                "Disable Content Type Detection"
            )
        ),
    },

    "telegram.send_animation": {
        **MEDIA_FIELDS,
        "duration": integer_field("Duration"),
        "width": integer_field("Width"),
        "height": integer_field("Height"),
        "has_spoiler": boolean_field(
            "Hide with Spoiler"
        ),
    },

    "telegram.send_media_group": {
        "chat_id": CHAT,
        "items": MEDIA_GROUP,
        "disable_notification": boolean_field(
            "Silent Notification"
        ),
        "protect_content": boolean_field(
            "Protect Content"
        ),
    },
}


SPECS = {
    "telegram.send_photo": (
        "Telegram Send Photo",
        "image",
        "sendPhoto",
        "photo",
    ),

    "telegram.send_video": (
        "Telegram Send Video",
        "video",
        "sendVideo",
        "video",
    ),

    "telegram.send_audio": (
        "Telegram Send Audio",
        "music",
        "sendAudio",
        "audio",
    ),

    "telegram.send_voice": (
        "Telegram Send Voice",
        "mic",
        "sendVoice",
        "voice",
    ),

    "telegram.send_document": (
        "Telegram Send Document",
        "file-text",
        "sendDocument",
        "document",
    ),

    "telegram.send_animation": (
        "Telegram Send Animation",
        "film",
        "sendAnimation",
        "animation",
    ),

    "telegram.send_media_group": (
        "Telegram Send Media Group",
        "images",
        "sendMediaGroup",
        "media",
    ),
}


def caption_value(value):

    caption = str(value or "")

    if len(caption) > 1024:
        raise ValueError(
            "Telegram caption exceeds 1024 characters"
        )

    return caption


def extract_files(result):

    messages = (
        result
        if isinstance(result, list)
        else [result]
    )

    files = []

    for message in messages:

        if not isinstance(message, dict):
            continue

        for kind in (
            "photo",
            "video",
            "audio",
            "voice",
            "document",
            "animation",
        ):

            value = message.get(kind)

            if isinstance(value, list):

                value = (
                    value[-1]
                    if value
                    else None
                )

            if not isinstance(value, dict):
                continue

            if not value.get("file_id"):
                continue

            files.append({
                "type": kind,
                "file_id": value.get(
                    "file_id"
                ),
                "file_unique_id": value.get(
                    "file_unique_id"
                ),
                "file_size": value.get(
                    "file_size"
                ),
                "file_name": value.get(
                    "file_name"
                ),
                "mime_type": value.get(
                    "mime_type"
                ),
                "message_id": message.get(
                    "message_id"
                ),
            })

    return files


class TelegramMediaNode(TelegramNodeBase):

    family = "telegram_media"
    group = "Telegram"

    operations = {
        key: metadata(
            spec[0],
            spec[1],
            FIELDS[key],
        )
        for key, spec in SPECS.items()
    }

    parameter_fields = {
        key: {
            **fields,
            **COMMON,
        }
        for key, fields in FIELDS.items()
    }

    def _group(
        self,
        client,
        manager,
        config,
        chat,
    ):

        items = config.get("items") or []

        if (
            not isinstance(items, list)
            or not 2 <= len(items) <= 10
        ):
            raise ValueError(
                "Media group requires 2 to 10 items"
            )

        media = []
        uploads = {}

        for index, item in enumerate(items):

            if not isinstance(item, dict):
                raise ValueError(
                    "Invalid media item"
                )

            kind = item.get("type")

            if kind not in (
                "photo",
                "video",
                "audio",
                "document",
            ):
                raise ValueError(
                    "Invalid group media type"
                )

            value = manager.prepare(
                item.get(
                    "source_type",
                    "local_file",
                ),
                item.get("media"),
                FileManager.PHOTO_LIMIT
                if kind == "photo"
                else FileManager.UPLOAD_LIMIT,
            )

            row = {
                "type": kind,
                "caption": caption_value(
                    item.get("caption")
                ),
            }

            mode = parse_mode(
                item.get("parse_mode")
            )

            if mode:
                row["parse_mode"] = mode

            if isinstance(value, Path):

                key = f"media_{index}"

                uploads[key] = value

                row["media"] = (
                    f"attach://{key}"
                )

            else:
                row["media"] = value

            media.append(row)

        kinds = {
            item["type"] for item in media
        }

        if (
            "audio" in kinds
            and kinds != {"audio"}
        ):
            raise ValueError(
                "Audio albums must contain audio only"
            )

        if (
            "document" in kinds
            and kinds != {"document"}
        ):
            raise ValueError(
                "Document albums must contain "
                "documents only"
            )

        params = {
            "chat_id": chat,
            "media": media,
            "disable_notification": bool(
                config.get(
                    "disable_notification"
                )
            ),
            "protect_content": bool(
                config.get(
                    "protect_content"
                )
            ),
        }

        if uploads:

            return manager.multipart(
                "sendMediaGroup",
                params,
                uploads,
            )

        return client.call(
            "sendMediaGroup",
            params,
        )

    def execute_operation(
        self,
        operation,
        node,
        outputs,
        source,
        workdir,
    ):

        config = self.config(node, outputs)

        client = self.client(config)

        manager = FileManager(
            client,
            workdir,
            source,
        )

        chat = chat_id(
            config.get("chat_id")
        )

        method, field = SPECS[
            operation
        ][2:]

        if operation == "telegram.send_media_group":

            result = self._group(
                client,
                manager,
                config,
                chat,
            )

        else:

            params = {
                "chat_id": chat,
                "caption": caption_value(
                    config.get("caption")
                ),
                "parse_mode": parse_mode(
                    config.get("parse_mode")
                ),
                "disable_notification": bool(
                    config.get(
                        "disable_notification"
                    )
                ),
                "protect_content": bool(
                    config.get(
                        "protect_content"
                    )
                ),
            }

            if config.get("reply_markup"):

                if not isinstance(
                    config["reply_markup"], dict
                ):
                    raise ValueError(
                        "Invalid reply markup"
                    )

                params["reply_markup"] = config[
                    "reply_markup"
                ]

            for key in (
                "duration",
                "width",
                "height",
            ):

                if key in FIELDS[operation]:

                    number = int(
                        config.get(key) or 0
                    )

                    if number < 0:
                        raise ValueError(
                            f"Invalid {key}"
                        )

                    if number > 0:
                        params[key] = number

            for key in (
                "performer",
                "title",
            ):

                if (
                    key in FIELDS[operation]
                    and config.get(key)
                ):
                    params[key] = str(
                        config[key]
                    )[:256]

            for key in (
                "supports_streaming",
                "has_spoiler",
                "disable_content_type_detection",
            ):

                if key in FIELDS[operation]:

                    params[key] = bool(
                        config.get(key)
                    )

            result = manager.send(
                method,
                field,
                config.get(
                    "source_type",
                    "local_file",
                ),
                config.get("media"),
                params,
            )

        output = self.response(
            method,
            result,
        )

        output.setdefault(
            "chat_id",
            chat,
        )

        files = extract_files(result)

        output["files"] = files
        output["files_count"] = len(files)

        if len(files) == 1:

            output["file_id"] = files[0][
                "file_id"
            ]

            output["file_unique_id"] = files[0][
                "file_unique_id"
            ]

        if isinstance(result, list):

            output["message_ids"] = [
                message.get("message_id")
                for message in result
                if isinstance(message, dict)
            ]

        return output