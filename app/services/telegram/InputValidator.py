from __future__ import annotations

import json
import math
import re

from datetime import date
from urllib.parse import urlsplit


class InputValidator:

    @staticmethod
    def name(value):

        name = str(value or "").strip()

        if not re.fullmatch(
            r"[A-Za-z_][A-Za-z0-9_]{0,79}",
            name,
        ):
            raise ValueError("Invalid variable name")

        return name

    @classmethod
    def validate(cls, value, kind="text"):

        text = str(value or "").strip()

        if not text:
            raise ValueError("Response is required")

        if kind in ("text", "string"):

            if len(text) > 4096:
                raise ValueError("Text is too long")

            return text

        if kind == "integer":
            return int(text)

        if kind == "number":

            number = float(text)

            if not math.isfinite(number):
                raise ValueError("Invalid number")

            return number

        if kind == "boolean":

            normalized = text.casefold()

            if normalized in (
                "true", "yes", "1", "oui",
            ):
                return True

            if normalized in (
                "false", "no", "0", "non",
            ):
                return False

            raise ValueError("Expected yes or no")

        if kind == "url":

            parsed = urlsplit(text)

            if (
                parsed.scheme not in ("http", "https")
                or not parsed.hostname
                or parsed.username
                or parsed.password
            ):
                raise ValueError("Invalid HTTP URL")

            return text

        if kind == "date":
            return date.fromisoformat(text).isoformat()

        if kind in ("json", "object", "array"):

            def invalid_constant(value):
                raise ValueError("Invalid JSON number")

            result = json.loads(
                text,
                parse_constant=invalid_constant,
            )

            if kind == "array" and not isinstance(
                result, list
            ):
                raise ValueError("Expected JSON array")

            if kind == "object" and not isinstance(
                result, dict
            ):
                raise ValueError("Expected JSON object")

            return result

        raise ValueError(
            f"Unsupported response type: {kind}"
        )