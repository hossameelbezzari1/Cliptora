from __future__ import annotations

import asyncio
import threading

from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any

from app.workflows.utils.Credentials import (
    credential_field,
)


class TelethonOperationError(RuntimeError):

    pass


class PersonalTelegramClient:

    @classmethod
    def credentials(cls):

        api_id = credential_field(
            "telethon",
            "api_id",
        )

        api_hash = credential_field(
            "telethon",
            "api_hash",
        )

        session = credential_field(
            "telethon",
            "session",
        )

        if not api_id or not api_hash or not session:

            raise ValueError(
                "Select a connected Telegram personal account"
            )

        return {

            "api_id": int(api_id),

            "api_hash": api_hash,

            "session": session,

        }

    @staticmethod
    @asynccontextmanager
    async def connection(credentials):

        from telethon import TelegramClient
        from telethon.sessions import StringSession

        client = TelegramClient(

            StringSession(
                credentials["session"]
            ),

            credentials["api_id"],

            credentials["api_hash"],

            timeout=15,

            request_retries=0,

            connection_retries=1,

            auto_reconnect=False,

            flood_sleep_threshold=0,

            receive_updates=False,

        )

        try:

            await client.connect()

            if not await client.is_user_authorized():

                raise TelethonOperationError(
                    "Telegram session expired. Reconnect account."
                )

            me = await client.get_me()

            if me is None or getattr(me, "bot", False):

                raise TelethonOperationError(
                    "A personal Telegram account is required"
                )

            yield client

        finally:

            await client.disconnect()

    @staticmethod
    def run_async(factory):

        try:

            asyncio.get_running_loop()

        except RuntimeError:

            return asyncio.run(factory())

        result = []
        errors = []

        def worker():

            try:

                result.append(
                    asyncio.run(factory())
                )

            except Exception as exc:

                errors.append(exc)

        thread = threading.Thread(
            target=worker,
            daemon=False,
        )

        thread.start()
        thread.join()

        if errors:
            raise errors[0]

        return result[0]

    @classmethod
    def execute(
        cls,
        operation,
        config,
    ):

        credentials = cls.credentials()

        async def execute():

            from telethon.errors import (
                FloodWaitError,
                RPCError,
            )

            try:

                async with cls.connection(
                    credentials
                ) as client:

                    return await cls.dispatch(
                        client,
                        operation,
                        config,
                    )

            except FloodWaitError as exc:

                raise TelethonOperationError(

                    "Telegram rate limit reached. "

                    f"Retry after {exc.seconds} seconds."

                ) from None

            except RPCError as exc:

                raise TelethonOperationError(

                    "Telegram rejected operation: "

                    + type(exc).__name__

                ) from None

            except (
                OSError,
                TimeoutError,
            ):

                raise TelethonOperationError(
                    "Telegram connection failed"
                ) from None

        return cls.run_async(execute)

    @staticmethod
    def limit(value, maximum=100):

        if isinstance(value, bool):

            raise ValueError("Invalid limit")

        try:

            result = int(value)

        except (ValueError, TypeError):

            raise ValueError(
                "Limit must be an integer"
            ) from None

        if not 1 <= result <= maximum:

            raise ValueError(
                f"Limit must be between 1 and {maximum}"
            )

        return result

    @staticmethod
    def confirmation(config):

        if config.get("confirm_action") is not True:

            raise ValueError(
                "Confirm Action must be enabled"
            )

    @staticmethod
    def message_id(value):

        if isinstance(value, bool):

            raise ValueError("Invalid message ID")

        try:

            ident = int(value)

        except (TypeError, ValueError):

            raise ValueError(
                "Invalid message ID"
            ) from None

        if ident < 1:

            raise ValueError(
                "Message ID must be positive"
            )

        return ident

    @staticmethod
    def target(value):

        value = str(value or "").strip()

        if not value or len(value) > 200:

            raise ValueError(
                "Telegram target is required"
            )

        if value == "me":

            return value

        import re

        if re.fullmatch(
            r"-?[0-9]+",
            value,
        ):

            return int(value)

        if re.fullmatch(
            r"@?[A-Za-z][A-Za-z0-9_]{3,31}",
            value,
        ):

            return "@" + value.lstrip("@")

        if re.fullmatch(
            r"https://t\.me/[A-Za-z][A-Za-z0-9_]{3,31}/?",
            value,
        ):

            return "@" + value.rstrip("/").split("/")[-1]

        raise ValueError(
            "Use a Telegram username, numeric ID or public channel URL"
        )

    @staticmethod
    def entity_data(entity):

        from telethon import utils

        return {

            "id": getattr(
                entity,
                "id",
                None,
            ),

            "peer_id": utils.get_peer_id(entity),

            "type": type(entity).__name__,

            "username": getattr(
                entity,
                "username",
                None,
            ),

            "first_name": getattr(
                entity,
                "first_name",
                None,
            ),

            "last_name": getattr(
                entity,
                "last_name",
                None,
            ),

            "title": getattr(
                entity,
                "title",
                None,
            ),

            "is_bot": bool(
                getattr(entity, "bot", False)
            ),

        }

    @staticmethod
    def message_data(message):

        date = getattr(
            message,
            "date",
            None,
        )

        file = getattr(
            message,
            "file",
            None,
        )

        return {

            "message_id": message.id,

            "chat_id": getattr(
                message,
                "chat_id",
                None,
            ),

            "sender_id": getattr(
                message,
                "sender_id",
                None,
            ),

            "text": getattr(
                message,
                "raw_text",
                "",
            ) or "",

            "date": (
                date.isoformat()
                if date else None
            ),

            "outgoing": bool(
                getattr(message, "out", False)
            ),

            "has_media": bool(
                getattr(message, "media", None)
            ),

            "filename": (
                getattr(file, "name", None)
                if file else None
            ),

            "mime_type": (
                getattr(file, "mime_type", None)
                if file else None
            ),

            "size_bytes": (
                getattr(file, "size", None)
                if file else None
            ),

        }

    @classmethod
    async def resolve_entity(
        cls,
        client,
        value,
    ):

        target = cls.target(value)

        try:

            return await client.get_input_entity(
                target
            )

        except ValueError:

            # StringSession does not retain a complete
            # persistent entity cache. Load a bounded
            # set of existing dialogs when needed.

            if not isinstance(target, int):
                raise

            await client.get_dialogs(
                limit=100
            )

            return await client.get_input_entity(
                target
            )

    @classmethod
    async def dispatch(
        cls,
        client,
        operation,
        cfg,
    ):

        from telethon import functions, types

        if operation == "telethon.get_contacts":

            limit = cls.limit(
                cfg.get("limit", 50),
                maximum=200,
            )

            result = await client(

                functions.contacts.GetContactsRequest(
                    hash=0
                )

            )

            users = [

                cls.entity_data(user)

                for user in getattr(
                    result,
                    "users",
                    [],
                )[:limit]

                if isinstance(user, types.User)

            ]

            return {

                "ok": True,

                "contacts": users,

                "count": len(users),

            }

        if operation == "telethon.get_dialogs":

            limit = cls.limit(
                cfg.get("limit", 50),
                maximum=200,
            )

            dialogs = await client.get_dialogs(
                limit=limit
            )

            rows = []

            for dialog in dialogs:

                rows.append({

                    **cls.entity_data(
                        dialog.entity
                    ),

                    "name": dialog.name,

                    "unread_count": dialog.unread_count,

                    "is_user": dialog.is_user,

                    "is_group": dialog.is_group,

                    "is_channel": dialog.is_channel,

                })

            return {

                "ok": True,

                "dialogs": rows,

                "count": len(rows),

            }

        if operation == "telethon.resolve_username":

            entity = await client.get_entity(

                cls.target(
                    cfg.get("target")
                )

            )

            return {

                "ok": True,

                "entity": cls.entity_data(
                    entity
                ),

            }

        target = await cls.resolve_entity(

            client,

            cfg.get("target"),

        )

        if operation in (

            "telethon.get_message_history",

            "telethon.search_messages",

        ):

            limit = cls.limit(
                cfg.get("limit", 20)
            )

            params = {

                "limit": limit,

            }

            if operation == "telethon.search_messages":

                query = str(
                    cfg.get("query") or ""
                ).strip()

                if not 1 <= len(query) <= 500:

                    raise ValueError(
                        "Search query required"
                    )

                params["search"] = query

            messages = await client.get_messages(

                target,

                **params,

            )

            rows = [

                cls.message_data(message)

                for message in messages

                if isinstance(
                    message,
                    types.Message,
                )

            ]

            return {

                "ok": True,

                "messages": rows,

                "count": len(rows),

            }

        if operation == "telethon.join_channel":

            cls.confirmation(cfg)

            if not isinstance(
                target,
                types.InputPeerChannel,
            ):

                raise ValueError(
                    "Target must be a public channel or supergroup"
                )

            await client(

                functions.channels.JoinChannelRequest(
                    channel=target
                )

            )

            return {

                "ok": True,

                "joined": True,

            }

        if operation == "telethon.leave_channel":

            cls.confirmation(cfg)

            if not isinstance(
                target,
                types.InputPeerChannel,
            ):

                raise ValueError(
                    "Target must be a channel or supergroup"
                )

            await client(

                functions.channels.LeaveChannelRequest(
                    channel=target
                )

            )

            return {

                "ok": True,

                "left": True,

            }

        if operation == "telethon.get_participants":

            limit = cls.limit(
                cfg.get("limit", 20)
            )

            participants = await client.get_participants(

                target,

                limit=limit,

            )

            rows = [

                cls.entity_data(user)

                for user in participants

                if isinstance(user, types.User)

            ]

            return {

                "ok": True,

                "participants": rows,

                "count": len(rows),

            }

        if operation == "telethon.read_messages":

            cls.confirmation(cfg)

            ident = cls.message_id(
                cfg.get("message_id")
            )

            await client.send_read_acknowledge(

                target,

                max_id=ident,

            )

            return {

                "ok": True,

                "read": True,

                "message_id": ident,

            }

        if operation == "telethon.send_reaction":

            cls.confirmation(cfg)

            ident = cls.message_id(
                cfg.get("message_id")
            )

            reaction = str(
                cfg.get("reaction") or ""
            )

            if not 1 <= len(reaction) <= 16:

                raise ValueError(
                    "Invalid reaction"
                )

            await client(

                functions.messages.SendReactionRequest(

                    peer=target,

                    msg_id=ident,

                    reaction=[

                        types.ReactionEmoji(

                            emoticon=reaction,

                        )

                    ],

                )

            )

            return {

                "ok": True,

                "message_id": ident,

                "reaction": reaction,

            }

        if operation == "telethon.send_message":

            cls.confirmation(cfg)

            message = str(
                cfg.get("text") or ""
            ).strip()

            if not 1 <= len(message) <= 4096:

                raise ValueError(
                    "Message must contain 1 to 4096 characters"
                )

            # One explicitly configured recipient.
            # No bulk send or automatic contact harvesting.

            sent = await client.send_message(

                target,

                message,

                parse_mode=None,

                link_preview=False,

            )

            return {

                "ok": True,

                **cls.message_data(sent),

            }

        raise ValueError(

            f"Unsupported Telethon operation: {operation}"

        )