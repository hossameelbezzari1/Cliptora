from __future__ import annotations

import re

from typing import Any


TRIGGER_TYPES = frozenset({

    "core.telegram_trigger",
    "telegram.callback_trigger",
    "telegram.media_trigger",
    "telegram.command_trigger",
    "telegram.edited_message_trigger",

})


MEDIA_TYPES = (

    "photo",
    "video",
    "audio",
    "voice",
    "document",
    "animation",
    "sticker",
    "video_note",

)


class EventNormalizer:

    @staticmethod
    def sender(value):

        if not isinstance(value, dict):
            return {}

        return {
            "id": value.get("id"),
            "username": value.get("username"),
            "first_name": value.get("first_name"),
            "last_name": value.get("last_name"),
            "language_code": value.get("language_code"),
            "is_bot": value.get("is_bot", False),
        }

    @staticmethod
    def chat(value):

        if not isinstance(value, dict):
            return {}

        return {
            "id": value.get("id"),
            "type": value.get("type"),
            "title": value.get("title"),
            "username": value.get("username"),
        }

    @staticmethod
    def command(text):

        match = re.fullmatch(

            r"(/[A-Za-z0-9_]{1,32})"
            r"(?:@([A-Za-z0-9_]+))?"
            r"(?:\s+(.*))?",

            str(text or "").strip(),

            flags=re.DOTALL,

        )

        if not match:

            return {
                "command": None,
                "command_target": None,
                "arguments": str(text or ""),
                "args": [],
            }

        arguments = (
            match.group(3) or ""
        ).strip()

        return {

            "command": match.group(1).lower(),

            "command_target": match.group(2),

            "arguments": arguments,

            "args": arguments.split(),

        }

    @classmethod
    def attachments(cls, message):

        result = []

        for kind in MEDIA_TYPES:

            value = message.get(kind)

            if isinstance(value, list):

                # Telegram photos contain several sizes.

                candidates = [
                    item
                    for item in value
                    if isinstance(item, dict)
                ]

                if not candidates:
                    continue

                value = max(

                    candidates,

                    key=lambda item: (
                        item.get("width", 0)
                        * item.get("height", 0),
                        item.get("file_size", 0),
                    ),

                )

            if not isinstance(value, dict):
                continue

            if not value.get("file_id"):
                continue

            result.append({

                "type": kind,

                "file_id": value.get("file_id"),

                "file_unique_id": value.get(
                    "file_unique_id"
                ),

                "filename": value.get(
                    "file_name"
                ),

                "mime_type": value.get(
                    "mime_type"
                ),

                "size_bytes": value.get(
                    "file_size"
                ),

                "duration": value.get(
                    "duration"
                ),

                "width": value.get("width"),

                "height": value.get("height"),

            })

        return result

    @classmethod
    def normalize(cls, update):

        if not isinstance(update, dict):
            return None

        update_id = update.get("update_id")

        if type(update_id) is not int:
            return None

        callback = update.get("callback_query")

        if isinstance(callback, dict):

            message = callback.get("message") or {}

            if not isinstance(message, dict):
                return None

            sender = callback.get("from") or {}

            event_type = "callback"

            update_type = "callback_query"

            text = str(
                message.get("text")
                or message.get("caption")
                or ""
            )

        else:

            callback = {}

            message = None

            update_type = None

            for key in (

                "message",
                "channel_post",
                "edited_message",
                "edited_channel_post",

            ):

                value = update.get(key)

                if isinstance(value, dict):

                    message = value

                    update_type = key

                    break

            if message is None:
                return None

            sender = message.get("from") or {}

            event_type = (
                "edited_message"
                if update_type.startswith("edited_")
                else "message"
            )

            text = str(

                message.get("text")
                or message.get("caption")
                or ""

            )

        chat = cls.chat(
            message.get("chat")
        )

        chat_id = chat.get("id")

        if type(chat_id) is not int:
            return None

        files = cls.attachments(message)

        command = cls.command(text)

        event = {

            "origin": "telegram",

            "event_type": event_type,

            "update_type": update_type,

            "update_id": update_id,

            "chat_id": chat_id,

            "chat_type": chat.get("type"),

            "chat": chat,

            "sender": cls.sender(sender),

            "sender_id": sender.get("id"),

            "message_id": message.get(
                "message_id"
            ),

            "date": message.get("date"),

            "edit_date": message.get(
                "edit_date"
            ),

            "text": text,

            "original_text": text,

            "caption": message.get(
                "caption"
            ),

            "media_group_id": message.get(
                "media_group_id"
            ),

            "message_thread_id": message.get(
                "message_thread_id"
            ),

            "attachments": files,

            "attachments_count": len(files),

            "has_media": bool(files),

            "callback_query_id": callback.get(
                "id"
            ),

            "callback_data": callback.get(
                "data"
            ),

            "is_manual": False,

            **command,

        }

        if files:

            first = files[0]

            event["media_type"] = first["type"]

            event["file_id"] = first["file_id"]

            event["file_unique_id"] = first[
                "file_unique_id"
            ]

            event["filename"] = first[
                "filename"
            ]

            event["file_size"] = first[
                "size_bytes"
            ]

            event["mime_type"] = first[
                "mime_type"
            ]

        return event