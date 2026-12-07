from __future__ import annotations

import re
import time

from typing import Any

from app.services.telegram.BotClient import BotClient


class ChatManager:

    def __init__(self, client: BotClient):
        self.client = client

    @staticmethod
    def chat_id(value: Any):

        if type(value) is int:

            if value != 0:
                return value

            raise ValueError("Chat ID cannot be zero")

        text = str(value or "").strip()

        if re.fullmatch(r"-?[0-9]{1,20}", text):

            result = int(text)

            if result != 0:
                return result

        if re.fullmatch(
            r"@[A-Za-z0-9_]{5,32}",
            text,
        ):
            return text

        raise ValueError(
            "A valid Chat ID or channel username is required"
        )

    @staticmethod
    def user_id(value: Any) -> int:

        if isinstance(value, bool):
            raise ValueError("Invalid Telegram User ID")

        text = str(value or "").strip()

        if not re.fullmatch(r"[0-9]{1,20}", text):
            raise ValueError(
                "Telegram User ID must be a positive integer"
            )

        ident = int(text)

        if ident <= 0 or ident >= 2 ** 52:
            raise ValueError("Invalid Telegram User ID")

        return ident

    @staticmethod
    def require_confirmation(value):

        if value is not True:
            raise ValueError(
                "Enable Confirm Action before modifying "
                "a Telegram chat or member"
            )

    @staticmethod
    def duration(value):

        if value in (None, ""):
            return 0

        if isinstance(value, bool):
            raise ValueError("Invalid ban duration")

        text = str(value).strip()

        if not re.fullmatch(r"[0-9]{1,10}", text):
            raise ValueError(
                "Ban duration must be an integer"
            )

        seconds = int(text)

        if seconds == 0:
            return 0

        if not 60 <= seconds <= 365 * 86400:
            raise ValueError(
                "Temporary ban must be between "
                "60 seconds and 365 days"
            )

        return seconds

    def get_chat(self, chat):

        result = self.client.call(
            "getChat",
            {
                "chat_id": self.chat_id(chat),
            },
        )

        if not isinstance(result, dict):
            raise RuntimeError(
                "Invalid Telegram chat response"
            )

        return {
            "ok": True,
            "chat_id": result.get("id"),
            "chat_type": result.get("type"),
            "title": result.get("title"),
            "username": result.get("username"),
            "first_name": result.get("first_name"),
            "last_name": result.get("last_name"),
            "description": result.get("description"),
            "chat": result,
        }

    def get_chat_member(self, chat, user):

        chat = self.chat_id(chat)
        user = self.user_id(user)

        result = self.client.call(
            "getChatMember",
            {
                "chat_id": chat,
                "user_id": user,
            },
        )

        if not isinstance(result, dict):
            raise RuntimeError(
                "Invalid Telegram member response"
            )

        profile = result.get("user") or {}

        status = result.get("status")

        return {
            "ok": True,
            "chat_id": chat,
            "user_id": user,
            "status": status,
            "username": profile.get("username"),
            "first_name": profile.get("first_name"),
            "last_name": profile.get("last_name"),
            "is_bot": profile.get("is_bot", False),
            "is_admin": status in (
                "creator",
                "administrator",
            ),
            "is_member": (
                status in (
                    "creator",
                    "administrator",
                    "member",
                )
                or (
                    status == "restricted"
                    and result.get("is_member") is True
                )
            ),
            "member": result,
        }

    def get_member_count(self, chat):

        chat = self.chat_id(chat)

        count = self.client.call(
            "getChatMemberCount",
            {
                "chat_id": chat,
            },
        )

        if type(count) is not int or count < 0:
            raise RuntimeError(
                "Invalid Telegram member count"
            )

        return {
            "ok": True,
            "chat_id": chat,
            "count": count,
            "member_count": count,
        }

    def get_administrators(self, chat):

        chat = self.chat_id(chat)

        result = self.client.call(
            "getChatAdministrators",
            {
                "chat_id": chat,
            },
        )

        if not isinstance(result, list):
            raise RuntimeError(
                "Invalid Telegram administrators response"
            )

        administrators = []

        for item in result:

            if not isinstance(item, dict):
                continue

            user = item.get("user") or {}

            administrators.append({
                "user_id": user.get("id"),
                "username": user.get("username"),
                "first_name": user.get("first_name"),
                "last_name": user.get("last_name"),
                "is_bot": user.get("is_bot", False),
                "status": item.get("status"),
                "custom_title": item.get("custom_title"),
                "permissions": {
                    key: value
                    for key, value in item.items()
                    if key.startswith("can_")
                    and isinstance(value, bool)
                },
            })

        return {
            "ok": True,
            "chat_id": chat,
            "administrators": administrators,
            "count": len(administrators),
            "result": result,
        }

    def set_chat_title(
        self,
        chat,
        title,
        confirmed=False,
    ):

        self.require_confirmation(confirmed)

        chat = self.chat_id(chat)

        title = str(title or "").strip()

        if not 1 <= len(title) <= 128:
            raise ValueError(
                "Chat title must contain 1 to 128 characters"
            )

        result = self.client.call(
            "setChatTitle",
            {
                "chat_id": chat,
                "title": title,
            },
        )

        if result is not True:
            raise RuntimeError(
                "Telegram rejected chat title change"
            )

        return {
            "ok": True,
            "chat_id": chat,
            "title": title,
            "action": "set_chat_title",
        }

    def ban_member(
        self,
        chat,
        user,
        duration_seconds=0,
        revoke_messages=False,
        confirmed=False,
    ):

        self.require_confirmation(confirmed)

        chat = self.chat_id(chat)
        user = self.user_id(user)

        seconds = self.duration(
            duration_seconds
        )

        params = {
            "chat_id": chat,
            "user_id": user,
            "revoke_messages": bool(
                revoke_messages
            ),
        }

        until_date = None

        if seconds > 0:

            until_date = int(time.time()) + seconds

            params["until_date"] = until_date

        result = self.client.call(
            "banChatMember",
            params,
        )

        if result is not True:
            raise RuntimeError(
                "Telegram rejected member ban"
            )

        return {
            "ok": True,
            "chat_id": chat,
            "user_id": user,
            "action": "ban_member",
            "permanent": seconds == 0,
            "duration_seconds": seconds,
            "until_date": until_date,
        }

    def unban_member(
        self,
        chat,
        user,
        confirmed=False,
    ):

        self.require_confirmation(confirmed)

        chat = self.chat_id(chat)
        user = self.user_id(user)

        result = self.client.call(
            "unbanChatMember",
            {
                "chat_id": chat,
                "user_id": user,
                "only_if_banned": True,
            },
        )

        if result is not True:
            raise RuntimeError(
                "Telegram rejected member unban"
            )

        return {
            "ok": True,
            "chat_id": chat,
            "user_id": user,
            "action": "unban_member",
        }

    def approve_join_request(
        self,
        chat,
        user,
        confirmed=False,
    ):

        self.require_confirmation(confirmed)

        chat = self.chat_id(chat)
        user = self.user_id(user)

        result = self.client.call(
            "approveChatJoinRequest",
            {
                "chat_id": chat,
                "user_id": user,
            },
        )

        if result is not True:
            raise RuntimeError(
                "Telegram rejected join request approval"
            )

        return {
            "ok": True,
            "chat_id": chat,
            "user_id": user,
            "action": "approve_join_request",
            "approved": True,
        }