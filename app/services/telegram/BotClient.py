from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from typing import Any

from app.workflows.utils.Credentials import (
    credential_field,
)


class TelegramAPIError(RuntimeError):

    def __init__(
        self,
        message: str,
        code: int | None = None,
        retry_after: int | None = None,
    ):

        super().__init__(message)

        self.code = code
        self.retry_after = retry_after


class NoRedirect(urllib.request.HTTPRedirectHandler):

    def redirect_request(
        self,
        req,
        fp,
        code,
        msg,
        headers,
        newurl,
    ):

        raise TelegramAPIError(
            "Telegram redirects are disabled"
        )


class BotClient:

    TOKEN_PATTERN = re.compile(
        r"[0-9]{4,16}:[A-Za-z0-9_-]{20,}"
    )

    ALLOWED_METHODS = frozenset({

        # Bot

        "getMe",
        "setMyCommands",
        "getMyCommands",
        "deleteMyCommands",
        "setChatMenuButton",
        "getChatMenuButton",
        "setMyName",
        "getMyName",
        "setMyDescription",
        "getMyDescription",
        "setMyShortDescription",
        "getMyShortDescription",

        # Messages

        "sendMessage",
        "editMessageText",
        "editMessageCaption",
        "editMessageReplyMarkup",
        "deleteMessage",
        "forwardMessage",
        "copyMessage",
        "pinChatMessage",
        "unpinChatMessage",

        # Interactions

        "sendChatAction",
        "answerCallbackQuery",

        # Media

        "sendPhoto",
        "sendVideo",
        "sendAudio",
        "sendVoice",
        "sendDocument",
        "sendAnimation",
        "sendMediaGroup",
        "getFile",

        # Chats and Members

        "getChat",
        "getChatMember",
        "getChatMemberCount",
        "getChatAdministrators",
        "setChatTitle",
        "banChatMember",
        "unbanChatMember",
        "approveChatJoinRequest",
        "declineChatJoinRequest",

    })

    def __init__(
        self,
        token: str,
        timeout: int = 30,
    ):

        token = str(token or "").strip()

        if not self.TOKEN_PATTERN.fullmatch(token):

            raise ValueError(
                "Invalid Telegram bot credential"
            )

        self._token = token

        self.timeout = max(
            1,
            min(int(timeout), 120),
        )

        self._opener = urllib.request.build_opener(
            NoRedirect()
        )

    @classmethod
    def from_credentials(
        cls,
        timeout=30,
    ):

        token = credential_field(
            "telegram",
            "bot_token",
        )

        if not token:

            raise ValueError(
                "Telegram bot credential is required"
            )

        return cls(
            token,
            timeout,
        )

    def _error(
        self,
        data,
        default_message,
        default_code=None,
    ):

        if not isinstance(data, dict):
            data = {}

        parameters = data.get("parameters")

        if not isinstance(parameters, dict):
            parameters = {}

        message = str(
            data.get("description")
            or default_message
        ).replace(
            self._token,
            "[REDACTED]",
        )[:500]

        return TelegramAPIError(
            message,
            code=data.get(
                "error_code",
                default_code,
            ),
            retry_after=parameters.get(
                "retry_after"
            ),
        )

    def call(
        self,
        method: str,
        params: dict[str, Any] | None = None,
    ):

        if method not in self.ALLOWED_METHODS:

            raise ValueError(
                f"Unsupported Telegram method: {method}"
            )

        if params is not None and not isinstance(
            params,
            dict,
        ):

            raise ValueError(
                "Telegram parameters must be an object"
            )

        payload = json.dumps(
            {
                key: value
                for key, value in (params or {}).items()
                if value is not None
            },
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")

        if len(payload) > 1_000_000:

            raise ValueError(
                "Telegram request exceeds 1 MB"
            )

        request = urllib.request.Request(

            (
                "https://api.telegram.org/"
                f"bot{self._token}/{method}"
            ),

            data=payload,

            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
            },

            method="POST",
        )

        try:

            with self._opener.open(
                request,
                timeout=self.timeout,
            ) as response:

                raw = response.read(
                    5_000_001
                )

        except urllib.error.HTTPError as exc:

            try:

                data = json.loads(
                    exc.read(65536)
                )

            except Exception:

                data = {}

            raise self._error(
                data,
                f"Telegram HTTP error {exc.code}",
                exc.code,
            ) from None

        except (
            urllib.error.URLError,
            OSError,
            TimeoutError,
        ):

            raise TelegramAPIError(
                "Telegram connection failed; "
                "delivery may be uncertain"
            ) from None

        if len(raw) > 5_000_000:

            raise TelegramAPIError(
                "Telegram response exceeds 5 MB"
            )

        try:

            result = json.loads(raw)

        except (
            ValueError,
            UnicodeError,
        ):

            raise TelegramAPIError(
                "Invalid Telegram response"
            ) from None

        if (
            not isinstance(result, dict)
            or not result.get("ok")
        ):

            raise self._error(
                result,
                "Telegram request failed",
            )

        return result.get("result")
