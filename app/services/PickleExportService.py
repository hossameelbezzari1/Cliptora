from __future__ import annotations

import re
import logging

from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

from app.core.Database import SessionLocal
from app.models import BrowserConnection
from app.services.BrowserBridgeService import browser_bridge

from app.workflows.nodes.browser.Pickle import (
    FILE_LOCK,
    account_path,
    normalize_name,
    save_data,
    load_data,
    file_info,
)


logger = logging.getLogger(__name__)


class PickleExportService:

    @staticmethod
    def platform_from_hostname(hostname: str) -> str:
        hostname = hostname.strip().lower()
        hostname = hostname.removeprefix("www.")

        platform = re.sub(
            r"\.(com|net|org|ma|io|fr)$",
            "",
            hostname,
        )

        platform = re.sub(
            r"[^a-z0-9_-]",
            "_",
            platform,
        )

        return normalize_name(platform)

    @classmethod
    def export(
        cls,
        connection_id: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:

        result = {
            "type": "pickle_export_result",
            "request_id": str(
                payload.get("request_id") or ""
            )[:80],
            "ok": False,
        }

        try:
            browser_bridge.rate_check(
                f"pickle:{connection_id}",
                limit=20,
            )

            with SessionLocal() as db:
                connection = db.get(
                    BrowserConnection,
                    connection_id,
                )

                if connection is None:
                    raise ValueError(
                        "Browser connection not found"
                    )

                if connection.status != "online":
                    raise ValueError(
                        "Browser connection is offline"
                    )

                user_id = int(connection.user_id)

            raw_origin = payload.get("origin")

            if (
                not isinstance(raw_origin, str)
                or len(raw_origin) > 2048
            ):
                raise ValueError("Invalid origin")

            origin = urlsplit(raw_origin)

            if (
                origin.scheme not in {"http", "https"}
                or not origin.hostname
                or origin.username
                or origin.password
                or origin.query
                or origin.fragment
                or origin.path not in {"", "/"}
            ):
                raise ValueError("Invalid website origin")

            hostname = origin.hostname.lower()

            platform = cls.platform_from_hostname(
                hostname
            )

            account = normalize_name(
                payload.get("account_name")
            )

            path = account_path(platform, account)

            data = {
                "version": 1,
                "kind": "browser_account_reference",
                "platform": platform,
                "account_name": account,
                "hostname": hostname,
                "origin": (
                    f"{origin.scheme}://{origin.netloc}"
                ),
                "owner_id": user_id,
                "connection_id": connection_id,
                "connection_method": "browser_bridge",
                "exported_at": datetime.now(
                    timezone.utc
                ).isoformat(),
            }

            overwrite = payload.get("overwrite") is True

            with FILE_LOCK:

                if path.exists():

                    if not overwrite:
                        raise FileExistsError(
                            "Account file already exists"
                        )

                    existing = load_data(path)

                    if (
                        not isinstance(existing, dict)
                        or existing.get("kind")
                        != "browser_account_reference"
                        or existing.get("owner_id") != user_id
                        or existing.get("hostname") != hostname
                        or existing.get("account_name") != account
                    ):
                        raise ValueError(
                            "Cannot replace an unrelated account file"
                        )

                save_data(
                    path,
                    data,
                    overwrite=overwrite,
                )

                result["file"] = file_info(path)

            result["ok"] = True

        except FileExistsError:
            result["error"] = (
                "File already exists. "
                "Enable overwrite to replace it."
            )

        except (ValueError, TypeError) as exc:
            result["error"] = str(exc)

        except Exception:
            logger.exception("Pickle reference export failed")

            result["error"] = (
                "Unable to save Pickle file"
            )

        return result