from __future__ import annotations

import json
import mimetypes
import os
import re
import secrets
import tempfile
import urllib.error
import urllib.request

from pathlib import Path, PurePosixPath
from urllib.parse import quote, urlsplit
from typing import Any

from app.services.telegram.BotClient import (
    BotClient,
    TelegramAPIError,
)


class FileManager:

    UPLOAD_LIMIT = 50 * 1024 * 1024

    DOWNLOAD_LIMIT = 20 * 1024 * 1024

    PHOTO_LIMIT = 10 * 1024 * 1024

    MEDIA_METHODS = {
        "sendPhoto",
        "sendVideo",
        "sendAudio",
        "sendVoice",
        "sendDocument",
        "sendAnimation",
        "sendMediaGroup",
    }

    def __init__(
        self,
        client: BotClient,
        workdir: Path,
        source: Path | None = None,
    ):

        self.client = client
        self.workdir = Path(workdir).resolve()

        self.source = (
            Path(source).resolve()
            if source is not None
            else None
        )

    @staticmethod
    def safe_filename(value):

        name = str(value or "").strip()

        if (
            not name
            or name in (".", "..")
            or len(name) > 180
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
            or name.endswith((".", " "))
        ):
            raise ValueError("Invalid filename")

        reserved = {
            "CON", "PRN", "AUX", "NUL",
            *(f"COM{i}" for i in range(1, 10)),
            *(f"LPT{i}" for i in range(1, 10)),
        }

        if name.split(".")[0].upper() in reserved:
            raise ValueError("Reserved filename")

        return name

    def local_file(
        self,
        value,
        limit=None,
    ):

        raw = str(value or "").strip()

        if raw == "@source":

            if self.source is None:
                raise ValueError(
                    "No workflow source available"
                )

            path = self.source

        else:

            if not raw:
                raise ValueError("File path is required")

            path = Path(raw)

            if not path.is_absolute():
                path = self.workdir / path

            path = path.resolve()

        authorized = (
            path.is_relative_to(self.workdir)
            or path == self.source
        )

        if not authorized:
            raise ValueError(
                "File must belong to the current "
                "workflow workspace or source"
            )

        if not path.is_file():
            raise ValueError("Media file not found")

        maximum = (
            limit if limit is not None
            else self.UPLOAD_LIMIT
        )

        size = path.stat().st_size

        if size <= 0 or size > maximum:
            raise ValueError(
                f"Invalid file size. Maximum: "
                f"{maximum // (1024 * 1024)} MB"
            )

        return path

    @staticmethod
    def remote_url(value):

        text = str(value or "").strip()

        if len(text) > 4096:
            raise ValueError("URL is too long")

        parsed = urlsplit(text)

        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.port not in (None, 443)
            or parsed.fragment
        ):
            raise ValueError(
                "Media URL must be a public HTTPS URL"
            )

        import ipaddress
        import socket

        addresses = socket.getaddrinfo(
            parsed.hostname,
            443,
            type=socket.SOCK_STREAM,
        )

        if not addresses or any(
            not ipaddress.ip_address(
                entry[4][0]
            ).is_global
            for entry in addresses
        ):
            raise ValueError(
                "Private or local media URLs are blocked"
            )

        # Telegram fetches the URL. CLIPTORA does
        # not download remote media in this method.

        return text

    @staticmethod
    def file_id(value):

        text = str(value or "").strip()

        if not re.fullmatch(
            r"[A-Za-z0-9_-]{1,1024}",
            text,
        ):
            raise ValueError(
                "Invalid Telegram File ID"
            )

        return text

    def prepare(
        self,
        kind,
        value,
        limit=None,
    ):

        if kind == "file_id":
            return self.file_id(value)

        if kind == "url":
            return self.remote_url(value)

        if kind == "local_file":
            return self.local_file(
                value,
                limit=limit,
            )

        raise ValueError(
            "Unsupported Telegram media source"
        )

    @staticmethod
    def _encode_field(value):

        if isinstance(value, (dict, list, bool)):
            return json.dumps(
                value,
                ensure_ascii=False,
                allow_nan=False,
            )

        return str(value)

    def multipart(
        self,
        method,
        params,
        files,
    ):

        if method not in self.MEDIA_METHODS:
            raise ValueError(
                "Multipart method not supported"
            )

        boundary = (
            "CLIPTORA_"
            + secrets.token_hex(24)
        )

        body = bytearray()

        for key, value in params.items():

            if value is None:
                continue

            if not re.fullmatch(
                r"[A-Za-z0-9_]+", key
            ):
                raise ValueError(
                    "Invalid multipart field"
                )

            body.extend(
                (
                    f"--{boundary}\r\n"
                    f'Content-Disposition: form-data; '
                    f'name="{key}"\r\n\r\n'
                    f"{self._encode_field(value)}\r\n"
                ).encode("utf-8")
            )

        total_size = 0

        for key, path in files.items():

            if not re.fullmatch(
                r"[A-Za-z0-9_]+", key
            ):
                raise ValueError(
                    "Invalid file field name"
                )

            path = self.local_file(path)

            name = self.safe_filename(path.name)

            mime = (
                mimetypes.guess_type(name)[0]
                or "application/octet-stream"
            )

            with path.open("rb") as file:

                data = file.read(
                    self.UPLOAD_LIMIT + 1
                )

            total_size += len(data)

            if total_size > self.UPLOAD_LIMIT:
                raise ValueError(
                    "Total local upload exceeds 50 MB"
                )

            body.extend(
                (
                    f"--{boundary}\r\n"
                    f'Content-Disposition: form-data; '
                    f'name="{key}"; filename="{name}"\r\n'
                    f"Content-Type: {mime}\r\n\r\n"
                ).encode("utf-8")
            )

            body.extend(data)
            body.extend(b"\r\n")

        body.extend(
            f"--{boundary}--\r\n".encode("ascii")
        )

        request = urllib.request.Request(
            (
                "https://api.telegram.org/"
                f"bot{self.client._token}/{method}"
            ),
            data=bytes(body),
            headers={
                "Content-Type": (
                    "multipart/form-data; "
                    f"boundary={boundary}"
                ),
                "Accept": "application/json",
            },
            method="POST",
        )

        try:

            with self.client._opener.open(
                request,
                timeout=self.client.timeout,
            ) as response:

                raw = response.read(5_000_001)

        except urllib.error.HTTPError as exc:

            try:
                error = json.loads(
                    exc.read(65536)
                )
            except Exception:
                error = {}

            description = str(
                error.get("description")
                or f"Telegram HTTP error {exc.code}"
            ).replace(
                self.client._token,
                "[REDACTED]",
            )[:500]

            raise TelegramAPIError(
                description,
                code=exc.code,
                retry_after=(
                    error.get("parameters") or {}
                ).get("retry_after"),
            ) from None

        except (
            OSError,
            TimeoutError,
            urllib.error.URLError,
        ):

            raise TelegramAPIError(
                "Upload interrupted; "
                "delivery may be uncertain"
            ) from None

        if len(raw) > 5_000_000:
            raise TelegramAPIError(
                "Telegram response is too large"
            )

        try:
            result = json.loads(raw)
        except (ValueError, UnicodeError):
            raise TelegramAPIError(
                "Invalid Telegram upload response"
            ) from None

        if (
            not isinstance(result, dict)
            or not result.get("ok")
        ):
            raise TelegramAPIError(
                "Telegram upload rejected"
            )

        return result.get("result")

    def send(
        self,
        method,
        field,
        source_type,
        value,
        params,
    ):

        limit = (
            self.PHOTO_LIMIT
            if method == "sendPhoto"
            else self.UPLOAD_LIMIT
        )

        media = self.prepare(
            source_type,
            value,
            limit,
        )

        if isinstance(media, Path):

            return self.multipart(
                method,
                params,
                {field: media},
            )

        return self.client.call(
            method,
            {
                **params,
                field: media,
            },
        )

    def get_info(self, file_id):

        result = self.client.call(
            "getFile",
            {
                "file_id": self.file_id(file_id)
            },
        )

        if not isinstance(result, dict):
            raise TelegramAPIError(
                "Invalid Telegram file information"
            )

        return result

    def download(
        self,
        file_id,
        filename="",
        cancelled=None,
        progress=None,
    ):

        info = self.get_info(file_id)

        size = info.get("file_size")

        if (
            type(size) is int
            and size > self.DOWNLOAD_LIMIT
        ):
            raise ValueError(
                "Telegram file exceeds "
                "configured 20 MB download limit"
            )

        file_path = str(
            info.get("file_path") or ""
        )

        parts = PurePosixPath(file_path)

        if (
            not file_path
            or parts.is_absolute()
            or ".." in parts.parts
            or "\\" in file_path
            or not re.fullmatch(
                r"[A-Za-z0-9_./-]+",
                file_path,
            )
        ):
            raise ValueError(
                "Invalid Telegram download path"
            )

        name = self.safe_filename(
            filename or parts.name
        )

        directory = (
            self.workdir / "telegram_downloads"
        ).resolve()

        if not directory.is_relative_to(
            self.workdir
        ):
            raise ValueError(
                "Invalid download directory"
            )

        directory.mkdir(
            parents=True,
            exist_ok=True,
        )

        target = directory / (
            secrets.token_hex(8)
            + "_"
            + name
        )

        url = (
            "https://api.telegram.org/file/"
            f"bot{self.client._token}/"
            + quote(file_path, safe="/")
        )

        request = urllib.request.Request(
            url,
            method="GET",
        )

        temporary = None
        received = 0

        try:

            with tempfile.NamedTemporaryFile(
                dir=directory,
                suffix=".part",
                delete=False,
            ) as output:

                temporary = Path(output.name)

                with self.client._opener.open(
                    request,
                    timeout=self.client.timeout,
                ) as response:

                    while True:

                        if (
                            callable(cancelled)
                            and cancelled()
                        ):
                            raise RuntimeError(
                                "Download cancelled"
                            )

                        chunk = response.read(
                            256 * 1024
                        )

                        if not chunk:
                            break

                        received += len(chunk)

                        if received > self.DOWNLOAD_LIMIT:
                            raise ValueError(
                                "Download exceeds "
                                "configured maximum"
                            )

                        output.write(chunk)

                        if callable(progress):

                            progress({
                                "stage": "telegram_download",
                                "message": (
                                    "Downloading Telegram file"
                                ),
                                "bytes_received": received,
                                "progress": (
                                    min(
                                        99,
                                        int(
                                            received
                                            * 100
                                            / size
                                        ),
                                    )
                                    if type(size) is int
                                    and size > 0
                                    else 0
                                ),
                            })

            if received == 0:
                raise ValueError(
                    "Downloaded file is empty"
                )

            if (
                type(size) is int
                and size >= 0
                and received != size
            ):
                raise ValueError(
                    "Downloaded file size mismatch"
                )

            os.replace(temporary, target)
            temporary = None

        except (
            urllib.error.URLError,
            OSError,
        ):
            raise TelegramAPIError(
                "Telegram file download failed"
            ) from None

        finally:

            if temporary is not None:
                temporary.unlink(
                    missing_ok=True
                )

        return {
            "ok": True,
            "file_id": info.get("file_id"),
            "file_unique_id": info.get(
                "file_unique_id"
            ),
            "filename": target.name,
            "path": str(target),
            "size_bytes": received,
            "mime_type": (
                mimetypes.guess_type(name)[0]
                or "application/octet-stream"
            ),
        }