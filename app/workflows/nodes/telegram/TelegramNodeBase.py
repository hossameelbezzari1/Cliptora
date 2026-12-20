from __future__ import annotations

import re

from abc import abstractmethod

from app.workflows.engine.Node import Node

from app.workflows.engine.InputResolver import (
    resolve_input_path,
)

from app.services.telegram.BotClient import (
    BotClient,
)


def string_field(title, default=""):

    return {
        "type": "string",
        "title": title,
        "default": default,
    }


def integer_field(title, default=0):

    return {
        "type": "integer",
        "title": title,
        "default": default,
    }


def boolean_field(title, default=False):

    return {
        "type": "boolean",
        "title": title,
        "default": default,
    }


def object_field(title):

    return {
        "type": "object",
        "title": title,
        "default": {},
    }


def choice_field(
    title,
    choices,
    default,
):

    return {
        "type": "string",
        "title": title,
        "enum": list(choices),
        "default": default,
    }


def textarea_field(
    title,
    default="",
):

    return {
        "type": "string",
        "title": title,
        "default": default,
        "widget": "textarea",
    }


CHAT = string_field(
    "Chat ID / Channel Username"
)

MESSAGE_ID = integer_field(
    "Message ID"
)

SOURCE_CHAT = string_field(
    "Source Chat ID"
)


COMMON = {

    "timeout_seconds": {

        "type": "integer",
        "title": "API Timeout (seconds)",
        "default": 30,
        "minimum": 1,
        "maximum": 120,

    },

}


def defaults(fields):

    return {

        "credential_id": None,

        **{
            key: field.get("default")
            for key, field in fields.items()
        },

        "timeout_seconds": 30,

    }


def metadata(
    label,
    icon,
    fields,
):

    return {

        "label": label,

        "icon": f"lucide:{icon}",

        "credentials": ["telegram"],

        "settings": defaults(fields),

        "input_types": [
            "json",
            "text",
        ],

        "output_types": [
            "json",
        ],

    }


EXPRESSION = re.compile(
    r"\{\{\s*(.*?)\s*\}\}",
    re.DOTALL,
)


def resolve(value, outputs):

    if isinstance(value, dict):

        return {
            key: resolve(item, outputs)
            for key, item in value.items()
        }

    if isinstance(value, list):

        return [
            resolve(item, outputs)
            for item in value
        ]

    if not isinstance(value, str):
        return value

    full = EXPRESSION.fullmatch(
        value.strip()
    )

    if full:

        return resolve_input_path(
            outputs,
            full.group(1),
        )

    return EXPRESSION.sub(

        lambda match: str(

            resolve_input_path(
                outputs,
                match.group(1),
            )

        ),

        value,

    )


def chat_id(value):

    if type(value) is int and value != 0:
        return value

    text = str(value or "").strip()

    if re.fullmatch(r"-?[0-9]+", text):

        result = int(text)

        if result != 0:
            return result

    if re.fullmatch(
        r"@[A-Za-z0-9_]{5,32}",
        text,
    ):
        return text

    raise ValueError(
        "Valid Telegram chat ID is required"
    )


def positive_id(
    value,
    title="Message ID",
):

    if isinstance(value, bool):

        raise ValueError(
            f"Invalid {title}"
        )

    try:

        result = int(value)

    except (
        TypeError,
        ValueError,
    ):

        raise ValueError(
            f"Invalid {title}"
        ) from None

    if result < 1:

        raise ValueError(
            f"{title} must be positive"
        )

    return result


def parse_mode(value):

    if value in (
        "HTML",
        "MarkdownV2",
        "Markdown",
    ):
        return value

    if value in (
        None,
        "",
        "plain",
    ):
        return None

    raise ValueError(
        "Unsupported parse mode"
    )


def text_value(value):

    text = str(
        value if value is not None else ""
    )

    if not text.strip():

        raise ValueError(
            "Message cannot be empty"
        )

    if len(text) > 4096:

        raise ValueError(
            "Message exceeds 4096 characters"
        )

    return text


class TelegramNodeBase(Node):

    icon = "lucide:send"

    @abstractmethod
    def execute_operation(
        self,
        operation,
        node,
        outputs,
        source,
        workdir,
    ):

        raise NotImplementedError

    @staticmethod
    def config(node, outputs):

        settings = node.get("settings") or {}

        return resolve(

            {
                key: value
                for key, value in settings.items()
                if key != "credential_id"
                and not key.startswith("__")
            },

            outputs,

        )

    @staticmethod
    def client(config):

        return BotClient.from_credentials(
            config.get(
                "timeout_seconds",
                30,
            )
        )

    @staticmethod
    def response(method, result):

        output = {

            "ok": True,

            "method": method,

            "result": result,

        }

        if isinstance(result, dict):

            if "message_id" in result:

                output["message_id"] = result[
                    "message_id"
                ]

            if isinstance(
                result.get("chat"),
                dict,
            ):

                output["chat_id"] = result[
                    "chat"
                ].get("id")

            if "text" in result:

                output["text"] = result["text"]

        return output