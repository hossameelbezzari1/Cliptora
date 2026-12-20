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
    boolean_field,
)


CONFIRM = boolean_field(
    "Confirm Action",
    False,
)

FIELDS = {

    "telegram.get_chat": {
        "chat_id": CHAT,
    },

    "telegram.get_member_count": {
        "chat_id": CHAT,
    },

    "telegram.get_administrators": {
        "chat_id": CHAT,
    },

    "telegram.set_chat_title": {
        "chat_id": CHAT,
        "title": string_field(
            "New Chat Title"
        ),
        "confirm_action": CONFIRM,
    },

}


SPECS = {

    "telegram.get_chat": (
        "Telegram Get Chat",
        "messages-square",
    ),

    "telegram.get_member_count": (
        "Telegram Get Member Count",
        "users",
    ),

    "telegram.get_administrators": (
        "Telegram Get Administrators",
        "shield",
    ),

    "telegram.set_chat_title": (
        "Telegram Set Chat Title",
        "type",
    ),

}


class TelegramChatsNode(TelegramNodeBase):

    family = "telegram_chats"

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

        if operation == "telegram.get_chat":

            return manager.get_chat(
                chat
            )

        if operation == "telegram.get_member_count":

            return manager.get_member_count(
                chat
            )

        if operation == "telegram.get_administrators":

            return manager.get_administrators(
                chat
            )

        if operation == "telegram.set_chat_title":

            return manager.set_chat_title(
                chat,
                config.get("title"),
                confirmed=config.get(
                    "confirm_action",
                    False,
                ),
            )

        raise ValueError(
            f"Unknown Telegram chat operation: {operation}"
        )