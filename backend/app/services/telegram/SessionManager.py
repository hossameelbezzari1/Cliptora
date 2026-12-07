from __future__ import annotations

import json
import re

from datetime import timedelta

from sqlalchemy import select

from app.core.Database import SessionLocal
from app.models.Timestamps import now
from app.models.TelegramExecution import (
    TelegramConversationSession,
)

from app.workflows.utils.Credentials import _owner


class SessionManager:

    @classmethod
    def execute(
        cls,
        node,
        chat_id,
        action,
        session_key,
        values=None,
        ttl_seconds=86400,
    ):

        owner = _owner.get()

        credential_id = (
            node.get("settings") or {}
        ).get("credential_id")

        if owner is None or type(credential_id) is not int:

            raise ValueError(
                "Owner and credential required"
            )

        key = str(session_key or "").strip()

        if not re.fullmatch(
            r"[A-Za-z0-9_.:-]{1,100}",
            key,
        ):
            raise ValueError("Invalid session key")

        if action not in (
            "get",
            "set",
            "merge",
            "delete",
            "exists",
        ):
            raise ValueError(
                "Unsupported session action"
            )

        ttl = int(ttl_seconds)

        if not 60 <= ttl <= 30 * 86400:
            raise ValueError(
                "Session TTL must be 60 seconds "
                "to 30 days"
            )

        with SessionLocal() as db:

            row = db.scalar(
                select(
                    TelegramConversationSession
                ).where(
                    TelegramConversationSession.user_id
                    == owner,
                    TelegramConversationSession.credential_id
                    == credential_id,
                    TelegramConversationSession.chat_id
                    == str(chat_id),
                    TelegramConversationSession.session_key
                    == key,
                ).with_for_update()
            )

            if row and row.expires_at <= now():

                db.delete(row)
                db.flush()

                row = None

            if action == "exists":

                db.commit()

                return {
                    "ok": True,
                    "exists": row is not None,
                    "session_key": key,
                }

            if action == "get":

                result = (
                    json.loads(row.data_json)
                    if row else {}
                )

                db.commit()

                return {
                    "ok": True,
                    "exists": row is not None,
                    "session_key": key,
                    "values": result,
                }

            if action == "delete":

                if row:
                    db.delete(row)

                db.commit()

                return {
                    "ok": True,
                    "deleted": row is not None,
                    "session_key": key,
                }

            if not isinstance(values, dict):
                raise ValueError(
                    "Session values must be an object"
                )

            result = {}

            if action == "merge" and row:
                result = json.loads(row.data_json)

            result.update(values)

            encoded = json.dumps(
                result,
                ensure_ascii=False,
                allow_nan=False,
            )

            if len(encoded.encode("utf-8")) > 60000:
                raise ValueError(
                    "Session data exceeds 60 KB"
                )

            expiry = now() + timedelta(
                seconds=ttl
            )

            if row is None:

                row = TelegramConversationSession(
                    user_id=owner,
                    credential_id=credential_id,
                    chat_id=str(chat_id),
                    session_key=key,
                    data_json=encoded,
                    expires_at=expiry,
                )

                db.add(row)

            else:

                row.data_json = encoded
                row.expires_at = expiry

            db.commit()

            return {
                "ok": True,
                "exists": True,
                "session_key": key,
                "values": result,
                "expires_at": expiry.isoformat(),
            }