from __future__ import annotations

from app.services.telegram.TelethonClient import (
    PersonalTelegramClient,
)

from .TelegramNodeBase import (

    TelegramNodeBase,

    string_field,

    integer_field,

    boolean_field,

    textarea_field,

    defaults,

)


TARGET = string_field(
    "Telegram Username / Chat ID"
)


LIMIT = {

    "type": "integer",

    "title": "Maximum Results",

    "default": 20,

    "minimum": 1,

    "maximum": 100,

}


CONFIRM = boolean_field(
    "Confirm Action",
    False,
)


MESSAGE_ID = integer_field(
    "Message ID"
)


FIELDS = {

    "telethon.get_contacts": {

        "limit": {

            **LIMIT,

            "maximum": 200,

            "default": 50,

        },

    },

    "telethon.get_dialogs": {

        "limit": {

            **LIMIT,

            "maximum": 200,

            "default": 50,

        },

    },

    "telethon.resolve_username": {

        "target": TARGET,

    },

    "telethon.get_message_history": {

        "target": TARGET,

        "limit": LIMIT,

    },

    "telethon.search_messages": {

        "target": TARGET,

        "query": string_field(
            "Search Query"
        ),

        "limit": LIMIT,

    },

    "telethon.join_channel": {

        "target": TARGET,

        "confirm_action": CONFIRM,

    },

    "telethon.leave_channel": {

        "target": TARGET,

        "confirm_action": CONFIRM,

    },

    "telethon.get_participants": {

        "target": TARGET,

        "limit": LIMIT,

    },

    "telethon.read_messages": {

        "target": TARGET,

        "message_id": MESSAGE_ID,

        "confirm_action": CONFIRM,

    },

    "telethon.send_reaction": {

        "target": TARGET,

        "message_id": MESSAGE_ID,

        "reaction": string_field(
            "Reaction Emoji",
            "\U0001f44d",
        ),

        "confirm_action": CONFIRM,

    },

    "telethon.send_message": {

        "target": string_field(
            "Authorized Recipient",
            "me",
        ),

        "text": textarea_field(
            "Message"
        ),

        "confirm_action": CONFIRM,

    },

}


SPECS = {

    "telethon.get_contacts": (
        "Telegram Get Contacts",
        "contact",
    ),

    "telethon.get_dialogs": (
        "Telegram Get Dialogs",
        "messages-square",
    ),

    "telethon.resolve_username": (
        "Telegram Resolve Username",
        "search",
    ),

    "telethon.get_message_history": (
        "Telegram Get Message History",
        "history",
    ),

    "telethon.search_messages": (
        "Telegram Search Messages",
        "search",
    ),

    "telethon.join_channel": (
        "Telegram Join Channel",
        "log-in",
    ),

    "telethon.leave_channel": (
        "Telegram Leave Channel",
        "log-out",
    ),

    "telethon.get_participants": (
        "Telegram Get Participants",
        "users",
    ),

    "telethon.read_messages": (
        "Telegram Read Messages",
        "check-check",
    ),

    "telethon.send_reaction": (
        "Telegram Send Reaction",
        "smile",
    ),

    "telethon.send_message": (
        "Telegram Personal Send Message",
        "send",
    ),

}


def metadata(operation):

    label, icon = SPECS[operation]

    settings = defaults(
        FIELDS[operation]
    )

    settings.pop(
        "timeout_seconds",
        None,
    )

    return {

        "label": label,

        "icon": f"lucide:{icon}",

        "credentials": ["telethon"],

        "settings": settings,

        "input_types": ["json", "text"],

        "output_types": ["json"],

    }


class TelethonPersonalNode(TelegramNodeBase):

    family = "telegram_personal"

    group = "Telegram"

    icon = "lucide:send"

    operations = {

        operation: metadata(operation)

        for operation in SPECS

    }

    parameter_fields = FIELDS

    def execute_operation(

        self,

        operation,

        node,

        outputs,

        source,

        workdir,

    ):

        config = self.config(

            node,

            outputs,

        )

        if config.get(
            "execution_mode",
            "once",
        ) != "once":

            raise ValueError(
                "Personal Telegram nodes require once mode"
            )

        return PersonalTelegramClient.execute(

            operation,

            config,

        )