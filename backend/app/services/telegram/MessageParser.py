from __future__ import annotations

import json
import math
import re
from urllib.parse import urlsplit
from typing import Any


class TelegramInputError(ValueError):
    pass


class MessageParser:

    KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,79}")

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

        for line in text.splitlines():

            if not line.strip():
                continue

            key, separator, value = line.partition(":")

            key = key.strip()

            if not separator or not cls.KEY.fullmatch(key):
                raise TelegramInputError(
                    "Expected a named field in Key: Value format"
                )

            if key in result:
                raise TelegramInputError(
                    f"Duplicate field: {key}"
                )

            result[key] = value.strip()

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