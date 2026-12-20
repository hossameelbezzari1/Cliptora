from __future__ import annotations

from copy import deepcopy

from app.workflows.engine.Node import Node

from app.services.telegram.EventNormalizer import (
    EventNormalizer,
    MEDIA_TYPES,
)

from app.services.telegram.TriggerRouter import (
    TriggerRouter,
)

from app.services.telegram.MessageParser import (
    MessageParser,
)


def field(title, default="", kind="string"):

    return {
        "type": kind,
        "title": title,
        "default": default,
    }


def choice(title, values, default):

    return {
        "type": "string",
        "title": title,
        "enum": list(values),
        "default": default,
    }


COMMON = {

    "enabled": field(
        "Enabled",
        False,
        "boolean",
    ),

    "allowed_chat_ids": {

        "type": "array",

        "title": "Allowed Telegram Chat IDs",

        "default": [],

        "items": {"type": "integer"},

    },

    "allowed_user_ids": {

        "type": "array",

        "title": "Allowed Telegram User IDs",

        "default": [],

        "items": {"type": "integer"},

        "description": (
            "Optional additional sender allowlist."
        ),

    },

    "project_id": field(
        "Project ID (0 = Default)",
        0,
        "integer",
    ),

    "test_chat_id": field(
        "Test Chat ID",
        0,
        "integer",
    ),

    "start_message": field(
        "Reply When Workflow Starts",
        "Workflow started.",
    ),

}


DYNAMIC_INPUTS = {

    "type": "array",

    "title": "Dynamic Inputs",

    "default": [],

    "items": {

        "type": "object",

        "properties": {

            "name": field(
                "Variable Name"
            ),

            "type": choice(

                "Data Type",

                [
                    "string",
                    "integer",
                    "number",
                    "boolean",
                    "url",
                    "json",
                    "array",
                    "object",
                ],

                "string",

            ),

            "required": field(
                "Required",
                True,
                "boolean",
            ),

            "default": field(
                "Default Value"
            ),

        },

    },

}


FIELDS = {

    "telegram.callback_trigger": {

        **COMMON,

        "match_mode": choice(

            "Callback Matching",

            ["any", "exact", "prefix"],

            "any",

        ),

        "callback_value": field(
            "Callback Value"
        ),

        "manual_test_callback": field(
            "Manual Test Callback",
            "approve",
        ),

    },

    "telegram.media_trigger": {

        **COMMON,

        "media_types": {

            "type": "array",

            "title": "Allowed Media Types",

            "default": [],

            "items": {

                "type": "string",

                "enum": list(MEDIA_TYPES),

            },

        },

        "max_file_size_mb": field(
            "Maximum File Size MB (0 = Unlimited)",
            0,
            "integer",
        ),

        "manual_test_media_type": choice(

            "Test Media Type",

            MEDIA_TYPES,

            "video",

        ),

        "manual_test_file_id": field(
            "Test File ID"
        ),

    },

    "telegram.command_trigger": {

        **COMMON,

        "command": field(
            "Telegram Command",
            "/recap",
        ),

        "input_format": choice(

            "Input Format",

            ["text", "key_value", "json"],

            "text",

        ),

        "dynamic_inputs": DYNAMIC_INPUTS,

        "manual_test_message": field(
            "Manual Test Message",
            "/recap Example",
        ),

    },

    "telegram.edited_message_trigger": {

        **COMMON,

        "match_mode": choice(

            "Message Matching",

            ["any", "exact", "contains", "prefix"],

            "any",

        ),

        "match_value": field(
            "Match Value"
        ),

        "manual_test_message": field(
            "Manual Test Message",
            "Updated message",
        ),

    },

}


SPECS = {

    "telegram.callback_trigger": (

        "Telegram Callback Trigger",

        "mouse-pointer-click",

    ),

    "telegram.media_trigger": (

        "Telegram Media Trigger",

        "file-video",

    ),

    "telegram.command_trigger": (

        "Telegram Command Trigger",

        "terminal",

    ),

    "telegram.edited_message_trigger": (

        "Telegram Edited Message Trigger",

        "pencil",

    ),

}


def metadata(operation):

    label, icon = SPECS[operation]

    fields = FIELDS[operation]

    return {

        "label": label,

        "icon": f"lucide:{icon}",

        "credentials": ["telegram"],

        "settings": {

            "credential_id": None,

            **{

                key: deepcopy(
                    value.get("default")
                )

                for key, value in fields.items()

            },

        },

        "input_types": [],

        "output_types": ["json", "text"],

    }


class TelegramAdvancedTriggerNode(Node):

    family = "telegram_advanced_triggers"

    group = "Triggers"

    icon = "lucide:send"

    operations = {

        operation: metadata(operation)

        for operation in SPECS

    }

    parameter_fields = FIELDS

    @staticmethod
    def manual_event(operation, cfg):

        chat_id = cfg.get(
            "test_chat_id"
        )

        if type(chat_id) is not int or not chat_id:

            raise ValueError(
                "Configure a valid Test Chat ID"
            )

        users = cfg.get(
            "allowed_user_ids"
        ) or []

        sender_id = (

            users[0]

            if users and type(users[0]) is int

            else chat_id if chat_id > 0 else 1

        )

        message = {

            "message_id": 1,

            "chat": {

                "id": chat_id,

                "type": (

                    "private"

                    if chat_id > 0

                    else "supergroup"

                ),

            },

            "from": {

                "id": sender_id,

                "is_bot": False,

            },

            "text": str(

                cfg.get("manual_test_message")

                or "Test message"

            ),

        }

        update = {
            "update_id": 0
        }

        if operation == "telegram.callback_trigger":

            update["callback_query"] = {

                "id": "manual_test_callback",

                "data": str(

                    cfg.get("manual_test_callback")

                    or "approve"

                ),

                "from": message["from"],

                "message": message,

            }

        elif operation == "telegram.media_trigger":

            kind = cfg.get(
                "manual_test_media_type",
                "video",
            )

            if kind not in MEDIA_TYPES:

                raise ValueError(
                    "Unsupported test media type"
                )

            ident = str(

                cfg.get("manual_test_file_id")

                or "TEST_FILE_ID"

            )

            media = {

                "file_id": ident,

                "file_unique_id": "TEST_FILE_UNIQUE_ID",

                "file_size": 1024,

            }

            message.pop("text", None)

            message[kind] = (

                [media]

                if kind == "photo"

                else media

            )

            update["message"] = message

        elif operation == "telegram.edited_message_trigger":

            update["edited_message"] = message

        else:

            update["message"] = message

        event = EventNormalizer.normalize(update)

        event["is_manual"] = True

        return event

    def execute_operation(

        self,

        operation,

        node,

        outputs,

        source,

        workdir,

    ):

        cfg = node.get(
            "settings"
        ) or {}

        if cfg.get("enabled") is not True:

            raise ValueError(
                "Telegram trigger is disabled"
            )

        payload = cfg.get(
            "__cliptora_trigger_event"
        )

        simulated = (

            not isinstance(payload, dict)

            or payload.get("origin") != "telegram"

        )

        if simulated:

            payload = self.manual_event(

                operation,

                cfg,

            )

        else:

            if payload.get("trigger_type") != operation:

                raise ValueError(
                    "Unexpected Telegram event type"
                )

            if payload.get("trigger_node_id") != node["id"]:

                raise ValueError(
                    "Unexpected Telegram trigger node"
                )

        if not TriggerRouter.matches(

            node,

            payload,

            payload.get("bot_username"),

        ):

            raise ValueError(

                "Telegram event does not match "

                "the trigger configuration"

            )

        result = TriggerRouter.prepare(

            node,

            payload,

        )

        result.pop("bot_username", None)

        result["trigger"] = {

            "type": operation,

            "status": (

                "test"

                if simulated

                else "received"

            ),

        }

        result["is_manual"] = simulated

        if operation == "telegram.command_trigger":

            parsed = MessageParser.parse(

                result.get("text", ""),

                cfg,

            )

            result["values"] = parsed["values"]

            result["arguments"] = parsed["arguments"]

            result["args"] = parsed["args"]

            # Backward-compatible movie title output.

            result["film_name"] = (

                parsed["values"].get("title")

                or parsed["arguments"]

            )

        if operation == "telegram.callback_trigger":

            result["value"] = result.get(
                "callback_data"
            )

        if operation == "telegram.media_trigger":

            media_types = cfg.get(
                "media_types"
            ) or []

            maximum = int(
                cfg.get("max_file_size_mb", 0)
                or 0
            )

            selected = []

            for item in result.get("attachments", []):

                if (
                    media_types
                    and item["type"] not in media_types
                ):
                    continue

                size = item.get("size_bytes")

                if maximum > 0 and (
                    type(size) is not int
                    or size > maximum * 1024 * 1024
                ):
                    continue

                selected.append(item)

            first = selected[0]

            result.update({

                "attachments": selected,

                "attachments_count": len(selected),

                "media_type": first["type"],

                "file_id": first["file_id"],

                "file_unique_id": first["file_unique_id"],

                "filename": first["filename"],

                "file_size": first["size_bytes"],

                "mime_type": first["mime_type"],

            })

        return result