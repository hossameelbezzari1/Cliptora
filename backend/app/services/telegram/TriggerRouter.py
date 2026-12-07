from __future__ import annotations

import re

from app.services.telegram.EventNormalizer import (

    EventNormalizer,

    TRIGGER_TYPES,

)


class TriggerRouter:

    @staticmethod
    def allowed_id(value, allowed):

        if type(value) is not int:
            return False

        if not isinstance(allowed, list):
            return False

        return any(

            (
                type(item) is int
                and item == value
            )

            or (

                isinstance(item, str)
                and item.strip() == str(value)

            )

            for item in allowed

        )

    @staticmethod
    def effective_text(event, config):

        text = str(
            event.get("text") or ""
        ).strip()

        for item in config.get("menu_items") or []:

            if not isinstance(item, dict):
                continue

            label = str(
                item.get("label") or ""
            ).strip()

            value = str(
                item.get("value") or ""
            ).strip()

            if label and value and text == label:

                return value

        return text

    @classmethod
    def matches(cls, node, event, bot_username=None):

        kind = node.get("type")

        if kind not in TRIGGER_TYPES:
            return False

        if node.get("depends_on"):
            return False

        cfg = node.get("settings") or {}

        if cfg.get("enabled") is not True:
            return False

        if not cls.allowed_id(

            event.get("chat_id"),

            cfg.get("allowed_chat_ids"),

        ):

            return False

        allowed_users = cfg.get(
            "allowed_user_ids"
        ) or []

        if allowed_users and not cls.allowed_id(

            event.get("sender_id"),

            allowed_users,

        ):

            return False

        sender = event.get("sender") or {}

        if sender.get("is_bot") is True:

            return False

        event_type = event.get(
            "event_type"
        )

        text = cls.effective_text(
            event,
            cfg,
        )

        parsed = EventNormalizer.command(
            text
        )

        target = parsed.get(
            "command_target"
        )

        if target and not event.get("is_manual"):

            if (
                not bot_username
                or target.casefold()
                != bot_username.casefold()
            ):

                return False

        if kind == "telegram.callback_trigger":

            if event_type != "callback":
                return False

            data = event.get(
                "callback_data"
            )

            if not isinstance(data, str):
                return False

            # Internal conversational callbacks must
            # never start a separate workflow.

            if data.startswith("ct:"):
                return False

            mode = cfg.get(
                "match_mode", "any"
            )

            expected = str(
                cfg.get("callback_value") or ""
            )

            if mode == "any":
                return True

            if not expected:
                return False

            if mode == "exact":
                return data == expected

            if mode == "prefix":
                return data.startswith(expected)

            return False

        if kind == "telegram.media_trigger":

            if event_type != "message":
                return False

            files = event.get(
                "attachments"
            ) or []

            if not files:
                return False

            allowed_media = cfg.get(
                "media_types"
            ) or []

            maximum = int(
                cfg.get("max_file_size_mb", 0)
                or 0
            )

            for file in files:

                if (
                    allowed_media
                    and file.get("type")
                    not in allowed_media
                ):
                    continue

                size = file.get("size_bytes")

                if maximum > 0:

                    if type(size) is not int:
                        continue

                    if size > maximum * 1024 * 1024:
                        continue

                return True

            return False

        if kind == "telegram.edited_message_trigger":

            if event_type != "edited_message":
                return False

            if not text:
                return False

            return cls.match_text(
                text,
                cfg,
                bot_username,
            )

        if event_type != "message":
            return False

        if kind == "telegram.command_trigger":

            command = str(
                cfg.get("command") or ""
            ).strip().lower()

            return (

                bool(re.fullmatch(

                    r"/[a-z0-9_]{1,32}",

                    command,

                ))

                and parsed["command"] == command

            )

        if kind == "core.telegram_trigger":

            if not text or len(text) > 4096:
                return False

            mode = cfg.get(
                "match_mode", "command"
            )

            if mode == "any":
                return True

            command = str(

                cfg.get("command") or "/recap"

            ).strip().lower()

            return parsed["command"] == command

        return False

    @staticmethod
    def match_text(text, cfg, bot_username=None):

        mode = cfg.get(
            "match_mode", "any"
        )

        expected = str(

            cfg.get("match_value") or ""

        )

        if mode == "any":
            return True

        if not expected:
            return False

        if mode == "exact":
            return text == expected

        if mode == "contains":
            return expected in text

        if mode == "prefix":
            return text.startswith(expected)

        return False

    @classmethod
    def prepare(cls, node, event):

        result = dict(event)

        text = cls.effective_text(

            event,

            node.get("settings") or {},

        )

        result["text"] = text

        result.update(
            EventNormalizer.command(text)
        )

        result["trigger_type"] = node["type"]

        result["trigger_node_id"] = node["id"]

        return result

    @staticmethod
    def priority(node):

        kind = node.get("type")

        if kind == "telegram.callback_trigger":

            mode = (
                node.get("settings") or {}
            ).get("match_mode", "any")

            return {
                "exact": 40,
                "prefix": 30,
                "any": 20,
            }.get(mode, 20)

        if kind == "telegram.command_trigger":
            return 40

        if kind == "telegram.media_trigger":
            return 30

        if kind == "telegram.edited_message_trigger":
            return 30

        if kind == "core.telegram_trigger":

            cfg = node.get("settings") or {}

            return (

                10

                if cfg.get("match_mode") == "any"

                else 35

            )

        return 0