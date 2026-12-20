from __future__ import annotations

import json
import math
import re
from urllib.parse import urlsplit
from typing import Any


class TelegramInputError(ValueError):
    pass


class MessageParser:

    KEY = re.compile(r"[^\W\d][\w -]{0,79}", re.UNICODE)

    ALIASES = {
        "movie": "movie_title", "film": "movie_title", "movie title": "movie_title",
        "film title": "movie_title", "فيلم": "movie_title", "اسم الفيلم": "movie_title",
        "title": "title", "titre": "title", "العنوان": "title", "عنوان": "title",
        "description": "description", "وصف": "description", "الوصف": "description",
        "language": "language", "langue": "language", "اللغة": "language", "لغة": "language",
        "platform": "platform", "plateforme": "platform", "المنصة": "platform", "منصة": "platform",
        "account": "account_name", "account name": "account_name", "compte": "account_name",
        "الحساب": "account_name", "حساب": "account_name",
        "visibility": "visibility", "visibilité": "visibility", "الظهور": "visibility",
        "tags": "tags", "mots clés": "tags", "وسوم": "tags",
        "hashtags": "hashtags", "هاشتاغ": "hashtags",
    }

    @classmethod
    def canonical_key(cls, value: str) -> str:
        normalized = re.sub(r"\s+", " ", value.strip()).casefold()
        return cls.ALIASES.get(normalized, normalized.replace(" ", "_"))

    @staticmethod
    def split_command(text: str):
        text = str(text or "").strip()

        match = re.fullmatch(
            r"(/[A-Za-z0-9_]+)(?:@[A-Za-z0-9_]+)?"
            r"(?:\s+(.*))?",
            text,
            re.DOTALL,
        )

        if not match:
            return "", text

        return match.group(1), (match.group(2) or "").strip()

    @classmethod
    def key_value(cls, text: str) -> dict:

        result = {}
        current = None

        for line in text.splitlines():

            if not line.strip():
                continue

            key, separator, value = line.partition(":")

            key = key.strip()

            if not separator:
                if current is None:
                    raise TelegramInputError("Expected a named field in Key: Value format")
                result[current] = f"{result[current]}\n{line.strip()}".strip()
                continue

            if not cls.KEY.fullmatch(key):
                raise TelegramInputError("Expected a named field in Key: Value format")

            key = cls.canonical_key(key)

            if key in result:
                raise TelegramInputError(
                    f"Duplicate field: {key}"
                )

            result[key] = value.strip()
            current = key

        return result

    @staticmethod
    def convert(value: Any, kind: str):

        if kind in ("string", "text"):
            return str(value).strip()

        if kind == "integer":
            return int(value)

        if kind == "number":
            number = float(value)

            if not math.isfinite(number):
                raise ValueError("Invalid number")

            return number

        if kind == "boolean":

            text = str(value).strip().lower()

            if text in ("true", "yes", "1"):
                return True

            if text in ("false", "no", "0"):
                return False

            raise ValueError("Invalid boolean")

        if kind == "url":

            text = str(value).strip()
            parsed = urlsplit(text)

            if (
                parsed.scheme not in ("http", "https")
                or not parsed.hostname
                or parsed.username
                or parsed.password
            ):
                raise ValueError("Invalid HTTP URL")

            return text

        if kind in ("json", "array", "object"):

            result = (
                json.loads(value)
                if isinstance(value, str)
                else value
            )

            if kind == "array" and not isinstance(result, list):
                raise ValueError("Expected array")

            if kind == "object" and not isinstance(result, dict):
                raise ValueError("Expected object")

            return result

        raise ValueError(f"Unsupported input type: {kind}")

    @classmethod
    def parse(cls, text: str, settings: dict) -> dict:

        command, arguments = cls.split_command(text)

        mode = settings.get("input_format", "text")

        if mode == "text" and ":" in arguments:
            meaningful = [line for line in arguments.splitlines() if line.strip()]
            named = [line.partition(":")[0].strip() for line in meaningful if ":" in line]
            if len(named) >= 2 or any(cls.canonical_key(name) in set(cls.ALIASES.values()) for name in named):
                mode = "key_value"

        if mode == "key_value":

            values = cls.key_value(arguments)

        elif mode == "json":

            values = json.loads(arguments or "{}")

            if not isinstance(values, dict):
                raise TelegramInputError(
                    "Expected a JSON object"
                )

        else:

            values = {
                "message": arguments
            }

        fields = settings.get("dynamic_inputs") or []

        if len(fields) > 100:
            raise TelegramInputError("Too many input fields")

        for field in fields:

            if not isinstance(field, dict):
                continue

            name = str(field.get("name") or "").strip()

            if not cls.KEY.fullmatch(name):
                raise TelegramInputError(
                    "Invalid dynamic input name"
                )

            value = values.get(name)

            if value is None or value == "":
                value = field.get("default")

            if value is None or value == "":

                if field.get("required"):
                    raise TelegramInputError(
                        f"Missing required field: {name}"
                    )

                continue

            try:
                values[name] = cls.convert(
                    value,
                    field.get("type") or "string",
                )

            except (ValueError, TypeError, OverflowError):
                raise TelegramInputError(
                    f"Invalid value for field: {name}"
                ) from None

        return {
            "command": command,
            "arguments": arguments,
            "args": arguments.split(),
            "values": values,
            "original_message": text,
        }
