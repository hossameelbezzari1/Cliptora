from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request

from datetime import date

from app.services.telegram.TelegraphContent import (
    TelegraphContent,
)

from app.services.telegram.TelegraphCredential import (
    sanitize_telegraph,
)

from app.workflows.utils.Credentials import (
    credential_field,
)


class TelegraphAPIError(RuntimeError):

    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):

    def redirect_request(
        self, req, fp, code, msg, headers, newurl
    ):

        raise TelegraphAPIError(
            "Telegraph API redirects are disabled"
        )


class TelegraphClient:

    API_URL = "https://api.telegra.ph/"

    METHODS = frozenset({

        "createAccount",

        "getAccountInfo",

        "editAccountInfo",

        "createPage",

        "editPage",

        "getPage",

        "getPageList",

        "getViews",

    })

    AUTH_METHODS = frozenset({

        "getAccountInfo",

        "editAccountInfo",

        "createPage",

        "editPage",

        "getPageList",

    })

    def __init__(
        self,
        access_token=None,
        timeout=30,
    ):

        self._token = None

        if access_token:

            self._token = sanitize_telegraph({

                "access_token": access_token,

            })["access_token"]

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
            "telegraph",
            "access_token",
        )

        if not token:

            raise ValueError(
                "Select a Telegraph credential"
            )

        return cls(
            token,
            timeout,
        )

    @staticmethod
    def public_result(value):

        if isinstance(value, list):

            return [

                TelegraphClient.public_result(item)

                for item in value

            ]

        if isinstance(value, dict):

            return {

                key: TelegraphClient.public_result(item)

                for key, item in value.items()

                if key not in (

                    "access_token",

                    "auth_url",

                )

            }

        return value

    def call(
        self,
        method,
        params=None,
        private_result=False,
    ):

        if method not in self.METHODS:

            raise ValueError(
                "Unsupported Telegraph API method"
            )

        if private_result and method != "createAccount":

            raise ValueError(
                "Private response is not permitted"
            )

        params = dict(params or {})

        if "access_token" in params:

            raise ValueError(
                "Use the credential manager for access tokens"
            )

        if method in self.AUTH_METHODS:

            if not self._token:

                raise ValueError(
                    "Telegraph credential is required"
                )

            params["access_token"] = self._token

        fields = {}

        for key, value in params.items():

            if value is None:

                continue

            if isinstance(
                value,
                (dict, list, bool),
            ):

                fields[key] = json.dumps(

                    value,

                    ensure_ascii=False,

                    allow_nan=False,

                )

            else:

                fields[key] = str(value)

        payload = urllib.parse.urlencode(
            fields
        ).encode("utf-8")

        request = urllib.request.Request(

            self.API_URL + method,

            data=payload,

            headers={

                "Content-Type": (
                    "application/x-www-form-urlencoded"
                ),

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

            raise TelegraphAPIError(

                f"Telegraph HTTP error {exc.code}"

            ) from None

        except (
            urllib.error.URLError,
            TimeoutError,
            OSError,
        ):

            raise TelegraphAPIError(

                "Telegraph connection failed; "
                "publication status may be uncertain"

            ) from None

        if len(raw) > 5_000_000:

            raise TelegraphAPIError(
                "Telegraph response exceeds 5 MB"
            )

        try:

            result = json.loads(raw)

        except (
            ValueError,
            UnicodeError,
        ):

            raise TelegraphAPIError(
                "Invalid Telegraph response"
            ) from None

        if (
            not isinstance(result, dict)
            or result.get("ok") is not True
        ):

            error = str(

                result.get("error", "API_ERROR")

                if isinstance(result, dict)

                else "API_ERROR"

            )

            if not re.fullmatch(
                r"[A-Z][A-Z0-9_]{0,79}",
                error,
            ):

                error = "API_ERROR"

            raise TelegraphAPIError(error)

        data = result.get("result")

        if private_result:

            return data

        return self.public_result(data)

    @staticmethod
    def text(value, name, maximum, required=False):

        value = str(
            value or ""
        ).strip()

        if required and not value:

            raise ValueError(
                f"{name} is required"
            )

        if len(value) > maximum:

            raise ValueError(
                f"{name} exceeds {maximum} characters"
            )

        return value

    @staticmethod
    def path(value):

        value = str(
            value or ""
        ).strip()

        if value.startswith(
            ("https://", "http://")
        ):

            parsed = urllib.parse.urlsplit(
                value
            )

            if (

                parsed.hostname != "telegra.ph"

                or parsed.username

                or parsed.password

                or parsed.port not in (None, 80, 443)

            ):

                raise ValueError(
                    "Expected a telegra.ph page URL"
                )

            value = urllib.parse.unquote(
                parsed.path
            ).strip("/")

        if not re.fullmatch(

            r"[\w.-]{1,512}",

            value,

            flags=re.UNICODE,

        ):

            raise ValueError(
                "Invalid Telegraph page path"
            )

        if value in (".", ".."):

            raise ValueError(
                "Invalid Telegraph page path"
            )

        return value

    @staticmethod
    def confirmation(config):

        if config.get("confirm_action") is not True:

            raise ValueError(
                "Enable Confirm Action before publishing "
                "or modifying a Telegraph account or page"
            )

    def account_params(
        self,
        config,
        required=False,
    ):

        result = {}

        if required or config.get("short_name"):

            result["short_name"] = self.text(

                config.get("short_name"),

                "Account name",

                32,

                required,

            )

        for key, maximum in (

            ("author_name", 128),

            ("author_url", 512),

        ):

            if config.get(key) is not None:

                value = self.text(

                    config.get(key),

                    key,

                    maximum,

                )

                if key == "author_url" and value:

                    TelegraphContent.safe_url(value)

                result[key] = value

        return result

    def page_params(self, config):

        result = {

            "title": self.text(

                config.get("title"),

                "Page title",

                256,

                True,

            ),

            "content": TelegraphContent.build(

                config.get("content_format", "text"),

                config.get("content"),

            ),

            "return_content": bool(

                config.get("return_content", True)

            ),

        }

        for key, maximum in (

            ("author_name", 128),

            ("author_url", 512),

        ):

            if config.get(key):

                value = self.text(

                    config[key],

                    key,

                    maximum,

                )

                if key == "author_url":

                    TelegraphContent.safe_url(value)

                result[key] = value

        return result

    @staticmethod
    def view_params(config):

        params = {

            "path": TelegraphClient.path(

                config.get("path")

            ),

        }

        year = int(
            config.get("year") or 0
        )

        month = int(
            config.get("month") or 0
        )

        day = int(
            config.get("day") or 0
        )

        hour = int(

            config.get("hour", -1)

            if config.get("hour") is not None

            else -1

        )

        if year:

            if not 2000 <= year <= 2100:

                raise ValueError(
                    "Invalid year"
                )

            params["year"] = year

        if month:

            if not year or not 1 <= month <= 12:

                raise ValueError(
                    "Month requires a valid year"
                )

            params["month"] = month

        if day:

            if not year or not month:

                raise ValueError(
                    "Day requires year and month"
                )

            date(year, month, day)

            params["day"] = day

        if hour != -1:

            if not day or not 0 <= hour <= 23:

                raise ValueError(
                    "Hour requires a valid date"
                )

            params["hour"] = hour

        return params

    def execute(
        self,
        operation,
        config,
    ):

        if operation == "telegraph.get_account_info":

            return self.call(

                "getAccountInfo",

                {

                    "fields": [

                        "short_name",

                        "author_name",

                        "author_url",

                        "page_count",

                    ],

                },

            )

        if operation == "telegraph.edit_account":

            self.confirmation(config)

            params = self.account_params(
                config
            )

            if not params:

                raise ValueError(
                    "No account changes supplied"
                )

            return self.call(
                "editAccountInfo",
                params,
            )

        if operation == "telegraph.create_page":

            self.confirmation(config)

            return self.call(

                "createPage",

                self.page_params(config),

            )

        if operation == "telegraph.edit_page":

            self.confirmation(config)

            return self.call(

                "editPage",

                {

                    **self.page_params(config),

                    "path": self.path(

                        config.get("path")

                    ),

                },

            )

        if operation == "telegraph.get_page":

            return self.call(

                "getPage",

                {

                    "path": self.path(

                        config.get("path")

                    ),

                    "return_content": bool(

                        config.get("return_content", True)

                    ),

                },

            )

        if operation == "telegraph.get_page_list":

            offset = int(
                config.get("offset") or 0
            )

            limit = int(
                config.get("limit", 50)
            )

            if offset < 0 or not 1 <= limit <= 200:

                raise ValueError(
                    "Invalid page list pagination"
                )

            return self.call(

                "getPageList",

                {

                    "offset": offset,

                    "limit": limit,

                },

            )

        if operation == "telegraph.get_views":

            return self.call(

                "getViews",

                self.view_params(config),

            )

        raise ValueError(

            f"Unsupported Telegraph operation: {operation}"

        )