"""Durable Telegram long-polling worker for CLIPTORA.

Run separately: python -m app.workers.TelegramWorkflowRunner

Each enabled Telegram trigger selects its own Telegram credential with
settings.credential_id and allows chats with settings.allowed_chat_ids.
Multiple workflows may share a bot; multiple bots are polled independently.
CLIPTORA_TELEGRAM_BOT_TOKEN remains an optional legacy fallback only for
triggers without a credential_id. Never put raw bot tokens in node settings.
Telegram webhooks must be disabled for the selected bots.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select

from app.core.Config import settings as app_settings
from app.core.Database import SessionLocal
from app.models import WorkflowDefinition, WorkflowRun
from app.services.WorkflowExternalEvents import launch_external_event
from app.services.WorkflowService import ensure_schema, process_run, root_dir

# TELEGRAM_PHASE3_ROUTER
from app.services.telegram.ConversationManager import route_update

# TELEGRAM_PHASE7_IMPORTS
from app.services.telegram.EventNormalizer import EventNormalizer, TRIGGER_TYPES
from app.services.telegram.TriggerRouter import TriggerRouter
from app.services.telegram.ConversationManager import route_update

log = logging.getLogger("cliptora.telegram")
TOKEN = re.compile(r"[0-9]{4,15}:[A-Za-z0-9_-]{20,}")


@dataclass
class BotConfig:
    key: str
    token: str
    # workflow_id -> (owner_user_id, credential_id or None for legacy fallback)
    workflow_sources: dict[int, tuple[int, int | None]] = field(default_factory=dict)


def _nodes(definition: WorkflowDefinition) -> list[dict[str, Any]]:
    try:
        value = json.loads(definition.nodes_json)
    except (TypeError, ValueError):
        return []
    return [n for n in value if isinstance(n, dict)] if isinstance(value, list) else []



def _trigger(definition):

    matches = [

        node

        for node in _nodes(definition)

        if node.get("type") in TRIGGER_TYPES

    ]

    if len(matches) != 1:

        return None

    if matches[0].get("depends_on"):

        return None

    return matches[0]


def _trigger_settings(definition: WorkflowDefinition) -> dict[str, Any]:
    trigger = _trigger(definition)
    settings = trigger.get("settings") if trigger else None
    return settings if isinstance(settings, dict) else {}


def _configured_bots() -> dict[str, BotConfig]:
    """Group enabled workflows by their credential's bot token (never by chat ID)."""
    fallback = str(
        os.environ.get("CLIPTORA_TELEGRAM_BOT_TOKEN")
        or app_settings().cliptora_telegram_bot_token
        or ""
    ).strip()
    bots: dict[str, BotConfig] = {}
    credential_cache: dict[tuple[int, int], str] = {}

    with SessionLocal() as db:
        definitions = db.scalars(select(WorkflowDefinition)).all()
        for definition in definitions:
            trigger = _trigger(definition)
            if trigger is None:
                continue
            cfg = _trigger_settings(definition)
            if cfg.get("enabled") is not True:
                continue

            raw_id = cfg.get("credential_id")
            credential_id = raw_id if type(raw_id) is int and raw_id > 0 else None
            if credential_id is not None:
                reference = (definition.user_id, credential_id)
                if reference not in credential_cache:
                    try:
                        from app.services.CredentialService import CredentialService
                        credential = CredentialService().resolve(
                            db, definition.user_id, credential_id, "telegram"
                        )
                        credential_cache[reference] = str(
                            credential.get("bot_token") or ""
                        ).strip()
                    except Exception as exc:
                        # Exceptions from credential providers may contain secrets.
                        log.warning(
                            "Telegram credential could not be resolved for workflow %s (%s)",
                            definition.id, type(exc).__name__,
                        )
                        continue
                token = credential_cache[reference]
            else:
                token = fallback

            if not TOKEN.fullmatch(token):
                log.warning(
                    "Workflow %s has no valid Telegram bot credential/token; skipping",
                    definition.id,
                )
                continue

            key = hashlib.sha256(token.encode("utf-8")).hexdigest()[:24]
            bot = bots.setdefault(key, BotConfig(key=key, token=token))
            bot.workflow_sources[definition.id] = (definition.user_id, credential_id)

    # Discover credentials for proactive conversations.
    with SessionLocal() as db:

        from app.services.CredentialService import CredentialService

        definitions = db.scalars(
            select(WorkflowDefinition)
        ).all()

        interaction_types = {
            "telegram.ask_question",
            "telegram.wait_for_reply",
            "telegram.collect_inputs",
            "telegram.send_menu",
            "telegram.inline_keyboard",
        }

        for definition in definitions:

            for node in _nodes(definition):

                if node.get("type") not in interaction_types:
                    continue

                cfg = node.get("settings") or {}
                credential_id = cfg.get("credential_id")

                if type(credential_id) is not int or credential_id < 1:
                    continue

                try:

                    credential = CredentialService().resolve(
                        db,
                        definition.user_id,
                        credential_id,
                        "telegram",
                    )

                    token = str(
                        credential.get("bot_token") or ""
                    ).strip()

                    if TOKEN.fullmatch(token):

                        key = hashlib.sha256(
                            token.encode("utf-8")
                        ).hexdigest()[:24]

                        bots.setdefault(
                            key,
                            BotConfig(
                                key=key,
                                token=token,
                            ),
                        )

                except Exception as exc:

                    log.warning(
                        "Unable to resolve interaction credential: %s",
                        type(exc).__name__,
                    )

    if not bots:
        raise RuntimeError(
            "No Telegram bot configured. Add a Telegram credential and select its "
            "credential_id in the enabled Telegram Trigger, or configure "
            "CLIPTORA_TELEGRAM_BOT_TOKEN for legacy workflows."
        )
    return bots


def _api(token: str, method: str, data: dict[str, Any]) -> Any:
    payload = urllib.parse.urlencode(data).encode("utf-8")
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=payload,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=40) as response:
            result = json.load(response)
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
        # URLs in urllib exceptions can contain the secret bot token.
        raise RuntimeError(
            f"Telegram {method} request failed ({type(exc).__name__})"
        ) from None
    if not isinstance(result, dict) or result.get("ok") is not True:
        raise RuntimeError(f"Telegram {method} returned an invalid response")
    return result.get("result")


def _menu(settings: dict[str, Any]) -> str | None:
    rows: dict[int, list[dict[str, str]]] = {}
    for item in settings.get("menu_items") or []:
        if not isinstance(item, dict):
            continue
        label = str(item.get("label") or "").strip()[:64]
        value = str(item.get("value") or label).strip()[:64]
        if not label or not value:
            continue
        try:
            row = max(0, min(20, int(item.get("row", len(rows)))))
        except (TypeError, ValueError):
            row = len(rows)
        rows.setdefault(row, []).append({"text": label})
    if not rows:
        return None
    keyboard = [rows[key][:8] for key in sorted(rows)][:20]
    return json.dumps({
        "keyboard": keyboard,
        "resize_keyboard": True,
        "one_time_keyboard": False,
    })


def _notify(
    token: str, chat_id: int, message: str,
    settings: dict[str, Any] | None = None,
) -> None:
    try:
        data: dict[str, Any] = {"chat_id": chat_id, "text": message[:3900]}
        markup = _menu(settings or {})
        if markup:
            data["reply_markup"] = markup
        _api(token, "sendMessage", data)
    except Exception:
        log.exception("Unable to notify Telegram chat %s", chat_id)


def _queue(bot_key: str, migrate_legacy: bool = False) -> sqlite3.Connection:
    """Separate queue per bot: Telegram update_id is unique only within a bot."""
    base = root_dir() / "telegram"
    base.mkdir(parents=True, exist_ok=True)
    path = base / f"trigger_queue_{bot_key}.sqlite3"
    legacy_path = base / "trigger_queue.sqlite3"

    # Preserve existing pending/started updates when upgrading a single-bot setup.
    if migrate_legacy and legacy_path.exists() and not path.exists():
        with sqlite3.connect(legacy_path, timeout=30) as legacy:
            with sqlite3.connect(path, timeout=30) as migrated:
                legacy.backup(migrated)
        log.info("Migrated legacy Telegram trigger queue to bot-scoped storage")

    db = sqlite3.connect(path, timeout=30)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("""CREATE TABLE IF NOT EXISTS incoming (
        update_id INTEGER PRIMARY KEY,
        workflow_id INTEGER NOT NULL,
        chat_id INTEGER NOT NULL,
        payload_json TEXT NOT NULL,
        state TEXT NOT NULL DEFAULT 'pending',
        run_id INTEGER
    )""")
    db.commit()
    return db


def _allowed_chat(chat_id: int, configured: Any) -> bool:
    if not isinstance(configured, list):
        return False
    for item in configured:
        if type(item) is int and item == chat_id:
            return True
        if isinstance(item, str) and item.strip() == str(chat_id):
            return True
    return False



def _candidate(event, bot):

    if not bot.workflow_sources:

        return None

    matches = []

    with SessionLocal() as db:

        definitions = db.scalars(

            select(WorkflowDefinition).where(

                WorkflowDefinition.id.in_(

                    list(bot.workflow_sources)

                )

            )

        ).all()

        for definition in definitions:

            node = _trigger(definition)

            if node is None:

                continue

            cfg = node.get("settings") or {}

            credential_id = cfg.get("credential_id")

            actual_id = (

                credential_id

                if type(credential_id) is int

                and credential_id > 0

                else None

            )

            if bot.workflow_sources.get(

                definition.id

            ) != (

                definition.user_id,

                actual_id,

            ):

                continue

            username = getattr(

                bot, "username", None

            )

            if not TriggerRouter.matches(

                node,

                event,

                username,

            ):

                continue

            payload = TriggerRouter.prepare(

                node,

                event,

            )

            project_id = cfg.get("project_id")

            payload["project_id"] = (

                project_id

                if type(project_id) is int

                and project_id > 0

                else definition.project_id

            )

            payload["bot_username"] = username

            matches.append((

                TriggerRouter.priority(node),

                definition.id,

                payload,

            ))

    if not matches:

        return None

    matches.sort(

        key=lambda item: item[0],

        reverse=True,

    )

    priority = matches[0][0]

    best = [

        item

        for item in matches

        if item[0] == priority

    ]

    if len(best) != 1:

        log.warning(

            "Ambiguous Telegram event: workflows=%s",

            [item[1] for item in best],

        )

        return None

    _, workflow_id, payload = best[0]

    return workflow_id, payload



def _store_updates(queue, updates, bot):

    try:

        for update in updates:

            if not isinstance(update, dict):

                continue

            uid = update.get("update_id")

            if type(uid) is not int:

                continue

            exists = queue.execute(

                "SELECT 1 FROM incoming "

                "WHERE update_id=?",

                (uid,),

            ).fetchone()

            if exists:

                continue

            # Phase 3: pending conversations always
            # take precedence over new trigger runs.

            if route_update(queue, update):

                queue.execute(

                    "INSERT OR IGNORE INTO incoming "

                    "(update_id,workflow_id,chat_id,"

                    "payload_json,state) "

                    "VALUES (?,?,?,?,?)",

                    (uid, 0, 0, "{}", "consumed"),

                )

                continue

            event = EventNormalizer.normalize(

                update

            )

            selection = (

                _candidate(event, bot)

                if event is not None

                else None

            )

            if selection:

                workflow_id, event = selection

                chat_id = event["chat_id"]

                state = "pending"

            else:

                workflow_id = 0

                chat_id = 0

                event = {}

                state = "ignored"

            queue.execute(

                "INSERT OR IGNORE INTO incoming "

                "(update_id,workflow_id,chat_id,"

                "payload_json,state) "

                "VALUES (?,?,?,?,?)",

                (

                    uid,

                    workflow_id,

                    chat_id,

                    json.dumps(

                        event,

                        ensure_ascii=False,

                    ),

                    state,

                ),

            )

        queue.commit()

    except Exception:

        queue.rollback()

        raise


def _dispatch_pending(
    queue: sqlite3.Connection, workers: ThreadPoolExecutor, bot: BotConfig,
) -> None:
    pending = queue.execute(
        "SELECT update_id,workflow_id,chat_id,payload_json "
        "FROM incoming WHERE state='pending' ORDER BY update_id LIMIT 30"
    ).fetchall()
    for update_id, workflow_id, chat_id, payload_json in pending:
        try:
            event = json.loads(payload_json)
            with SessionLocal() as db:

                # TELEGRAM_PHASE7_DISPATCH_AUTH

                definition = db.get(
                    WorkflowDefinition,
                    workflow_id,
                )

                if definition is None:

                    raise HTTPException(
                        404,
                        "Workflow not found",
                    )

                node = _trigger(definition)

                if node is None:

                    raise HTTPException(
                        422,
                        "Telegram trigger unavailable",
                    )

                cfg = node.get("settings") or {}

                credential_id = cfg.get(
                    "credential_id"
                )

                actual_id = (

                    credential_id

                    if type(credential_id) is int

                    and credential_id > 0

                    else None

                )

                if bot.workflow_sources.get(

                    workflow_id

                ) != (

                    definition.user_id,

                    actual_id,

                ):

                    raise HTTPException(

                        403,

                        "Telegram credential changed",

                    )

                if actual_id is not None:

                    from app.services.CredentialService import CredentialService

                    try:

                        current = CredentialService().resolve(

                            db,

                            definition.user_id,

                            actual_id,

                            "telegram",

                        )

                    except Exception:

                        raise HTTPException(

                            403,

                            "Telegram credential unavailable",

                        ) from None

                    if current.get("bot_token") != bot.token:

                        raise HTTPException(

                            403,

                            "Telegram bot token changed",

                        )

                if event.get("event_type") is not None:

                    if not TriggerRouter.matches(

                        node,

                        event,

                        getattr(bot, "username", None),

                    ):

                        raise HTTPException(

                            403,

                            "Telegram event no longer allowed",

                        )

                elif (

                    node["type"] != "core.telegram_trigger"

                    or cfg.get("enabled") is not True

                    or not _allowed_chat(

                        chat_id,

                        cfg.get("allowed_chat_ids"),

                    )

                ):

                    raise HTTPException(

                        403,

                        "Legacy Telegram event no longer allowed",

                    )

                event["trigger_type"] = node["type"]

                event["trigger_node_id"] = node["id"]

                run = launch_external_event(
                    db, workflow_id=workflow_id, origin="telegram",
                    event=event, project_id=event.get("project_id"),
                )
            queue.execute(
                "UPDATE incoming SET state='started',run_id=? WHERE update_id=?",
                (run.id, update_id),
            )
            queue.commit()  # Save run ID before scheduling the worker.
            if os.environ.get("WORKFLOW_QUEUE", "local").lower() == "celery":
                from app.jobs.WorkflowTask import run_workflow
                run_workflow.delay(run.id)
            else:
                workers.submit(process_run, run.id)

            with SessionLocal() as db:
                definition = db.get(WorkflowDefinition, workflow_id)
                cfg = _trigger_settings(definition) if definition else {}
            start_message = str(cfg.get("start_message") or (
                f"CLIPTORA: Workflow #{workflow_id}, Run #{run.id} started."
            ))
            start_message = (
                start_message.replace("{workflow_id}", str(workflow_id))
                .replace("{run_id}", str(run.id))
            )
            _notify(bot.token, chat_id, start_message, cfg)
        except HTTPException as exc:
            if exc.status_code == 409:
                continue  # Keep FIFO pending until this workflow finishes.
            log.warning("Telegram trigger %s rejected: %s", update_id, exc.detail)
            queue.execute(
                "UPDATE incoming SET state='failed' WHERE update_id=?", (update_id,)
            )
            queue.commit()
            _notify(bot.token, chat_id, f"CLIPTORA trigger rejected: {exc.detail}")
        except Exception:
            log.exception(
                "Dispatch failed for bot %s update %s; retrying later", bot.key, update_id
            )


def _report_completed(queue: sqlite3.Connection, bot: BotConfig) -> None:
    started = queue.execute(
        "SELECT update_id,chat_id,run_id FROM incoming "
        "WHERE state='started' AND run_id IS NOT NULL LIMIT 100"
    ).fetchall()
    with SessionLocal() as db:
        for update_id, chat_id, run_id in started:
            run = db.get(WorkflowRun, run_id)
            if run is None or run.state not in {"completed", "failed", "cancelled"}:
                continue
            status = "finished" if run.state == "completed" else "failed"
            queue.execute(
                "UPDATE incoming SET state=? WHERE update_id=?", (status, update_id)
            )
            extra = f" ({str(run.error)[:300]})" if run.error else ""
            _notify(bot.token, chat_id, f"CLIPTORA Run #{run_id}: {run.state}{extra}")
    queue.commit()


def _poll_bot(
    bot: BotConfig, workers: ThreadPoolExecutor, migrate_legacy: bool,
) -> None:
    # TELEGRAM_PHASE7_BOT_IDENTITY
    identity = _api(bot.token, "getMe", {})
    bot.username = (identity or {}).get("username")
    queue = _queue(bot.key, migrate_legacy=migrate_legacy)
    log.info("Telegram polling started: bot=%s workflows=%s", bot.key, list(bot.workflow_sources))
    try:
        while True:
            try:
                last = queue.execute(
                    "SELECT COALESCE(MAX(update_id),-1) FROM incoming"
                ).fetchone()[0]
                updates = _api(bot.token, "getUpdates", {
                    "offset": int(last) + 1,
                    "timeout": 12,
                    "limit": 50,
                    "allowed_updates": json.dumps(["message", "channel_post", "callback_query", "edited_message", "edited_channel_post"]),
                })
                if isinstance(updates, list) and updates:
                    _store_updates(queue, updates, bot)
                _report_completed(queue, bot)
                _dispatch_pending(queue, workers, bot)
            except Exception:
                log.exception("Telegram polling failed for bot %s", bot.key)
                time.sleep(5)
    finally:
        queue.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    ensure_schema()
    bots = _configured_bots()

    # Telegram forbids using getUpdates while a webhook is active.
    for bot in bots.values():
        info = _api(bot.token, "getWebhookInfo", {})
        if isinstance(info, dict) and info.get("url"):
            raise RuntimeError(
                f"Bot {bot.key} has a webhook configured; disable it before polling."
            )

    legacy_path = root_dir() / "telegram" / "trigger_queue.sqlite3"
    if len(bots) > 1 and legacy_path.exists():
        log.warning(
            "Legacy Telegram queue not auto-migrated: multiple bot tokens are configured"
        )

    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="telegram-workflow") as workers:
        with ThreadPoolExecutor(
            max_workers=len(bots), thread_name_prefix="telegram-poll"
        ) as pollers:
            futures = [
                pollers.submit(_poll_bot, bot, workers, len(bots) == 1)
                for bot in bots.values()
            ]
            for future in futures:
                future.result()


if __name__ == "__main__":
    main()
