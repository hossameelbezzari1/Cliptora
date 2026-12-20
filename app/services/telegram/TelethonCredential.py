from __future__ import annotations

import re


def sanitize_telethon(data):

    if not isinstance(data, dict):

        raise ValueError(
            "Telethon credentials must be an object"
        )

    allowed = {
        "api_id",
        "api_hash",
        "session",
    }

    if set(data) - allowed:

        raise ValueError(
            "Unsupported Telethon credential field"
        )

    raw_id = data.get("api_id")

    if isinstance(raw_id, bool):

        raise ValueError(
            "Invalid Telegram API ID"
        )

    try:

        api_id = int(raw_id)

    except (TypeError, ValueError):

        raise ValueError(
            "Valid Telegram API ID required"
        ) from None

    if not 1 <= api_id <= 2147483647:

        raise ValueError(
            "Invalid Telegram API ID"
        )

    api_hash = str(
        data.get("api_hash") or ""
    ).strip()

    if not re.fullmatch(
        r"[a-fA-F0-9]{32}",
        api_hash,
    ):

        raise ValueError(
            "Invalid Telegram API Hash"
        )

    session = str(
        data.get("session") or ""
    ).strip()

    if not 100 <= len(session) <= 4096:

        raise ValueError(
            "An authorized Telegram session is required"
        )

    try:

        from telethon.sessions import StringSession

        parsed = StringSession(session)

        if not parsed.auth_key:

            raise ValueError(
                "Missing authorization key"
            )

    except Exception:

        raise ValueError(
            "Invalid Telegram StringSession"
        ) from None

    return {

        "api_id": api_id,

        "api_hash": api_hash.lower(),

        "session": session,

    }