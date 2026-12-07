from __future__ import annotations

import re


def sanitize_telegraph(data):

    if not isinstance(data, dict):

        raise ValueError(
            "Telegraph credentials must be an object"
        )

    if set(data) - {"access_token"}:

        raise ValueError(
            "Unsupported Telegraph credential field"
        )

    token = str(
        data.get("access_token") or ""
    ).strip()

    if not re.fullmatch(
        r"[A-Za-z0-9_-]{20,512}",
        token,
    ):

        raise ValueError(
            "Invalid Telegraph access token"
        )

    return {
        "access_token": token,
    }