from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import time

from contextlib import closing

from app.workflows.utils.Credentials import credential_field


class ConversationError(RuntimeError):
    pass


def bot_key():

    token = credential_field("telegram", "bot_token")

    if not token:
        raise ConversationError(
            "Select a Telegram bot credential"
        )

    return hashlib.sha256(
        token.encode("utf-8")
    ).hexdigest()[:24]


def connect():

    from app.services.WorkflowService import root_dir

    directory = root_dir() / "telegram"
    directory.mkdir(parents=True, exist_ok=True)

    path = directory / (
        f"trigger_queue_{bot_key()}.sqlite3"
    )

    db = sqlite3.connect(path, timeout=30)

    db.execute("PRAGMA journal_mode=WAL")

    ensure_table(db)

    db.commit()

    return db


def ensure_table(db):

    db.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            id TEXT PRIMARY KEY,
            chat_id INTEGER NOT NULL UNIQUE,
            kind TEXT NOT NULL,
            created_at REAL NOT NULL,
            expires_at REAL NOT NULL,
            choices_json TEXT NOT NULL DEFAULT '{}',
            response_json TEXT
        )
    """)


class ConversationManager:

    @staticmethod
    def open(chat_id, kind, seconds, choices=None):

        if type(chat_id) is not int or chat_id <= 0:
            raise ConversationError(
                "Interactive waiting requires a private chat ID"
            )

        seconds = int(seconds)

        if not 5 <= seconds <= 3600:
            raise ConversationError(
                "Wait duration must be between 5 and 3600 seconds"
            )

        if kind not in ("text", "callback"):
            raise ConversationError(
                "Unsupported conversation type"
            )

        ident = secrets.token_hex(12)
        now = time.time()

        with closing(connect()) as db:
            with db:

                db.execute(
                    "DELETE FROM conversations "
                    "WHERE expires_at <= ?",
                    (now,),
                )

                try:

                    db.execute(
                        """
                        INSERT INTO conversations
                        (
                            id, chat_id, kind,
                            created_at, expires_at,
                            choices_json
                        )
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            ident,
                            chat_id,
                            kind,
                            now,
                            now + seconds,
                            json.dumps(
                                choices or {},
                                ensure_ascii=False,
                            ),
                        ),
                    )

                except sqlite3.IntegrityError:

                    raise ConversationError(
                        "Another conversation is active "
                        "for this bot and chat"
                    ) from None

        return ident

    @staticmethod
    def close(ident):

        with closing(connect()) as db:
            with db:

                db.execute(
                    "DELETE FROM conversations WHERE id=?",
                    (ident,),
                )

    @staticmethod
    def wait(ident, cancelled=None, progress=None):

        while True:

            if callable(cancelled) and cancelled():
                raise ConversationError(
                    "Conversation cancelled"
                )

            with closing(connect()) as db:

                row = db.execute(
                    """
                    SELECT expires_at, response_json
                    FROM conversations
                    WHERE id=?
                    """,
                    (ident,),
                ).fetchone()

            if row is None:
                raise ConversationError(
                    "Conversation session is unavailable"
                )

            expires_at, response = row

            if response is not None:
                return json.loads(response)

            remaining = max(
                0,
                int(expires_at - time.time()),
            )

            if time.time() >= expires_at:
                raise ConversationError(
                    "Response deadline reached"
                )

            if callable(progress):

                progress({
                    "stage": "waiting_for_reply",
                    "message": "Waiting for Telegram response",
                    "eta_seconds": remaining,
                })

            time.sleep(0.5)


def route_update(db, update):

    """
    Called by the existing Telegram polling worker.

    The caller commits the response and incoming update
    together so a consumed update is not replayed.
    """

    ensure_table(db)

    callback = update.get("callback_query")

    if isinstance(callback, dict):

        message = callback.get("message") or {}
        sender = callback.get("from") or {}
        chat = message.get("chat") or {}

        kind = "callback"

    else:

        message = update.get("message") or {}

        if not isinstance(message, dict):
            return False

        chat = message.get("chat") or {}
        sender = message.get("from") or {}
        kind = "text"

    ident = chat.get("id")

    if (
        type(ident) is not int
        or chat.get("type") != "private"
        or sender.get("id") != ident
    ):
        return False

    row = db.execute(
        """
        SELECT id, kind, created_at, choices_json
        FROM conversations
        WHERE chat_id=?
          AND response_json IS NULL
          AND expires_at > ?
        """,
        (ident, time.time()),
    ).fetchone()

    if not row:
        return False

    session_id, expected, created, choices_json = row

    text = str(message.get("text") or "").strip()

    if kind == "text":

        if text == "/cancel":

            response = {
                "cancelled": True,
                "chat_id": ident,
                "message_id": message.get("message_id"),
            }

        else:

            if expected != "text":
                return False

            if not text or text.startswith("/"):
                return False

            date = message.get("date")

            if type(date) is int and date < int(created):
                return False

            response = {
                "chat_id": ident,
                "message_id": message.get("message_id"),
                "update_id": update.get("update_id"),
                "sender_id": sender.get("id"),
                "text": text,
                "value": text,
            }

    else:

        if expected != "callback":
            return False

        data = str(callback.get("data") or "")
        prefix = f"ct:{session_id}:"

        if not data.startswith(prefix):
            return False

        choice_id = data[len(prefix):]

        choices = json.loads(choices_json)

        if choice_id not in choices:
            return False

        choice = choices[choice_id]

        response = {
            "chat_id": ident,
            "message_id": message.get("message_id"),
            "update_id": update.get("update_id"),
            "sender_id": sender.get("id"),
            "callback_query_id": callback.get("id"),
            "label": choice["label"],
            "value": choice["value"],
        }

    result = db.execute(
        """
        UPDATE conversations
        SET response_json=?
        WHERE id=? AND response_json IS NULL
        """,
        (
            json.dumps(response, ensure_ascii=False),
            session_id,
        ),
    )

    return result.rowcount == 1