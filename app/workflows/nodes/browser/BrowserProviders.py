
"""CLIPTORA Playwright, Selenium, and Browser Agent provider nodes.

Keep the existing Browser.py tool nodes (browser.commands, browser.mouse, etc.).
This module adds the browser entry nodes. Helpers are only consumed if explicitly
listed in depends_on; no automatic discovery of unconnected helpers.
"""
from __future__ import annotations

import re
import time
import base64
from pathlib import Path
from typing import Any

from app.workflows.engine.Node import Node
from app.workflows.storage.MediaStorage import run_media_dir
from app.workflows.runtime.browser.BrowserLiveState import BrowserLiveState
from app.workflows.nodes.browser.Browser import (
    BrowserAutomationNode, HELPERS, COMMANDS, _public_url,
    _interpolate, _positive, _safe_filename,
    _action_timeout,
    _wait_state,
)
from app.services.BrowserBridgeService import COMMANDS as BRIDGE_COMMANDS


def _definition(label: str, engine: str) -> dict:
    settings = {
        "url": "https://example.com",
        "browser": engine,
        "headless": True,
        "dev_mode": False,
        "timeout_ms": 15000,
        "max_actions": 60,
        "allowed_hosts": ["example.com"],
        "actions": [],
        "attachments": {},
    }
    if engine == "chromium":
        # Only Playwright supports the per-clip batch voice-over pipeline.
        # It stays opt-in so other browser workflows keep working unchanged.
        settings.update({
            "browser_channel": "",
            "browser_connection_mode": "playwright",
            "browser_profile_name": "default",
            "storage_state_input": "",
            "batch_voiceovers_per_clip": False,
            "batch_voiceover_limit": 100,
            "batch_script_selector": "#studio-script",
            "batch_resume": True,
            "batch_force_regenerate": False,
            "batch_retries": 2,
            "batch_generation_timeout_ms": 180000,
            "batch_max_speedup": 2.0,
            "batch_allow_partial": False,
            "batch_cache_salt": "",
        })
    if engine == "extension":
        settings.pop("headless", None)
        settings.update({
            "connection_id": "", "navigation_timeout_ms": 90000,
            "account_credential_id": None, "automatic_account_selection": True,
            "account_verification": True, "keep_tab_open": False,
            "live_preview": False, "close_managed_tabs": True,
        })
    return {
        "label": label,
        "icon": "lucide:globe",
        "settings": settings,
        "input_types": ["json"],
        "output_types": ["json"],
    }


def _fields() -> dict:
    return {
        "url": {"type": "string", "title": "Start URL", "expression": True},
        "headless": {
            "type": "boolean",
            "title": "Run in background (headless)",
            "description": "Turn this off to open a visible browser window, like Selenium.",
        },
        "dev_mode": {
            "type": "boolean",
            "title": "Dev Mode",
            "description": "Show live screenshots and per-command selector diagnostics.",
        },
        "timeout_ms": {"type": "integer", "title": "Action Timeout (ms)", "minimum": 1000, "maximum": 60000},
        "max_actions": {"type": "integer", "title": "Max Commands", "minimum": 1, "maximum": 100},
        "allowed_hosts": {"type": "array", "title": "Allowed HTTPS Hosts", "items": {"type": "string"}},
        "actions": {"type": "array", "title": "Built-in Commands", "items": {"type": "object"}},
        "attachments": {"type": "object", "title": "Attached Node IDs"},
        "browser_channel": {
            "type": "string",
            "title": "Installed browser channel",
            "description": "Use chrome or msedge instead of Playwright's bundled Chromium.",
            "enum": ["", "chrome", "msedge"],
        },
        "browser_connection_mode": {
            "type": "string",
            "title": "Browser connection mode",
            "description": "Use CDP to attach to an ordinary visible Chrome window for manual sign-in.",
            "enum": ["playwright", "cdp"],
        },
        "browser_profile_name": {
            "type": "string",
            "title": "Local Chrome profile",
            "description": "Profile folder name stored inside CLIPTORA storage.",
        },
        "storage_state_input": {
            "type": "string",
            "title": "Saved Playwright Session",
            "description": "Optional path such as pickle_load.data.storage_state.",
        },
    }


def _extension_fields() -> dict:
    fields = _fields()
    fields.pop("headless", None)
    fields.pop("browser", None)
    fields.update({
        "url": {"type": "string", "title": "Initial URL", "expression": True},
        "connection_id": {"type": "string", "title": "Browser connection", "widget": "browser_connection"},
        "navigation_timeout_ms": {"type": "integer", "title": "Navigation timeout (ms)", "minimum": 1000, "maximum": 600000},
        "account_credential_id": {"type": "integer", "title": "Account credential", "widget": "credential", "optional": True},
        "automatic_account_selection": {"type": "boolean", "title": "Automatic account selection"},
        "account_verification": {"type": "boolean", "title": "Verify selected account"},
        "keep_tab_open": {"type": "boolean", "title": "Keep tab open"},
        "live_preview": {"type": "boolean", "title": "Live preview"},
        "close_managed_tabs": {"type": "boolean", "title": "Close managed tabs after execution"},
    })
    return fields


def _batch_fields() -> dict:
    """Playwright-only per-clip settings consumed by ClipVoiceoverBatch.py."""
    return {
        "batch_voiceovers_per_clip": {
            "type": "boolean",
            "title": "Generate Voice-over per Clip",
            "description": (
                "Enable deterministic TTS for each clip with text. "
                "Requires one clip_manifest, Browser Commands, and Browser Download."
            ),
        },
        "batch_voiceover_limit": {
            "type": "integer", "title": "Maximum Voice-over Clips",
            "minimum": 1, "maximum": 200,
            "description": "Maximum number of clips in one batch, including silent clips.",
        },
        "batch_script_selector": {
            "type": "string", "title": "TTS Script Selector",
            "description": (
                "The Browser Commands fill action matching this selector "
                "will receive the text of the current clip."
            ),
        },
        "batch_resume": {
            "type": "boolean", "title": "Resume Completed Clip Audio",
            "description": (
                "Reuse verified MP3 files when the clip text, actions, timing, "
                "and voice configuration have not changed."
            ),
        },
        "batch_force_regenerate": {
            "type": "boolean", "title": "Force Regenerate All Clip Audio",
            "description": "Ignore saved MP3 checkpoints and generate all nonempty clips again.",
        },
        "batch_retries": {
            "type": "integer", "title": "Retry Attempts per Clip",
            "minimum": 0, "maximum": 5,
            "description": (
                "Retries after a failed clip. A connected Browser Error Handler "
                "can override this value."
            ),
        },
        "batch_generation_timeout_ms": {
            "type": "integer", "title": "Voice Generation Timeout (ms)",
            "minimum": 5000, "maximum": 300000,
            "description": (
                "Maximum time to detect a new Take after clicking Generate. "
                "Separate from the normal per-action timeout."
            ),
        },
        "batch_max_speedup": {
            "type": "number", "title": "Maximum Narration Speed-up",
            "minimum": 1, "maximum": 4,
            "description": (
                "Maximum allowed FFmpeg audio speed-up when narration exceeds "
                "the clip duration. Longer narration fails instead of being cut."
            ),
        },
        "batch_allow_partial": {
            "type": "boolean", "title": "Allow Partial Batch Results",
            "description": (
                "When disabled, fail the workflow if a clip with text has no "
                "valid MP3. Silent clips without text are allowed."
            ),
        },
        "batch_cache_salt": {
            "type": "string", "title": "Voice Cache Version / Salt",
            "description": (
                "Change this when an external voice setting changes without "
                "changing Browser Commands, to invalidate cached audio."
            ),
        },
    }


def _inputs(node: dict, outputs: dict, *, extension: bool = False) -> tuple[list[dict], dict[str, dict], list[str]]:
    cfg = node.get("settings") or {}
    deps = node.get("depends_on") or []
    attachments = cfg.get("attachments") or {}
    if not isinstance(attachments, dict):
        raise ValueError("attachments must be an object")
    connected = {}
    for ident in deps:
        row = outputs.get(ident)
        if not isinstance(row, dict):
            continue
        port = row.get("attachment_type")
        if port in HELPERS:
            if port in connected:
                raise ValueError(f"Multiple {port} attachments")
            connected[port] = row.get("config") or {}
    for port, ident in attachments.items():
        row = outputs.get(ident)
        if port not in HELPERS or ident not in deps or not isinstance(row, dict) or row.get("attachment_type") != port:
            raise ValueError(f"Attachment {port} must reference a connected {port} node")
    actions = cfg.get("actions") or []
    if not isinstance(actions, list):
        raise ValueError("actions must be an array")
    actions = list(actions)
    if "commands" in connected:
        extra = connected["commands"].get("actions") or []
        if not isinstance(extra, list):
            raise ValueError("commands attachment must have actions array")
        actions += extra
    max_actions = _positive(cfg.get("max_actions", 60), "max_actions", 1, 100)
    if len(actions) > max_actions:
        raise ValueError("Too many browser commands")
    for action in actions:
        allowed_commands = BRIDGE_COMMANDS if extension else COMMANDS
        if not isinstance(action, dict) or action.get("command") not in allowed_commands:
            raise ValueError("Unsupported browser command")
    hosts = cfg.get("allowed_hosts")
    if not isinstance(hosts, list) or not 1 <= len(hosts) <= 30 or any(
        not isinstance(h, str) or not re.fullmatch(r"[A-Za-z0-9.-]{1,253}", h)
        for h in hosts
    ):
        raise ValueError("Configure between 1 and 30 allowed HTTPS hosts")
    return actions, connected, [h.casefold().rstrip(".") for h in hosts]


class BrowserProvidersNode(Node):
    family = "browser_providers"
    group = "Browser"
    icon = "lucide:globe"
    operations = {
        "browser.playwright": _definition("Playwright Browser", "chromium"),
        "browser.selenium": _definition("Selenium Browser", "chrome"),
        "browser.extension": _definition("CLIPTORA Browser Agent", "extension"),
    }
    parameter_fields = {
        "browser.playwright": {
            **_fields(),
            **_batch_fields(),
            "browser": {"type": "string", "title": "Engine", "enum": ["chromium", "firefox", "webkit"]},
        },
        "browser.selenium": {
            **_fields(),
            "browser": {"type": "string", "title": "Engine", "enum": ["chrome", "firefox", "edge"]},
        },
        "browser.extension": _extension_fields(),
    }

    def execute_operation(self, operation, node, outputs, source, workdir):
        if operation == "browser.playwright":
            _inputs(node, outputs)
            return BrowserAutomationNode._run(node, outputs, workdir)
        if operation == "browser.selenium":
            return self._selenium(node, outputs, Path(workdir))
        if operation == "browser.extension":
            return self._extension(node, outputs, Path(workdir))
        raise ValueError(f"Unknown Browser Provider: {operation}")

    @staticmethod
    def _extension(node: dict, outputs: dict, workdir: Path) -> dict:
        from sqlalchemy import select
        from app.core.Database import SessionLocal
        from app.core.Encryption import decrypt
        from app.models import BrowserConnection, Credential, MediaAsset
        from app.services.BrowserBridgeDriver import BrowserBridgeDriver
        from app.services.BrowserAccountProfiles import account_profile
        from app.workflows.nodes.browser.BrowserBridgeNodeBase import workflow_identity

        cfg = node.get("settings") or {}
        actions, attached, hosts = _inputs(node, outputs, extension=True)
        user_id, project_id, run_id = workflow_identity(workdir)
        connection_id = str(cfg.get("connection_id") or "").strip()
        credential_data: dict[str, Any] = {}
        credential_provider = ""
        credential_id = cfg.get("account_credential_id")
        if type(credential_id) is int:
            with SessionLocal() as db:
                credential = db.scalar(select(Credential).where(
                    Credential.id == credential_id, Credential.user_id == user_id,
                    Credential.auth_type == "browser_bridge",
                ))
                if credential is None:
                    raise ValueError("Selected Browser Agent account credential is unavailable")
                credential_data = decrypt(credential.encrypted_data)
                credential_provider = credential.provider
                connection_id = str(credential_data.get("connection_id") or connection_id)
        if not connection_id:
            with SessionLocal() as db:
                connection = db.scalar(select(BrowserConnection).where(
                    BrowserConnection.user_id == user_id,
                    BrowserConnection.status == "online",
                ).order_by(BrowserConnection.last_heartbeat_at.desc()).limit(1))
                connection_id = connection.id if connection else ""
        if not connection_id:
            raise ValueError("No online CLIPTORA Browser Agent connection is available")
        timeout_ms = _positive(cfg.get("timeout_ms", 15000), "timeout_ms", 1000, 60000)
        navigation_ms = _positive(cfg.get("navigation_timeout_ms", 90000), "navigation_timeout_ms", 1000, 600000)
        url = _public_url(_interpolate(str(cfg.get("url") or ""), outputs), hosts)
        callback = node.get("_progress_callback")
        output_dir = run_media_dir(workdir) / "browser"
        output_dir.mkdir(parents=True, exist_ok=True)
        project_id = workdir.parent.parent.name
        artifact_base = f"/api/v1/workflows/{project_id}/runs/{run_id}/browser-artifacts"
        log: list[dict[str, Any]] = []
        extracted: dict[str, Any] = {}
        images: list[str] = []
        downloads: list[dict[str, Any]] = []
        live = BrowserLiveState(workdir, node['id'], 'extension', len(actions)) if (
            cfg.get("live_preview") is True or "live_preview" in attached
        ) else None

        def progress(index: int, command: str) -> None:
            if callable(callback):
                callback({"stage": "browser_extension", "message": f"Browser Agent: {command}",
                          "processed": index, "total": len(actions),
                          "progress": round(100 * index / max(1, len(actions)), 2), "unit": "actions"})

        def save_screenshot(result: dict[str, Any], label: str) -> str:
            data = str(result.get("data_url") or "")
            if not data.startswith("data:image/") or "," not in data:
                raise RuntimeError("Browser Agent returned an invalid screenshot")
            raw = base64.b64decode(data.split(",", 1)[1], validate=True)
            if len(raw) > 5 * 1024 * 1024:
                raise RuntimeError("Browser Agent screenshot exceeds 5 MB")
            name = _safe_filename(f"{node['id']}_{label}_{len(images)+1}", ".png")
            (output_dir / name).write_bytes(raw)
            images.append(name)
            if live:
                live.frame(name, step=len(log), label=label)
            return name

        driver = BrowserBridgeDriver(
            connection_id=connection_id, user_id=user_id, allowed_hosts=hosts,
            command_timeout_ms=timeout_ms, navigation_timeout_ms=navigation_ms,
            maximum_actions=min(500, _positive(cfg.get("max_actions", 60), "max_actions", 1, 100) * 3 + 20),
            workflow_run_id=run_id, node_id=str(node.get("id") or "browser.extension"),
            keep_tab_open=cfg.get("keep_tab_open") is True,
            close_managed_tabs=cfg.get("close_managed_tabs", True) is True,
            cancelled=node.get("_cancelled_callback"), progress=callback,
        )
        try:
            driver.open(url)
            if live:
                live.update(status="running", message="Browser Agent ready", url=driver.get_url())
            if credential_provider and (cfg.get("automatic_account_selection") is True or cfg.get("account_verification") is True):
                profile = account_profile(credential_provider)
                expected_account = str(credential_data.get("external_account_id") or "")
                expected_channel = str(credential_data.get("channel_id") or "")
                if cfg.get("automatic_account_selection") is True and (expected_account or expected_channel):
                    current = driver.get_current_account(profile, credential_provider)
                    actual = str(current.get("channel_id") or current.get("account_id") or current.get("username") or "")
                    expected = expected_channel or expected_account
                    if not current.get("authenticated") or (expected and expected not in actual):
                        switch_url = str(profile.get("switch_url") or profile.get("home_url") or "")
                        if switch_url:
                            driver.open(_public_url(switch_url, hosts))
                        switched = driver.switch_account(expected_account, profile, credential_provider, expected_channel)
                        if switched.get("switched") is not True:
                            raise RuntimeError("Browser Agent could not select the requested signed-in account")
                if cfg.get("account_verification") is True:
                    verified = driver.verify_account(profile, credential_provider, expected_account, expected_channel)
                    if verified.get("verified") is not True:
                        raise RuntimeError("Browser Agent account verification failed")
            for index, action in enumerate(actions, 1):
                command = str(action["command"])
                target = action.get("target")
                value = _interpolate(str(action.get("value", "")), outputs)
                started = time.monotonic()
                if live:
                    live.command_started(index, command, target)
                if command == "navigate": driver.open(_public_url(_interpolate(str(action.get("url") or value), outputs), hosts))
                elif command == "click": driver.click(target)
                elif command == "double_click": driver.double_click(target)
                elif command == "fill": driver.fill(target, value)
                elif command == "type": driver.type(target, value, int(attached.get("keyboard", {}).get("typing_delay_ms", 0)))
                elif command == "press": driver.press(value, target)
                elif command == "hover": driver.hover(target)
                elif command == "scroll": driver.scroll(int(action.get("pixels", 600)), target)
                elif command == "mouse_move": driver.mouse_move(**{key: action[key] for key in ("target", "x", "y", "steps") if key in action})
                elif command == "mouse_drag": driver.mouse_drag(**{key: action[key] for key in ("target", "destination", "start_x", "start_y", "end_x", "end_y", "steps") if key in action})
                elif command == "wait": driver.wait_for(target, _action_timeout(action, timeout_ms), _wait_state(action))
                elif command == "select": driver.select(target, value)
                elif command == "check": driver.check(target)
                elif command == "uncheck": driver.uncheck(target)
                elif command == "extract_text": extracted[str(action.get("key") or f"text_{index}")[:80]] = driver.get_text(target)[:10000]
                elif command == "screenshot": save_screenshot(driver.screenshot(), f"step_{index}")
                elif command == "back": driver.back()
                elif command == "forward": driver.forward()
                elif command == "reload": driver.reload()
                elif command == "new_tab": driver.new_tab(_public_url(str(action["url"]), hosts) if action.get("url") else None)
                elif command == "switch_tab": driver.switch_tab(index=int(action.get("tab", 0)))
                elif command == "download":
                    if not action.get("url"):
                        raise ValueError("Browser Agent download requires an explicit allowlisted URL")
                    downloads.append(driver.download(_public_url(_interpolate(str(action["url"]), outputs), hosts), str(action.get("filename") or "")))
                elif command in {"upload_media", "select_file"}:
                    selected = _interpolate(str(action.get("media") or action.get("value") or ""), outputs).strip()
                    if not selected:
                        raise ValueError(f"{command} requires a project media path in value/media")
                    media_path = Path(selected).resolve()
                    with SessionLocal() as db:
                        media = db.scalar(select(MediaAsset).where(
                            MediaAsset.project_id == project_id,
                            MediaAsset.disk_path == str(media_path),
                        ))
                    if media is None or not media_path.is_file():
                        raise ValueError("Browser Agent media must belong to this CLIPTORA project")
                    result = driver.upload_media(target, media.id, media.name) if command == "upload_media" else driver.select_file(target, media.id, media.name)
                    downloads.append({"media_asset_id": media.id, "filename": media.name,
                                      "selected": result.get("selected") is True})
                elif command in BRIDGE_COMMANDS:
                    parameters = action.get("parameters") or {
                        key: value for key, value in action.items()
                        if key not in {"command", "key", "timeout_ms"}
                    }
                    if not isinstance(parameters, dict):
                        raise ValueError("Browser Agent command parameters must be an object")
                    result = driver._command(command, parameters, timeout_ms=_action_timeout(action, timeout_ms))
                    extracted[str(action.get("key") or f"result_{index}")[:80]] = result
                else: raise ValueError(f"Unsupported Browser Agent command: {command}")
                log.append({"index": index, "command": command, "status": "completed", "elapsed_seconds": round(time.monotonic() - started, 3)})
                if live:
                    live.command_finished(index, log[-1]["elapsed_seconds"])
                if cfg.get("live_preview") is True or attached.get("live_preview", {}).get("each_step"):
                    save_screenshot(driver.screenshot(), f"preview_{index}")
                progress(index, command)
            if attached.get("screenshot", {}).get("at_end"):
                save_screenshot(driver.screenshot(), "final")
            inspection = driver.snapshot(max_text_chars=_positive(attached.get("inspector", {}).get("max_text_chars", 3000), "max_text_chars", 100, 10000)) if attached.get("inspector", {}).get("enabled") else {}
            if live:
                live.finish("completed", "Browser Agent execution completed")
            return {"status": "completed", "provider": "extension", "url": driver.get_url(),
                    "title": driver.get_title()[:500], "actions_completed": len(log), "log": log,
                    "extracted": extracted, "inspection": inspection, "screenshots": images,
                    "screenshot_urls": [f"{artifact_base}/{name}" for name in images],
                    "downloads": downloads, "attached_ports": sorted(attached)}
        except BaseException as exc:
            if live:
                live.finish("failed", f"Browser Agent stopped: {type(exc).__name__}")
            raise
        finally:
            driver.close()

    @staticmethod
    def _selenium(node: dict, outputs: dict, workdir: Path) -> dict:
        try:
            from selenium import webdriver
            from selenium.webdriver.common.by import By
            from selenium.webdriver.support.ui import WebDriverWait, Select
            from selenium.webdriver.support import expected_conditions as EC
            from selenium.webdriver.common.action_chains import ActionChains
            from selenium.webdriver.common.keys import Keys
        except ImportError as exc:
            raise RuntimeError("Install Selenium: python -m pip install selenium") from exc

        cfg = node.get("settings") or {}
        actions, attached, hosts = _inputs(node, outputs)
        engine = str(cfg.get("browser", "chrome")).lower()
        if engine not in {"chrome", "firefox", "edge"}:
            raise ValueError("Selenium supports chrome, firefox, edge")
        timeout_ms = _positive(cfg.get("timeout_ms", 15000), "timeout_ms", 1000, 60000)
        timeout = timeout_ms / 1000
        url = _public_url(_interpolate(str(cfg.get("url", "")), outputs), hosts)
        headless = bool(cfg.get("headless", True))
        dev_mode = bool(cfg.get("dev_mode", False))

        if engine == "chrome":
            opts = webdriver.ChromeOptions()
            if headless:
                opts.add_argument("--headless=new")
            driver = webdriver.Chrome(options=opts)
        elif engine == "edge":
            opts = webdriver.EdgeOptions()
            if headless:
                opts.add_argument("--headless=new")
            driver = webdriver.Edge(options=opts)
        else:
            opts = webdriver.FirefoxOptions()
            if headless:
                opts.add_argument("-headless")
            driver = webdriver.Firefox(options=opts)

        output_dir = run_media_dir(workdir) / "browser"
        output_dir.mkdir(parents=True, exist_ok=True)
        log: list[dict[str, Any]] = []
        images: list[str] = []
        extracted: dict[str, str] = {}
        callback = node.get("_progress_callback")
        project_id = workdir.parent.parent.name
        run_id = workdir.name
        url_base = f"/api/v1/workflows/{project_id}/runs/{run_id}/browser-artifacts"
        live = BrowserLiveState(workdir, node['id'], 'selenium', len(actions)) if dev_mode or 'live_preview' in attached else None

        def ensure_url() -> None:
            actual = driver.current_url
            if actual and actual != "about:blank":
                _public_url(actual, hosts)

        def capture(label: str, element=None) -> str:
            name = _safe_filename(f"{node['id']}_{label}_{len(images)+1}", ".png")
            path = output_dir / name
            ok = element.screenshot(str(path)) if element is not None else driver.save_screenshot(str(path))
            if not ok:
                raise RuntimeError("Screenshot failed")
            images.append(name)
            if live:
                live.frame(name, step=len(log), label=label, url=driver.current_url)
            return name

        def locate(target: Any):
            if isinstance(target, str):
                by, query = By.CSS_SELECTOR, target
            elif isinstance(target, dict):
                mode = target.get("strategy", "css")
                val = str(target.get("value", ""))
                mapping = {
                    "css": By.CSS_SELECTOR,
                    "text": By.XPATH,
                    "label": By.XPATH,
                    "placeholder": By.CSS_SELECTOR,
                    "role": By.CSS_SELECTOR,
                }
                if mode not in mapping:
                    raise ValueError(f"Unsupported selector strategy: {mode}")
                if mode == "text":
                    by, query = By.XPATH, f"//*[normalize-space(text())={_xpath_literal(val)}]"
                elif mode == "label":
                    by, query = By.XPATH, f"//label[normalize-space(.)={_xpath_literal(val)}]"
                elif mode == "role":
                    role = str(target.get("role", ""))
                    if not re.fullmatch(r"[a-zA-Z-]{1,40}", role):
                        raise ValueError("Invalid role selector")
                    by, query = By.CSS_SELECTOR, f'[role="{role}"]'
                elif mode == "placeholder":
                    from selenium.webdriver.common.by import By as _By
                    by, query = _By.XPATH, f"//*[@placeholder={_xpath_literal(val)}]"
                else:
                    by, query = By.CSS_SELECTOR, val
            else:
                raise ValueError("Target must be CSS string or selector object")
            if not query or len(query) > 1000:
                raise ValueError("Invalid selector")
            return WebDriverWait(driver, timeout).until(EC.presence_of_element_located((by, query)))

        def progress(index: int, command: str) -> None:
            if callable(callback):
                callback({
                    "stage": "browser", "message": f"Selenium: {command}",
                    "progress": round(100 * index / max(1, len(actions)), 2),
                    "processed": index, "total": len(actions), "unit": "actions",
                })

        def check_verification() -> None:
            if "verification" not in attached:
                return
            selectors = (
                'iframe[src*="recaptcha"]', 'iframe[src*="hcaptcha"]',
                'iframe[src*="challenges.cloudflare.com"]', '.g-recaptcha', '.h-captcha', '.cf-turnstile',
            )
            found = next((e for sel in selectors for e in driver.find_elements(By.CSS_SELECTOR, sel) if e.is_displayed()), None)
            if found is None:
                return
            capture("verification", found)
            if live:
                live.update(status='waiting', message='Human verification required', url=driver.current_url)
            if headless:
                raise RuntimeError("Human verification requires headless=false")
            limit = _positive(attached["verification"].get("wait_seconds", 120), "wait_seconds", 5, 300)
            until = time.monotonic() + limit
            while time.monotonic() < until:
                time.sleep(1)
                if not any(e.is_displayed() for sel in selectors for e in driver.find_elements(By.CSS_SELECTOR, sel)):
                    if live:
                        live.update(status='running', message='Verification finished', url=driver.current_url)
                    return
            raise RuntimeError("Human verification timed out")

        try:
            driver.set_page_load_timeout(timeout)
            navigation_started = time.monotonic()
            if live:
                live.command_started(0, 'open_page')
            try:
                driver.get(url)
            except Exception as exc:
                if live:
                    live.command_failed(0, exc, time.monotonic() - navigation_started)
                raise
            if live:
                live.command_finished(0, time.monotonic() - navigation_started)
            ensure_url()
            if live:
                live.update(status='running', url=driver.current_url, message='Page loaded')
                capture('initial')
            for index, action in enumerate(actions, 1):
                ensure_url()
                check_verification()
                cmd = action["command"]
                target = action.get("target")
                if live:
                    live.update(status='running', step=index-1, message=f'Executing {cmd}', url=driver.current_url)
                    live.command_started(index, cmd, target)
                value = _interpolate(str(action.get("value", "")), outputs)
                started = time.monotonic()
                retries = _positive(attached.get("error_handler", {}).get("retries", 0), "retries", 0, 3)
                for attempt in range(retries + 1):
                    try:
                        elem = locate(target) if target is not None else None
                        if cmd == "navigate":
                            driver.get(_public_url(_interpolate(str(action.get("url", "")), outputs), hosts))
                        elif cmd in {"click", "double_click", "hover", "fill", "type", "press", "select", "check", "uncheck", "wait", "extract_text"}:
                            if elem is None:
                                raise ValueError(f"{cmd} requires target")
                            if cmd == "click": elem.click()
                            elif cmd == "double_click": ActionChains(driver).double_click(elem).perform()
                            elif cmd == "hover": ActionChains(driver).move_to_element(elem).perform()
                            elif cmd == "fill": elem.clear(); elem.send_keys(value)
                            elif cmd == "type":
                                if "keyboard" not in attached:
                                    raise ValueError("Connect Keyboard Controller")
                                delay = _positive(attached["keyboard"].get("typing_delay_ms", 0), "typing_delay_ms", 0, 250) / 1000
                                for char in value:
                                    elem.send_keys(char)
                                    if delay: time.sleep(delay)
                            elif cmd == "press":
                                keys = {"ENTER": Keys.ENTER, "TAB": Keys.TAB, "ESCAPE": Keys.ESCAPE, "BACKSPACE": Keys.BACKSPACE}
                                elem.send_keys(keys.get(value.upper(), value))
                            elif cmd == "select": Select(elem).select_by_value(value)
                            elif cmd == "check" and not elem.is_selected(): elem.click()
                            elif cmd == "uncheck" and elem.is_selected(): elem.click()
                            elif cmd == "wait": WebDriverWait(driver, timeout).until(lambda d: elem.is_displayed())
                            elif cmd == "extract_text": extracted[str(action.get("key", f"text_{index}"))[:80]] = elem.text[:10000]
                        elif cmd == "scroll":
                            pixels = int(action.get("pixels", 600))
                            if not -5000 <= pixels <= 5000: raise ValueError("Scroll outside bounds")
                            driver.execute_script("window.scrollBy(0,arguments[0])", pixels)
                        elif cmd == "mouse_move":
                            if "mouse" not in attached: raise ValueError("Connect Mouse Controller")
                            if elem is None: raise ValueError("Selenium mouse_move requires element target")
                            ActionChains(driver).move_to_element(elem).perform()
                        elif cmd == "mouse_drag":
                            if "mouse" not in attached: raise ValueError("Connect Mouse Controller")
                            if elem is None: raise ValueError("Selenium mouse_drag requires source target")
                            dest = locate(action.get("destination"))
                            ActionChains(driver).drag_and_drop(elem, dest).perform()
                        elif cmd == "screenshot": capture(f"step_{index}", elem)
                        elif cmd == "back": driver.back()
                        elif cmd == "forward": driver.forward()
                        elif cmd == "reload": driver.refresh()
                        elif cmd == "new_tab":
                            driver.switch_to.new_window("tab")
                            if action.get("url"):
                                driver.get(_public_url(_interpolate(str(action["url"]), outputs), hosts))
                        elif cmd == "switch_tab":
                            tab = _positive(action.get("tab", 0), "tab", 0, len(driver.window_handles) - 1)
                            driver.switch_to.window(driver.window_handles[tab])
                        elif cmd == "download":
                            raise ValueError("Selenium downloads require a dedicated configured download profile; use Playwright Browser for downloads")
                        else:
                            raise ValueError(f"Unsupported Selenium command: {cmd}")
                        ensure_url()
                        if live and target is not None:
                            live.element_found(index)
                        break
                    except Exception as exc:
                        if attempt == retries:
                            if live:
                                live.command_failed(index, exc, time.monotonic() - started)
                            if dev_mode or attached.get("screenshot", {}).get("on_error"):
                                try: capture(f"error_{index}")
                                except Exception: pass
                            raise RuntimeError(f"Selenium action {index} ({cmd}) failed") from exc
                        time.sleep(_positive(attached.get("error_handler", {}).get("retry_delay_ms", 500), "retry_delay_ms", 0, 10000) / 1000)
                log.append({"index": index, "command": cmd, "status": "completed", "elapsed_seconds": round(time.monotonic()-started, 3)})
                if live:
                    live.command_finished(index, log[-1]["elapsed_seconds"])
                if dev_mode or attached.get("live_preview", {}).get("each_step"):
                    capture(f"preview_{index}")
                check_verification()
                if live:
                    live.update(status='running', step=index, message=f'Completed {cmd}', url=driver.current_url)
                progress(index, cmd)
            if attached.get("screenshot", {}).get("at_end"):
                capture("final")
            inspection = {}
            if attached.get("inspector", {}).get("enabled"):
                chars = _positive(attached["inspector"].get("max_text_chars", 3000), "max_text_chars", 100, 10000)
                inspection = {"title": driver.title[:500], "text": driver.find_element(By.TAG_NAME, "body").text[:chars]}
            if live:
                live.finish('completed', 'Browser execution completed')
            return {
                "status": "completed", "provider": "selenium", "url": driver.current_url,
                "title": driver.title[:500], "actions_completed": len(log), "log": log,
                "extracted": extracted, "inspection": inspection,
                "screenshots": images,
                "screenshot_urls": [f"{url_base}/{name}" for name in images],
                "downloads": [], "attached_ports": sorted(attached),
            }
        except BaseException as exc:
            if live:
                live.finish('failed', f'Browser stopped: {type(exc).__name__}')
            raise
        finally:
            driver.quit()


def _xpath_literal(value: str) -> str:
    if "'" not in value:
        return f"'{value}'"
    if '"' not in value:
        return f'"{value}"'
    return "concat(" + ', "\'", '.join(f"'{part}'" for part in value.split("'")) + ")"

