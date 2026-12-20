from __future__ import annotations

from app.services.telegram.ChatManager import (
    ChatManager,
)

from .TelegramNodeBase import (
    TelegramNodeBase,
    COMMON,
    CHAT,
    metadata,
    string_field,
    integer_field,
    boolean_field,
)


USER = string_field(
    "Telegram User ID"
)

CONFIRM = boolean_field(
    "Confirm Action",
    False,
)


FIELDS = {

    "telegram.get_chat_member": {
        "chat_id": CHAT,
        "user_id": USER,
    },

    "telegram.ban_member": {

        "chat_id": CHAT,

        "user_id": USER,

        "duration_seconds": {

            "type": "integer",

            "title": "Ban Duration (seconds)",

            "default": 0,

            "minimum": 0,

            "maximum": 31536000,

            "description": (
                "0 = permanent ban. "
                "Temporary bans start at 60 seconds."
            ),

        },

        "revoke_messages": boolean_field(
            "Revoke Previous Messages",
            False,
        ),

        "confirm_action": CONFIRM,

    },

    "telegram.unban_member": {

        "chat_id": CHAT,

        "user_id": USER,

        "confirm_action": CONFIRM,

    },

    "telegram.approve_join_request": {

        "chat_id": CHAT,

        "user_id": USER,

        "confirm_action": CONFIRM,

    },

}


SPECS = {

    "telegram.get_chat_member": (
        "Telegram Get Chat Member",
        "user-round",
    ),

    "telegram.ban_member": (
        "Telegram Ban Member",
        "user-minus",
    ),

    "telegram.unban_member": (
        "Telegram Unban Member",
        "user-plus",
    ),

    "telegram.approve_join_request": (
        "Telegram Approve Join Request",
        "user-round-check",
    ),

}


class TelegramUsersNode(TelegramNodeBase):

    family = "telegram_users"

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

        manager = ChatManager(
            self.client(config)
        )

        chat = config.get("chat_id")
        user = config.get("user_id")

        confirmed = config.get(
            "confirm_action",
            False,
        )

        if operation == "telegram.get_chat_member":

            return manager.get_chat_member(
                chat,
                user,
            )

        if operation == "telegram.ban_member":

            return manager.ban_member(
                chat,
                user,
                duration_seconds=config.get(
                    "duration_seconds",
                    0,
                ),
                revoke_messages=config.get(
                    "revoke_messages",
                    False,
                ),
                confirmed=confirmed,
            )

        if operation == "telegram.unban_member":

            return manager.unban_member(
                chat,
                user,
                confirmed=confirmed,
            )

        if operation == "telegram.approve_join_request":

            return manager.approve_join_request(
                chat,
                user,
                confirmed=confirmed,
            )

        raise ValueError(
            f"Unknown Telegram user operation: {operation}"
        )