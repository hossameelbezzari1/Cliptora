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
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, select

from app.core.Config import settings as app_settings
from app.core.Database import SessionLocal
from app.models import (
    MediaAsset,
    Project,
    TelegramBotProfile,
    TelegramBotCommand,
    TelegramConversationSession,
    TelegramMessageTemplate,
    TelegramMenu,
    TelegramBotPermission,
    WorkflowDefinition,
    WorkflowRun,
)
from app.services.WorkflowExternalEvents import launch_external_event
from app.services.WorkflowService import ensure_schema, process_run, project_dir, root_dir

# TELEGRAM_PHASE3_ROUTER
from app.services.telegram.ConversationManager import route_update

# TELEGRAM_PHASE7_IMPORTS
from app.services.telegram.EventNormalizer import EventNormalizer, TRIGGER_TYPES
from app.services.telegram.TriggerRouter import TriggerRouter
from app.services.telegram.CommandRouter import CommandRouter
from app.services.telegram.BotManager import BotManager
from app.services.telegram.MessageParser import MessageParser
from app.services.telegram.AttachmentManager import AttachmentManager
from app.services.telegram.BotClient import BotClient
from app.services.telegram.FileManager import FileManager
from app.services.telegram.WorkflowSnapshot import render_workflow_snapshot
from app.services.WorkflowExecutionService import WorkflowExecutionService
from app.http.requests.WorkflowRequest import StartRun
from app.services.telegram.ConversationManager import route_update
from app.workflows.utils.SourceSelection import SOURCE_NODE_TYPES

log = logging.getLogger("cliptora.telegram")
TOKEN = re.compile(r"[0-9]{4,15}:[A-Za-z0-9_-]{20,}")


@dataclass
class BotConfig:
    key: str
    token: str
    # workflow_id -> (owner_user_id, credential_id or None for legacy fallback)
    workflow_sources: dict[int, tuple[int, int | None]] = field(default_factory=dict)
    # bot profile ID -> (CLIPTORA owner user ID, credential ID)
    profile_sources: dict[int, tuple[int, int]] = field(default_factory=dict)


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

        and (node.get("settings") or {}).get("enabled") is True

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
        os.environ.get("TELEGRAM_BOT_TOKEN")
        or os.environ.get("CLIPTORA_TELEGRAM_BOT_TOKEN")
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

    # Bot Manager profiles are also first-class polling sources. This keeps one
    # polling loop per token even when several workflows and profiles share it.
    with SessionLocal() as db:
        from app.services.CredentialService import CredentialService
        profiles = db.scalars(select(TelegramBotProfile).where(
            TelegramBotProfile.enabled.is_(True),
            TelegramBotProfile.delivery_mode == "polling",
        )).all()
        for profile in profiles:
            try:
                credential = CredentialService().resolve(
                    db, profile.user_id, profile.credential_id, "telegram",
                )
                token = str(credential.get("bot_token") or "").strip()
            except Exception as exc:
                log.warning("Unable to resolve Telegram bot profile %s (%s)",
                            profile.id, type(exc).__name__)
                continue
            if not TOKEN.fullmatch(token):
                continue
            key = hashlib.sha256(token.encode("utf-8")).hexdigest()[:24]
            bot = bots.setdefault(key, BotConfig(key=key, token=token))
            bot.profile_sources[profile.id] = (profile.user_id, profile.credential_id)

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
    except urllib.error.HTTPError as exc:
        code = exc.code

        try:
            error = json.loads(exc.read(65536))
            description = str(error.get("description") or "")
        except Exception:
            description = ""

        description = TOKEN.sub("[REDACTED]", description)
        description = description.replace(token, "[REDACTED]")
        description = description[:500]

        hints = {
            400: "Invalid Telegram request",
            401: "Invalid or revoked bot token",
            403: "Telegram access forbidden",
            404: "Telegram endpoint not found",
            409: "Another polling worker or webhook may be active",
            429: "Telegram rate limit reached",
        }

        hint = hints.get(code, "Telegram API error")

        raise RuntimeError(
            f"Telegram {method} failed: HTTP {code} - "
            f"{hint}. Details: {description}"
        ) from None

    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError(
            f"Telegram {method} connection failed "
            f"({type(exc).__name__})"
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
    settings: dict[str, Any] | None = None, reply_markup: dict | None = None,
) -> None:
    try:
        data: dict[str, Any] = {"chat_id": chat_id, "text": message[:3900]}
        markup = json.dumps(reply_markup, ensure_ascii=False) if reply_markup else _menu(settings or {})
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


def _import_attachments(db, run: WorkflowRun, event: dict[str, Any], token: str) -> None:
    """Persist opted-in Telegram files and update only this run snapshot."""
    attachments = event.get("attachments")
    parameters = event.get("parameters") if isinstance(event.get("parameters"), dict) else {}
    if not isinstance(attachments, list) or not attachments:
        return
    if event.get("download_attachments") is not True and parameters.get("download_attachments") is not True:
        return

    workspace = project_dir(run.user_id, run.project_id) / "runs" / str(run.id)
    workspace.mkdir(parents=True, exist_ok=True)
    manager = AttachmentManager(
        BotClient(token), workspace, run.user_id, run.project_id,
    )
    imported = manager.download_all(db, attachments)
    event["attachments"] = imported
    event["attachments_count"] = len(imported)

    source_id = manager.select_source(db, run, imported)
    if source_id is not None:
        run.source_id = source_id
        event["source_id"] = source_id
    nodes = json.loads(run.workflow_json)
    for candidate in nodes:
        settings = candidate.get("settings") if isinstance(candidate, dict) else None
        if not isinstance(settings, dict):
            continue
        trusted_event = settings.get("__cliptora_trigger_event")
        if isinstance(trusted_event, dict) and trusted_event.get("origin") == "telegram":
            settings["__cliptora_trigger_event"] = {**event, "origin": "telegram"}
        if source_id is not None and candidate.get("type") in SOURCE_NODE_TYPES:
            settings["source_id"] = source_id
    run.workflow_json = json.dumps(nodes, ensure_ascii=False)
    db.commit()



def _candidate(event, bot):

    if not bot.workflow_sources and not bot.profile_sources:

        return None

    matches = []

    with SessionLocal() as db:

        resolved = CommandRouter.resolve(db, list(bot.profile_sources), event)
        if resolved and resolved.get("action_type") == "run_workflow":
            arguments = str(event.get("arguments") or "").strip().casefold().split()
            confirmed = not resolved.get("confirmation_required") or "confirm" in arguments
            if confirmed and CommandRouter.permits(resolved, "workflows.run"):
                definition = db.scalar(select(WorkflowDefinition).where(
                    WorkflowDefinition.id == resolved.get("target_workflow_id"),
                    WorkflowDefinition.user_id == resolved.get("user_id"),
                ))
                source = bot.profile_sources.get(int(resolved["bot_id"]))
                if definition is not None and source is not None and source[0] == definition.user_id:
                    payload = dict(event)
                    runtime_parameters = dict(resolved.get("default_parameters") or {})
                    try:
                        parsed_parameters = MessageParser.parse(
                            str(event.get("text") or ""),
                            {"input_format": "text"},
                        ).get("values") or {}
                    except (ValueError, TypeError, json.JSONDecodeError):
                        parsed_parameters = {}
                    input_mapping = resolved.get("input_mapping") or {}
                    runtime_parameters.update({
                        input_mapping.get(key, key): value
                        for key, value in parsed_parameters.items()
                    })
                    payload.update({
                        "project_id": resolved.get("target_project_id") or definition.project_id,
                        "registry_command_id": resolved["id"],
                        "registry_bot_id": resolved["bot_id"],
                        "synthetic_trigger": True,
                        "parameters": runtime_parameters,
                    })
                    return definition.id, payload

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

            try:
                definition_nodes = json.loads(definition.nodes_json)
            except (TypeError, ValueError):
                definition_nodes = []
            if any(
                isinstance(candidate, dict) and candidate.get("type") == "ai.agent"
                for candidate in definition_nodes
            ):
                payload["assistant_message"] = True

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


class _ExecutorTasks:
    def __init__(self, workers):
        self.workers = workers

    def add_task(self, function, *args, **kwargs):
        self.workers.submit(function, *args, **kwargs)


def _requested_run(db, owner_id: int, event: dict) -> WorkflowRun | None:
    requested = next(
        (int(value) for value in event.get("args", []) if str(value).isdigit()),
        None,
    )
    statement = select(WorkflowRun).where(WorkflowRun.user_id == owner_id)
    if requested is not None:
        statement = statement.where(WorkflowRun.id == requested)
    return db.scalar(statement.order_by(WorkflowRun.id.desc()).limit(1))


def _skip_waiting_input(queue, run_id: int, event: dict) -> bool:
    if queue is None:
        return False
    row = queue.execute(
        "SELECT id FROM conversations WHERE run_id=? AND response_json IS NULL "
        "ORDER BY created_at DESC LIMIT 1",
        (run_id,),
    ).fetchone()
    if row is None:
        return False
    response = {
        "chat_id": event.get("chat_id"),
        "message_id": event.get("message_id"),
        "update_id": event.get("update_id"),
        "sender_id": event.get("sender_id"),
        "text": "skip",
        "value": "skip",
    }
    result = queue.execute(
        "UPDATE conversations SET response_json=? WHERE id=? AND response_json IS NULL",
        (json.dumps(response, ensure_ascii=False), row[0]),
    )
    if result.rowcount == 1:
        queue.execute(
            "INSERT INTO conversation_messages "
            "(conversation_id,direction,payload_json,created_at) VALUES (?,?,?,?)",
            (row[0], "incoming", json.dumps(response, ensure_ascii=False), time.time()),
        )
    return result.rowcount == 1


def _execution_operation(db, resolved: dict, event: dict, bot: BotConfig,
                         queue=None, workers=None) -> dict | str:
    command = str(resolved.get("command") or "")
    owner_id = int(resolved["user_id"])
    permission = "workflows.read" if command == "screenshot" else (
        "workflows.cancel" if command == "cancel" else "workflows.retry"
    )
    if command == "skip":
        permission = "workflows.run"
    if not CommandRouter.permits(resolved, permission):
        return "This command is not authorized for your Telegram user."

    run = _requested_run(db, owner_id, event)
    if run is None:
        return "No matching execution found."

    if command == "cancel":
        if run.state == "queued":
            run.state = "cancelled"
            run.finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
        elif run.state in {"running", "waiting_input"}:
            run.state = "cancelling" if run.state == "running" else "cancelled"
            if run.state == "cancelled":
                run.finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
        else:
            return f"Run #{run.id} is already {run.state}."
        db.commit()
        return f"Run #{run.id} cancellation requested ({run.state})."

    if command == "skip":
        if run.state != "waiting_input":
            return f"Run #{run.id} is not waiting for Telegram input."
        if not _skip_waiting_input(queue, run.id, event):
            return f"Run #{run.id} has no skippable pending question."
        return f"Skipped the pending input for Run #{run.id}."

    if command == "screenshot":
        workspace = project_dir(run.user_id, run.project_id) / "runs" / str(run.id)
        target = render_workflow_snapshot(run, workspace / "telegram-workflow-state.png")
        manager = FileManager(BotClient(bot.token), workspace)
        manager.send(
            "sendPhoto", "photo", "local_file", target,
            {"chat_id": event["chat_id"],
             "caption": f"Workflow #{run.workflow_id} · Run #{run.id} · {run.state} · {run.progress}%"},
        )
        return {"_delivered": True}

    if workers is None:
        return "Execution worker is unavailable."
    if command == "retry" and run.state not in {"failed", "cancelled"}:
        return f"Run #{run.id} must be failed or cancelled before retry."
    if command == "resume" and run.state not in {"completed", "failed", "cancelled"}:
        return f"Run #{run.id} is still active."

    service = WorkflowExecutionService()
    user = SimpleNamespace(id=owner_id)
    background = _ExecutorTasks(workers)
    if command == "retry":
        result = service.retry_run(run.project_id, run.id, background, db, user)
    else:
        result = service.start_run(
            run.project_id,
            StartRun(
                workflow_id=run.workflow_id,
                source_id=run.source_id,
                execution_mode="resume",
                resume_run_id=run.id,
            ),
            background, db, user,
        )
    return f"Run #{result['id']} queued from Run #{run.id} ({command})."


def _registered_response(event: dict, bot: BotConfig, queue=None, workers=None) -> dict | str | None:
    """Handle safe read-only registry commands before workflow trigger dispatch."""
    with SessionLocal() as db:
        resolved = CommandRouter.resolve(db, list(bot.profile_sources), event)
        if resolved is None:
            return None
        action = resolved.get("action_type")
        command = resolved.get("command")
        owner_id = int(resolved["user_id"])

        if action == "internal_operation" and command in {
            "cancel", "retry", "resume", "skip", "screenshot",
        }:
            return _execution_operation(db, resolved, event, bot, queue, workers)

        if action == "open_menu" or command in {"start", "help", "menu"}:
            menu = db.scalar(select(TelegramMenu).where(
                TelegramMenu.bot_id == resolved["bot_id"],
                TelegramMenu.enabled.is_(True),
            ).order_by(TelegramMenu.favorite.desc(), TelegramMenu.id).limit(1))
            if menu is not None:
                return BotManager.render_menu_row(menu, resolved.get("default_parameters") or {})
            rows = db.scalars(select(TelegramBotCommand).where(
                TelegramBotCommand.bot_id == resolved["bot_id"],
                TelegramBotCommand.enabled.is_(True),
            ).order_by(TelegramBotCommand.command)).all()
            listing = "\n".join(f"/{row.command} — {row.description}" for row in rows[:40])
            return f"{app_settings().app_name} Telegram commands\n\n" + (listing or "No enabled commands are configured.")

        if action == "send_saved_message" and CommandRouter.permits(resolved, "templates.read"):
            template = db.scalar(select(TelegramMessageTemplate).where(
                TelegramMessageTemplate.id == resolved.get("target_template_id"),
                TelegramMessageTemplate.user_id == owner_id,
                TelegramMessageTemplate.enabled.is_(True),
            ))
            if template is None:
                return "The saved message is unavailable."
            values = resolved.get("default_parameters") or {}
            body = template.body
            variables = json.loads(template.variables_json or "[]")
            defaults = json.loads(template.defaults_json or "{}")
            merged = {**defaults, **values}
            missing = [name for name in variables if name not in merged]
            if missing:
                return "Missing template values: " + ", ".join(missing)
            for name, value in merged.items():
                body = re.sub(r"\{\{\s*" + re.escape(name) + r"\s*\}\}", str(value), body)
            return body[:3900]

        if action != "retrieve_information":
            return None

        if command in {"projects", "project"} and CommandRouter.permits(resolved, "projects.read"):
            rows = db.scalars(select(Project).where(Project.owner_id == owner_id).order_by(Project.id.desc()).limit(20)).all()
            return "Projects\n\n" + ("\n".join(f"#{row.id} — {row.name}" for row in rows) or "No projects found.")
        if command in {"workflows", "workflow"} and CommandRouter.permits(resolved, "workflows.read"):
            rows = db.scalars(select(WorkflowDefinition).where(
                WorkflowDefinition.user_id == owner_id,
            ).order_by(WorkflowDefinition.id.desc()).limit(20)).all()
            return "Workflows\n\n" + ("\n".join(f"#{row.id} — {row.name}" for row in rows) or "No workflows found.")
        if command in {"status", "progress"} and CommandRouter.permits(resolved, "workflows.read"):
            requested = next((int(value) for value in event.get("args", []) if str(value).isdigit()), None)
            statement = select(WorkflowRun).where(WorkflowRun.user_id == owner_id)
            if requested is not None:
                statement = statement.where(WorkflowRun.id == requested)
            row = db.scalar(statement.order_by(WorkflowRun.id.desc()).limit(1))
            if row is None:
                return "No matching execution found."
            project = db.scalar(select(Project).where(Project.id == row.project_id))
            definition = db.scalar(select(WorkflowDefinition).where(WorkflowDefinition.id == row.workflow_id))
            try:
                nodes = json.loads(row.workflow_json or "[]")
                results = json.loads(row.results_json or "{}")
            except (TypeError, ValueError):
                nodes, results = [], {}
            nodes = nodes if isinstance(nodes, list) else []
            results = results if isinstance(results, dict) else {}
            states = {"completed": [], "failed": [], "skipped": [], "pending": []}
            labels = {}
            for node in nodes:
                if not isinstance(node, dict):
                    continue
                node_id = str(node.get("id") or "")
                labels[node_id] = str((node.get("settings") or {}).get("label") or node.get("type") or node_id)
                detail = results.get(node_id) if isinstance(results.get(node_id), dict) else {}
                state = detail.get("state")
                if state in {"completed", "failed", "skipped"}:
                    states[state].append(node_id)
                elif state != "running":
                    states["pending"].append(node_id)
            current_detail = results.get(row.current_node) if isinstance(results.get(row.current_node), dict) else {}
            elapsed_end = row.finished_at or datetime.now(timezone.utc).replace(tzinfo=None)
            elapsed = max(0, int((elapsed_end - row.created_at).total_seconds())) if row.created_at else 0
            progress_text = f"{row.progress}%" if row.progress or row.state in {"completed", "failed", "cancelled"} else "indeterminate"
            current_label = labels.get(row.current_node, row.current_node or "-")
            sub_node = "-"
            live = current_detail.get("item_execution_live")
            if isinstance(live, dict):
                active = next((item for item in live.get("items", []) if isinstance(item, dict) and item.get("state") == "running"), None)
                if active:
                    sub_node = str(active.get("label") or active.get("id") or active.get("index") or "-")
            eta = current_detail.get("eta_seconds")
            eta_text = f"{int(eta)}s" if isinstance(eta, (int, float)) and eta >= 0 else "unavailable"
            error = str(row.error or current_detail.get("message") or "-")[:400]
            return "\n".join([
                f"Execution #{row.id}",
                f"Project: {project.name if project else f'#{row.project_id}'}",
                f"Workflow: {definition.name if definition else f'#{row.workflow_id}'}",
                f"State: {row.state}",
                f"Progress: {progress_text}",
                f"Current node: {current_label}",
                f"Current sub-node: {sub_node}",
                f"Operation: {current_detail.get('message') or current_detail.get('stage') or '-'}",
                f"Nodes: {len(states['completed'])} completed · {len(states['pending'])} pending · {len(states['failed'])} failed · {len(states['skipped'])} skipped",
                f"Started: {row.created_at.isoformat(sep=' ', timespec='seconds') if row.created_at else '-'} UTC",
                f"Elapsed: {elapsed}s",
                f"Estimated remaining: {eta_text}",
                f"Latest error: {error}",
            ])[:3900]
        if command in {"history", "errors"} and CommandRouter.permits(resolved, "workflows.read"):
            statement = select(WorkflowRun).where(WorkflowRun.user_id == owner_id)
            if command == "errors":
                statement = statement.where(WorkflowRun.state == "failed")
            rows = db.scalars(statement.order_by(WorkflowRun.id.desc()).limit(10)).all()
            lines = [f"Run #{row.id} · workflow #{row.workflow_id} · {row.state} · {row.progress}%"
                     + (f" · {str(row.error)[:120]}" if row.error else "") for row in rows]
            return "Executions\n\n" + ("\n".join(lines) or "No matching executions found.")
        if command == "templates" and CommandRouter.permits(resolved, "templates.read"):
            rows = db.scalars(select(TelegramMessageTemplate).where(
                TelegramMessageTemplate.user_id == owner_id,
                TelegramMessageTemplate.enabled.is_(True),
            ).order_by(TelegramMessageTemplate.favorite.desc(), TelegramMessageTemplate.name).limit(30)).all()
            return "Saved messages\n\n" + ("\n".join(f"#{row.id} — {row.name}" for row in rows) or "No templates found.")
        if command == "files" and CommandRouter.permits(resolved, "files.read"):
            rows = db.scalars(select(MediaAsset).join(Project, Project.id == MediaAsset.project_id).where(
                Project.owner_id == owner_id,
            ).order_by(MediaAsset.id.desc()).limit(20)).all()
            return "Recent media\n\n" + ("\n".join(f"#{row.id} — {row.name} ({row.kind})" for row in rows) or "No media found.")
        if command == "memory":
            count = db.scalar(select(func.count()).select_from(TelegramConversationSession).where(
                TelegramConversationSession.user_id == owner_id,
                TelegramConversationSession.chat_id == str(event.get("chat_id")),
            )) or 0
            return f"This chat has {count} active conversation context record(s)."
        if command in {"settings", "system"} and CommandRouter.permits(resolved, "system.read"):
            running = db.scalar(select(func.count()).select_from(WorkflowRun).where(
                WorkflowRun.user_id == owner_id,
                WorkflowRun.state.in_(("queued", "running", "waiting_input", "cancelling")),
            )) or 0
            return f"{app_settings().app_name} is online. Active workflow executions: {running}."
        return "This command is configured, but your Telegram permission does not authorize the operation."


def _menu_callback(event: dict, bot: BotConfig) -> tuple[dict, dict | str | None]:
    data = str(event.get("callback_data") or "")
    match = re.fullmatch(r"mn:(\d+):([a-f0-9]{8}):(page|\d+):(\d+)", data)
    if match is None:
        return event, None
    menu_id, version, selector, page = int(match.group(1)), match.group(2), match.group(3), int(match.group(4))
    with SessionLocal() as db:
        menu = db.scalar(select(TelegramMenu).where(
            TelegramMenu.id == menu_id,
            TelegramMenu.bot_id.in_(list(bot.profile_sources)),
            TelegramMenu.enabled.is_(True),
        ))
        if menu is None:
            return event, "This menu is no longer available."
        if hashlib.sha256(menu.items_json.encode("utf-8")).hexdigest()[:8] != version:
            return event, "This menu is stale. Open it again."
        permission = db.scalar(select(TelegramBotPermission).where(
            TelegramBotPermission.bot_id == menu.bot_id,
            TelegramBotPermission.telegram_user_id == event.get("sender_id"),
            TelegramBotPermission.enabled.is_(True),
        ))
        if permission is None:
            return event, "This Telegram user is not authorized."
        if selector == "page":
            result = BotManager.render_menu_row(menu, page=page)
            result["edit"] = True
            return event, result
        try:
            items = json.loads(menu.items_json or "[]")
        except (TypeError, ValueError):
            return event, "This menu configuration is invalid."
        index = int(selector)
        if index >= len(items):
            return event, "This menu button is stale. Open the menu again."
        item = items[index]
        action = item.get("action", "value")
        if action in {"menu", "back"}:
            target_id = item.get("target_menu_id") if action == "menu" else menu.parent_id
            target = db.scalar(select(TelegramMenu).where(
                TelegramMenu.id == target_id, TelegramMenu.bot_id == menu.bot_id,
                TelegramMenu.enabled.is_(True),
            )) if target_id else None
            if target is None:
                return event, "The target menu is unavailable."
            result = BotManager.render_menu_row(target)
            result["edit"] = True
            return event, result
        try:
            advanced = json.loads(menu.advanced_json or "{}")
        except (TypeError, ValueError):
            advanced = {}
        configured_values = advanced.get("values") if isinstance(advanced.get("values"), dict) else {}
        substitute = lambda value: re.sub(
            r"\{\{\s*([A-Za-z_][A-Za-z0-9_]{0,79})\s*\}\}",
            lambda found: str(configured_values.get(found.group(1), found.group(0))), str(value),
        )
        command = substitute(item.get("command") or item.get("value") or "").removeprefix("/").lower()
        if action in {"command", "workflow", "saved_message", "internal"} and command:
            event = {
                **event, "command": f"/{command}", "text": f"/{command}",
                "original_text": f"/{command}", "arguments": "", "args": [],
            }
            return event, None
        return event, substitute(item.get("value") or item.get("label") or "Selected")




def _resume_answered_conversations(queue, workers):
    try:
        rows = queue.execute(
            """
            SELECT DISTINCT c.run_id
            FROM conversations AS c
            WHERE c.response_json IS NOT NULL
              AND c.run_id IS NOT NULL
              AND NOT EXISTS (
                  SELECT 1
                  FROM conversations AS pending
                  WHERE pending.run_id = c.run_id
                    AND pending.response_json IS NULL
              )
              AND NOT EXISTS (
                  SELECT 1
                  FROM conversations AS newer
                  WHERE newer.run_id = c.run_id
                    AND newer.created_at > c.created_at
              )
"""
        ).fetchall()
    except sqlite3.OperationalError:
        return

    for (run_id,) in rows:
        try:
            with SessionLocal() as db:
                run = db.scalar(
                    select(WorkflowRun)
                    .where(WorkflowRun.id == int(run_id))
                    .with_for_update()
                )

                if run is None or run.state != "waiting_input":
                    continue

                run.state = "queued"
                db.commit()

                try:
                    workers.submit(process_run, int(run_id))
                except Exception:
                    db.refresh(run)
                    if run.state == "queued":
                        run.state = "waiting_input"
                        db.commit()
                    raise

                log.info(
                    "Resuming Telegram conversation run=%s",
                    run_id,
                )

        except Exception:
            log.exception(
                "Unable to resume Telegram run=%s",
                run_id,
            )


def _store_updates(queue, updates, bot, workers):

    try:

        normalized_batch = {
            item.get("update_id"): EventNormalizer.normalize(item)
            for item in updates
            if isinstance(item, dict) and type(item.get("update_id")) is int
        }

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

            resumed_run_id = route_update(queue, update)
            if resumed_run_id:

                queue.execute(

                    "INSERT OR IGNORE INTO incoming "

                    "(update_id,workflow_id,chat_id,"

                    "payload_json,state) "

                    "VALUES (?,?,?,?,?)",

                    (uid, 0, 0, "{}", "consumed"),

                )

                # Resume after the durable queue commit.

                continue

            event = EventNormalizer.normalize(

                update

            )

            if event is not None and event.get("media_group_id"):
                siblings = [
                    value for value in normalized_batch.values()
                    if isinstance(value, dict)
                    and value.get("media_group_id") == event.get("media_group_id")
                    and value.get("chat_id") == event.get("chat_id")
                    and value.get("sender_id") == event.get("sender_id")
                ]
                siblings.sort(key=lambda value: value["update_id"])
                leader = siblings[0]
                if uid != leader["update_id"]:
                    queue.execute(
                        "INSERT OR IGNORE INTO incoming "
                        "(update_id,workflow_id,chat_id,payload_json,state) VALUES (?,?,?,?,?)",
                        (uid, 0, event["chat_id"], json.dumps(event, ensure_ascii=False), "consumed"),
                    )
                    continue
                event = dict(next((item for item in siblings if item.get("text")), leader))
                event["update_id"] = leader["update_id"]
                event["attachments"] = [
                    attachment
                    for item in siblings
                    for attachment in (item.get("attachments") or [])
                ]
                event["attachments_count"] = len(event["attachments"])
                event["has_media"] = bool(event["attachments"])
                for item in siblings[1:]:
                    queue.execute(
                        "INSERT OR IGNORE INTO incoming "
                        "(update_id,workflow_id,chat_id,payload_json,state) VALUES (?,?,?,?,?)",
                        (item["update_id"], 0, event["chat_id"], json.dumps(item, ensure_ascii=False), "consumed"),
                    )

            menu_response = None
            if event is not None:
                event, menu_response = _menu_callback(event, bot)
                if str(event.get("callback_data") or "").startswith("mn:") and event.get("callback_query_id"):
                    try:
                        _api(bot.token, "answerCallbackQuery", {
                            "callback_query_id": event["callback_query_id"],
                        })
                    except Exception:
                        log.warning("Unable to acknowledge Telegram menu callback")
            response = menu_response if menu_response is not None else (
                _registered_response(event, bot, queue, workers) if event is not None else None
            )
            if response is not None:
                if isinstance(response, dict):
                    if response.get("_delivered") is True:
                        queue.execute(
                            "INSERT OR IGNORE INTO incoming "
                            "(update_id,workflow_id,chat_id,payload_json,state) VALUES (?,?,?,?,?)",
                            (uid, 0, event["chat_id"], json.dumps(event, ensure_ascii=False), "consumed"),
                        )
                        continue
                    payload = {
                        "chat_id": event["chat_id"],
                        "text": str(response.get("text") or "Choose an option")[:3900],
                        "reply_markup": json.dumps(response.get("reply_markup") or {}, ensure_ascii=False),
                    }
                    if response.get("edit") and event.get("message_id"):
                        payload["message_id"] = event["message_id"]
                        _api(bot.token, "editMessageText", payload)
                    else:
                        _api(bot.token, "sendMessage", payload)
                else:
                    _notify(bot.token, event["chat_id"], response)
                queue.execute(
                    "INSERT OR IGNORE INTO incoming "
                    "(update_id,workflow_id,chat_id,payload_json,state) VALUES (?,?,?,?,?)",
                    (uid, 0, event["chat_id"], json.dumps(event, ensure_ascii=False), "consumed"),
                )
                continue

            if event is not None and event.get("command") in {
                "/start", "/help", "/menu"
            }:
                queue.execute(
                    "INSERT OR IGNORE INTO incoming "
                    "(update_id,workflow_id,chat_id,payload_json,state) "
                    "VALUES (?,?,?,?,?)",
                    (uid, 0, 0, "{}", "consumed"),
                )
                continue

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


def _queued_event_as_update(event: dict) -> dict:
    """Rebuild the Telegram subset needed by route_update from a normalized event."""
    chat = dict(event.get("chat") or {})
    chat.setdefault("id", event.get("chat_id"))
    chat.setdefault("type", event.get("chat_type") or "private")
    sender = dict(event.get("sender") or {})
    sender.setdefault("id", event.get("sender_id"))
    message = {
        "message_id": event.get("message_id"),
        "date": event.get("date"),
        "text": event.get("text") or event.get("caption"),
        "chat": chat,
        "from": sender,
    }
    return {"update_id": event.get("update_id"), "message": message}


def _reconcile_shadowed_pending(queue: sqlite3.Connection) -> int:
    """Route answers that arrived during the run/question creation race."""
    rows = queue.execute(
        "SELECT pending.update_id,pending.payload_json FROM incoming AS pending "
        "WHERE pending.state='pending' AND EXISTS ("
        "SELECT 1 FROM incoming AS active WHERE active.state='started' "
        "AND active.workflow_id=pending.workflow_id "
        "AND active.chat_id=pending.chat_id AND active.update_id<pending.update_id) "
        "ORDER BY pending.update_id"
    ).fetchall()
    routed = 0
    for update_id, payload_json in rows:
        event = json.loads(payload_json)
        if route_update(queue, _queued_event_as_update(event)):
            queue.execute(
                "UPDATE incoming SET state='consumed' WHERE update_id=?",
                (update_id,),
            )
            routed += 1
    queue.commit()
    return routed


def _consume_shadowed_pending(
    queue: sqlite3.Connection, update_id: int, workflow_id: int, chat_id: int,
) -> None:
    queue.execute(
        "UPDATE incoming SET state='consumed' WHERE state='pending' "
        "AND workflow_id=? AND chat_id=? AND update_id>?",
        (workflow_id, chat_id, update_id),
    )


def _dispatch_pending(
    queue: sqlite3.Connection, workers: ThreadPoolExecutor, bot: BotConfig,
) -> None:
    pending = queue.execute(
        "SELECT update_id,workflow_id,chat_id,payload_json "
        "FROM incoming AS pending WHERE state='pending' AND ("
        "json_extract(pending.payload_json,'$.assistant_message') = 1 OR NOT EXISTS ("
        "SELECT 1 FROM incoming AS active WHERE active.state='started' "
        "AND active.workflow_id=pending.workflow_id "
        "AND active.chat_id=pending.chat_id AND active.update_id<pending.update_id)) "
        "ORDER BY update_id LIMIT 30"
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

                synthetic = event.get("synthetic_trigger") is True

                if node is None and not synthetic:

                    raise HTTPException(
                        422,
                        "Telegram trigger unavailable",
                    )

                cfg = node.get("settings") or {} if node is not None else {}

                if synthetic:
                    resolved = CommandRouter.resolve(db, list(bot.profile_sources), event)
                    if (
                        resolved is None
                        or resolved.get("id") != event.get("registry_command_id")
                        or resolved.get("target_workflow_id") != workflow_id
                        or not CommandRouter.permits(resolved, "workflows.run")
                    ):
                        raise HTTPException(403, "Telegram command authorization changed")
                    arguments = str(event.get("arguments") or "").strip().casefold().split()
                    if resolved.get("confirmation_required") and "confirm" not in arguments:
                        raise HTTPException(409, "Confirmation required: repeat the command with confirm")
                    profile_source = bot.profile_sources.get(int(resolved["bot_id"]))
                    if profile_source is None or profile_source[0] != definition.user_id:
                        raise HTTPException(403, "Telegram bot profile changed")
                    credential_id = profile_source[1]
                else:
                    credential_id = cfg.get("credential_id")

                actual_id = (

                    credential_id

                    if type(credential_id) is int

                    and credential_id > 0

                    else None

                )

                if not synthetic and bot.workflow_sources.get(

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

                if synthetic:
                    event["trigger_type"] = "core.telegram_trigger"
                    event["trigger_node_id"] = None
                elif event.get("event_type") is not None:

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

                if not synthetic:
                    event["trigger_type"] = node["type"]
                    event["trigger_node_id"] = node["id"]

                run = launch_external_event(
                    db, workflow_id=workflow_id, origin="telegram",
                    event=event, project_id=event.get("project_id"),
                    user_id=definition.user_id,
                    allow_synthetic_trigger=synthetic,
                )
                download_requested = (
                    cfg.get("download_attachments") is True
                    or (
                        isinstance(event.get("parameters"), dict)
                        and event["parameters"].get("download_attachments") is True
                    )
                )
                if download_requested:
                    event["download_attachments"] = True
                try:
                    _import_attachments(db, run, event, bot.token)
                except Exception as exc:
                    db.rollback()
                    failed = db.get(WorkflowRun, run.id)
                    if failed is not None:
                        safe_error = str(exc).replace(bot.token, "[REDACTED]")[:500]
                        failed.state = "failed"
                        failed.error = f"Telegram attachment import failed: {safe_error}"
                        failed.finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
                        db.commit()
                    raise HTTPException(422, "Telegram attachment import failed") from None
            queue.execute(
                "UPDATE incoming SET state='started',run_id=? WHERE update_id=?",
                (run.id, update_id),
            )
            queue.commit()  # Save run ID before scheduling the worker.
            queue_driver = (
                os.environ.get("QUEUE_CONNECTION")
                or os.environ.get("WORKFLOW_QUEUE")
                or app_settings().queue_connection
            ).strip().lower()
            if queue_driver == "celery":
                from app.jobs.WorkflowTask import run_workflow
                run_workflow.delay(run.id)
            else:
                workers.submit(process_run, run.id)

            with SessionLocal() as db:
                definition = db.get(WorkflowDefinition, workflow_id)
                cfg = _trigger_settings(definition) if definition else {}
            start_message = str(cfg.get("start_message") or (
                f"{app_settings().app_name}: Workflow #{workflow_id}, Run #{run.id} started."
            ))
            start_message = (
                start_message.replace("{workflow_id}", str(workflow_id))
                .replace("{run_id}", str(run.id))
            )
            if event.get("assistant_message") is not True:
                _notify(bot.token, chat_id, start_message, cfg)
        except HTTPException as exc:
            if exc.status_code == 409:
                queue.execute(
                    "UPDATE incoming SET state='consumed' WHERE update_id=?",
                    (update_id,),
                )
                queue.commit()
                _notify(
                    bot.token,
                    chat_id,
                    "كاين Workflow خدام دابا. جاوب على السؤال الحالي أو كتب /cancel قبل ما تبدأ طلب جديد.",
                )
                continue
            log.warning("Telegram trigger %s rejected: %s", update_id, exc.detail)
            queue.execute(
                "UPDATE incoming SET state='failed' WHERE update_id=?", (update_id,)
            )
            queue.commit()
            _notify(bot.token, chat_id, f"{app_settings().app_name} trigger rejected: {exc.detail}")
        except Exception:
            log.exception(
                "Dispatch failed for bot %s update %s; retrying later", bot.key, update_id
            )


def _report_completed(queue: sqlite3.Connection, bot: BotConfig) -> None:
    started = queue.execute(
        "SELECT update_id,workflow_id,chat_id,run_id,payload_json FROM incoming "
        "WHERE state='started' AND run_id IS NOT NULL LIMIT 100"
    ).fetchall()
    with SessionLocal() as db:
        for update_id, workflow_id, chat_id, run_id, payload_json in started:
            run = db.get(WorkflowRun, run_id)
            if run is None or run.state not in {"completed", "failed", "cancelled"}:
                continue
            status = run.state if run.state in {"completed", "cancelled"} else "failed"
            try:
                assistant_turn = json.loads(payload_json).get("assistant_message") is True
            except (TypeError, ValueError):
                assistant_turn = False
            if not assistant_turn:
                _consume_shadowed_pending(queue, update_id, workflow_id, chat_id)
            queue.execute(
                "UPDATE incoming SET state=? WHERE update_id=?", (status, update_id)
            )
            extra = f" ({str(run.error)[:300]})" if run.error else ""
            if not assistant_turn:
                _notify(bot.token, chat_id, f"{app_settings().app_name} Run #{run_id}: {run.state}{extra}")
    queue.commit()


def _expire_conversations(queue: sqlite3.Connection, bot: BotConfig) -> None:
    """Fail abandoned waits deterministically instead of leaving runs suspended forever."""
    try:
        rows = queue.execute(
            "SELECT id,chat_id,run_id FROM conversations "
            "WHERE response_json IS NULL AND expires_at<=? AND run_id IS NOT NULL LIMIT 100",
            (time.time(),),
        ).fetchall()
    except sqlite3.OperationalError:
        return
    for session_id, chat_id, run_id in rows:
        with SessionLocal() as db:
            run = db.get(WorkflowRun, run_id)
            if run is not None and run.state == "waiting_input":
                run.state = "failed"
                run.error = "Telegram interaction expired before a response was received"
                run.finished_at = datetime.now(timezone.utc).replace(tzinfo=None)
                db.commit()
                _notify(bot.token, int(chat_id), f"{app_settings().app_name} Run #{run_id}: interaction expired.")
                active = queue.execute(
                    "SELECT update_id,workflow_id,chat_id FROM incoming "
                    "WHERE run_id=? AND state='started' LIMIT 1", (run_id,),
                ).fetchone()
                if active is not None:
                    _consume_shadowed_pending(queue, *active)
                queue.execute(
                    "UPDATE incoming SET state='failed' "
                    "WHERE run_id=? AND state='started'",
                    (run_id,),
                )
        queue.execute("DELETE FROM conversations WHERE id=?", (session_id,))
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
                _resume_answered_conversations(queue, workers)
                if _reconcile_shadowed_pending(queue):
                    _resume_answered_conversations(queue, workers)
                _expire_conversations(queue, bot)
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
                    _store_updates(queue, updates, bot, workers)
                _resume_answered_conversations(queue, workers)
                if _reconcile_shadowed_pending(queue):
                    _resume_answered_conversations(queue, workers)
                _expire_conversations(queue, bot)
                _report_completed(queue, bot)
                _dispatch_pending(queue, workers, bot)
            except Exception:
                log.exception("Telegram polling failed for bot %s", bot.key)
                time.sleep(5)
    finally:
        queue.close()



def _acquire_worker_lock():
    """Hold an OS-level lock for the entire worker lifetime."""
    directory = root_dir() / "telegram"
    directory.mkdir(parents=True, exist_ok=True)

    lock_path = directory / "worker.lock"
    handle = lock_path.open("a+b")

    try:
        handle.seek(0, os.SEEK_END)

        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()

        handle.seek(0)

        if os.name == "nt":
            import msvcrt
            msvcrt.locking(
                handle.fileno(),
                msvcrt.LK_NBLCK,
                1,
            )
        else:
            import fcntl
            fcntl.flock(
                handle.fileno(),
                fcntl.LOCK_EX | fcntl.LOCK_NB,
            )

    except OSError:
        handle.close()
        return None

    return handle


def _run_worker() -> None:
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


def main() -> None:
    logging.basicConfig(level=logging.INFO)

    lock = _acquire_worker_lock()

    if lock is None:
        log.warning(
            "Telegram worker lock unavailable. "
            "Another worker may already be running. "
            "Exiting safely."
        )
        return

    try:
        log.info(
            "Telegram single-instance lock acquired: pid=%s",
            os.getpid(),
        )
        _run_worker()

    finally:
        lock.close()
        log.info("Telegram worker lock released")



if __name__ == "__main__":
    main()
