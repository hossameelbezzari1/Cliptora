"""Synchronous workflow driver for the authenticated CLIPTORA Browser Agent.

The WebSocket remains owned by FastAPI's event loop. Workflow worker threads only
enqueue commands and wait on threading events, so they never call asyncio.run or
block the socket loop.
"""
from __future__ import annotations

import uuid
import asyncio
from typing import Any, Iterable

from app.core.Database import SessionLocal
from app.models import BrowserConnection
from app.services.BrowserBridgeService import BrowserBridgeService, browser_bridge
from app.workflows.nodes.browser.Browser import _public_url


class BrowserBridgeDriver:
    def __init__(
        self, *, connection_id: str, user_id: int, allowed_hosts: list[str],
        command_timeout_ms: int = 15_000, navigation_timeout_ms: int = 90_000,
        maximum_actions: int = 100, workflow_run_id: int | None = None,
        node_id: str = "browser.extension", keep_tab_open: bool = False,
        close_managed_tabs: bool = True, session_id: str | None = None,
        cancelled=None, progress=None, service: BrowserBridgeService = browser_bridge,
    ) -> None:
        with SessionLocal() as db:
            row = db.get(BrowserConnection, connection_id)
            if row is None or row.user_id != user_id:
                raise ValueError("Selected Browser Agent connection is unavailable")
            if row.status != "online":
                raise RuntimeError("Selected Browser Agent is offline")
        self.connection_id = connection_id
        self.user_id = user_id
        self.allowed_hosts = [str(host).casefold().rstrip(".") for host in allowed_hosts]
        if not self.allowed_hosts:
            raise ValueError("Browser Agent requires at least one allowed host")
        self.command_timeout_ms = max(100, min(int(command_timeout_ms), 600_000))
        self.navigation_timeout_ms = max(1000, min(int(navigation_timeout_ms), 600_000))
        self.maximum_actions = max(1, min(int(maximum_actions), 500))
        self.workflow_run_id = workflow_run_id
        self.node_id = node_id
        self.keep_tab_open = bool(keep_tab_open)
        self.close_managed_tabs = bool(close_managed_tabs)
        self.session_id = session_id or f"session_{uuid.uuid4().hex}"
        self.cancelled = cancelled
        self.progress = progress
        self.service = service
        self.tab_id: int | None = None
        self.actions = 0
        self.closed = False
        self._temporary_downloads: list[int] = []

    def _command(self, command: str, parameters: dict[str, Any] | None = None,
                 *, timeout_ms: int | None = None, tab_id: int | None = None) -> dict[str, Any]:
        if self.closed:
            raise RuntimeError("Browser Agent session is closed")
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            pass
        else:
            raise RuntimeError("BrowserBridgeDriver must run in a workflow worker thread, not the FastAPI event loop")
        self.actions += 1
        if self.actions > self.maximum_actions:
            raise RuntimeError("Browser Agent maximum action count exceeded")
        budget = timeout_ms or self.command_timeout_ms
        item = self.service.queue_command(
            connection_id=self.connection_id, session_id=self.session_id,
            command=command, parameters=parameters or {}, allowed_hosts=self.allowed_hosts,
            tab_id=self.tab_id if tab_id is None else tab_id, workflow_run_id=self.workflow_run_id,
            node_id=self.node_id, timeout_ms=budget,
        )
        result = self.service.wait_for_command(item, budget, self.cancelled, self.progress)
        result_tab = result.get("tab_id")
        if type(result_tab) is int:
            self.tab_id = result_tab
        return result

    def open(self, url: str) -> dict[str, Any]:
        checked = _public_url(url, self.allowed_hosts)
        return self._command("navigate", {"url": checked, "timeout_ms": self.navigation_timeout_ms},
                             timeout_ms=self.navigation_timeout_ms)

    navigate = open

    def reload(self) -> dict[str, Any]: return self._command("reload", {"timeout_ms": self.navigation_timeout_ms}, timeout_ms=self.navigation_timeout_ms)
    def back(self) -> dict[str, Any]: return self._command("back", {"timeout_ms": self.navigation_timeout_ms}, timeout_ms=self.navigation_timeout_ms)
    def forward(self) -> dict[str, Any]: return self._command("forward", {"timeout_ms": self.navigation_timeout_ms}, timeout_ms=self.navigation_timeout_ms)
    def get_url(self) -> str: return str(self._command("get_url").get("url") or "")
    def get_title(self) -> str: return str(self._command("get_title").get("title") or "")

    def new_tab(self, url: str | None = None, active: bool = True) -> dict[str, Any]:
        params: dict[str, Any] = {"active": active}
        if url:
            params["url"] = _public_url(url, self.allowed_hosts)
            params["timeout_ms"] = self.navigation_timeout_ms
        return self._command("new_tab", params, timeout_ms=self.navigation_timeout_ms)

    def switch_tab(self, tab_id: int | None = None, index: int | None = None) -> dict[str, Any]:
        params = {"tab_id": tab_id} if tab_id is not None else {"index": index or 0}
        return self._command("switch_tab", params, tab_id=tab_id)

    def activate_tab(self, tab_id: int | None = None) -> dict[str, Any]:
        return self._command("activate_tab", {"tab_id": tab_id or self.tab_id}, tab_id=tab_id)

    def close_tab(self, tab_id: int | None = None) -> dict[str, Any]:
        return self._command("close_tab", {"tab_id": tab_id or self.tab_id}, tab_id=tab_id)

    def list_tabs(self) -> list[dict[str, Any]]:
        value = self._command("list_tabs").get("tabs")
        return value if isinstance(value, list) else []

    def click(self, target: Any) -> dict[str, Any]: return self._command("click", {"target": target})
    def double_click(self, target: Any) -> dict[str, Any]: return self._command("double_click", {"target": target})
    def fill(self, target: Any, value: Any) -> dict[str, Any]: return self._command("fill", {"target": target, "value": value})
    def type(self, target: Any, value: Any, delay_ms: int = 0) -> dict[str, Any]: return self._command("type", {"target": target, "value": value, "delay_ms": delay_ms})
    def clear(self, target: Any) -> dict[str, Any]: return self._command("clear", {"target": target})
    def select(self, target: Any, value: Any) -> dict[str, Any]: return self._command("select", {"target": target, "value": value})
    def check(self, target: Any) -> dict[str, Any]: return self._command("check", {"target": target})
    def uncheck(self, target: Any) -> dict[str, Any]: return self._command("uncheck", {"target": target})
    def exists(self, target: Any) -> bool: return bool(self._command("exists", {"target": target}).get("exists"))
    def is_visible(self, target: Any) -> bool: return bool(self._command("is_visible", {"target": target}).get("visible"))
    def is_enabled(self, target: Any) -> bool: return bool(self._command("is_enabled", {"target": target}).get("enabled"))
    def get_text(self, target: Any) -> str: return str(self._command("extract_text", {"target": target}).get("text") or "")
    def get_attribute(self, target: Any, attribute: str) -> Any: return self._command("get_attribute", {"target": target, "attribute": attribute}).get("value")
    def find_elements(self, target: Any, limit: int = 100) -> list[dict[str, Any]]: return list(self._command("find_elements", {"target": target, "limit": limit}).get("elements") or [])
    def count_elements(self, target: Any) -> int: return int(self._command("count_elements", {"target": target}).get("count") or 0)
    def scroll_into_view(self, target: Any) -> dict[str, Any]: return self._command("scroll_into_view", {"target": target})

    def wait_for(self, target: Any, timeout_ms: int | None = None, state: str = "visible") -> dict[str, Any]:
        budget = timeout_ms or self.command_timeout_ms
        return self._command("wait_for_element", {"target": target, "timeout_ms": budget, "state": state}, timeout_ms=budget)

    wait_for_element = wait_for

    def wait_for_navigation(self, timeout_ms: int | None = None, url_contains: str = "") -> dict[str, Any]:
        budget = timeout_ms or self.navigation_timeout_ms
        params: dict[str, Any] = {"timeout_ms": budget}
        if url_contains: params["url_contains"] = url_contains
        return self._command("wait_for_navigation", params, timeout_ms=budget)

    def wait(self, milliseconds: int) -> dict[str, Any]:
        return self._command("wait", {"milliseconds": max(0, min(int(milliseconds), 600_000))},
                             timeout_ms=max(self.command_timeout_ms, int(milliseconds) + 1000))

    def press(self, key: str, target: Any | None = None) -> dict[str, Any]:
        params: dict[str, Any] = {"key": key}
        if target is not None: params["target"] = target
        return self._command("press", params)

    def hover(self, target: Any) -> dict[str, Any]: return self._command("hover", {"target": target})
    def scroll(self, pixels: int = 600, target: Any | None = None) -> dict[str, Any]:
        params: dict[str, Any] = {"pixels": pixels}
        if target is not None: params["target"] = target
        return self._command("scroll", params)
    def mouse_move(self, **kwargs) -> dict[str, Any]: return self._command("mouse_move", kwargs)
    def mouse_click(self, **kwargs) -> dict[str, Any]: return self._command("mouse_click", kwargs)
    def mouse_drag(self, **kwargs) -> dict[str, Any]: return self._command("mouse_drag", kwargs)

    def snapshot(self, max_elements: int = 120, max_text_chars: int = 6500) -> dict[str, Any]:
        return self._command("snapshot", {"max_elements": max_elements, "max_text_chars": max_text_chars})
    def screenshot(self, *, full_page: bool = False) -> dict[str, Any]:
        return self._command("screenshot", {"format": "png", "full_page": full_page})
    def get_visible_text(self, max_chars: int = 10_000) -> str:
        return str(self._command("get_visible_text", {"max_chars": max_chars}).get("text") or "")

    def download(self, url: str, filename: str | None = None) -> dict[str, Any]:
        params = {"url": _public_url(url, self.allowed_hosts)}
        if filename: params["filename"] = filename
        return self._command("download", params, timeout_ms=self.navigation_timeout_ms)
    def download_status(self, download_id: int) -> dict[str, Any]: return self._command("download_status", {"download_id": download_id})
    def cancel_download(self, download_id: int) -> dict[str, Any]: return self._command("cancel_download", {"download_id": download_id})
    def _media_parameters(self, target: Any, media_asset_id: int, filename: str) -> dict[str, Any]:
        if type(media_asset_id) is not int or media_asset_id < 1:
            raise ValueError("A project-owned media asset is required")
        token = self.service.command_media_token(media_asset_id, self.user_id, self.navigation_timeout_ms // 1000 + 60)
        return {
            "target": target,
            "media_url": f"/api/v1/browser-bridge/command-media/{media_asset_id}?token={token}",
            "filename": filename,
        }

    def select_file(self, target: Any, media_asset_id: int, filename: str = "") -> dict[str, Any]:
        result = self._command("select_file", self._media_parameters(target, media_asset_id, filename), timeout_ms=self.navigation_timeout_ms)
        if type(result.get("download_id")) is int:
            self._temporary_downloads.append(result["download_id"])
        return result

    def upload_media(self, target: Any, media_asset_id: int, filename: str = "") -> dict[str, Any]:
        result = self._command("upload_media", self._media_parameters(target, media_asset_id, filename), timeout_ms=self.navigation_timeout_ms)
        if type(result.get("download_id")) is int:
            self._temporary_downloads.append(result["download_id"])
        return result
    def remove_temporary_media(self, download_id: int | None = None) -> dict[str, Any]: return self._command("remove_temporary_media", {"download_id": download_id} if download_id is not None else {})

    def discover_accounts(self, profile: dict[str, Any], provider: str = "") -> dict[str, Any]:
        return self._command("discover_accounts", {"profile": profile, **({"provider": provider} if provider else {})})

    def get_current_account(self, profile: dict[str, Any], provider: str = "") -> dict[str, Any]:
        return self._command("get_current_account", {"profile": profile, **({"provider": provider} if provider else {})})

    def switch_account(self, account_id: str, profile: dict[str, Any], provider: str = "", channel_id: str = "") -> dict[str, Any]:
        return self._command("switch_account", {"account_id": account_id, "profile": profile,
            **({"provider": provider} if provider else {}), **({"channel_id": channel_id} if channel_id else {})})

    def verify_account(self, profile: dict[str, Any], provider: str = "", account_id: str = "", channel_id: str = "") -> dict[str, Any]:
        return self._command("verify_account", {"profile": profile,
            **({"provider": provider} if provider else {}), **({"account_id": account_id} if account_id else {}),
            **({"channel_id": channel_id} if channel_id else {})})

    def get_session_status(self, provider: str = "", profile: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._command("get_session_status", {**({"provider": provider} if provider else {}),
            **({"profile": profile} if profile else {})})

    def execute_sequence(self, commands: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            pass
        else:
            raise RuntimeError("BrowserBridgeDriver must run in a workflow worker thread, not the FastAPI event loop")
        rows = list(commands)
        if self.actions + len(rows) > self.maximum_actions:
            raise RuntimeError("Browser Agent maximum action count exceeded")
        self.actions += len(rows)
        budget = min(600_000, max(self.command_timeout_ms, sum(
            int(row.get("timeout_ms") or self.command_timeout_ms) for row in rows
        )))
        item = self.service.queue_sequence(
            connection_id=self.connection_id, session_id=self.session_id,
            commands=rows, allowed_hosts=self.allowed_hosts, tab_id=self.tab_id,
            workflow_run_id=self.workflow_run_id, node_id=self.node_id,
            timeout_ms=budget,
        )
        result = self.service.wait_for_command(item, budget, self.cancelled, self.progress)
        if type(result.get("tab_id")) is int:
            self.tab_id = result["tab_id"]
        values = result.get("results")
        return values if isinstance(values, list) else []

    def cancel(self) -> None:
        # The currently waiting command observes the workflow cancellation callback;
        # this marks the session as closed for any future command.
        self.closed = True

    def close(self) -> None:
        if self.closed:
            return
        try:
            for download_id in self._temporary_downloads:
                try:
                    self.remove_temporary_media(download_id)
                except Exception:
                    pass
            self._temporary_downloads.clear()
            if self.tab_id is not None and self.close_managed_tabs and not self.keep_tab_open:
                self.close_tab(self.tab_id)
        finally:
            self.closed = True

    def __enter__(self) -> "BrowserBridgeDriver": return self
    def __exit__(self, exc_type, exc, tb) -> None: self.close()
