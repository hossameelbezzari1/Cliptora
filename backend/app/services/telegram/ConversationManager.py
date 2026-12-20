from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import time

from contextlib import closing

from app.workflows.utils.Credentials import credential_field
from app.services.telegram.ExecutionIdentity import current_run_id


class ConversationError(RuntimeError):
    pass


class ConversationCancelled(ConversationError):
    """The Telegram user explicitly cancelled the active interaction."""


class ConversationPending(RuntimeError):
    """Signal that a workflow must release its worker until Telegram replies."""

    def __init__(self, run_id: int):
        super().__init__("Waiting for Telegram response")
        self.run_id = int(run_id)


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
            chat_id INTEGER NOT NULL,
            kind TEXT NOT NULL,
            created_at REAL NOT NULL,
            expires_at REAL NOT NULL,
            choices_json TEXT NOT NULL DEFAULT '{}',
            response_json TEXT
        )
    """)
    columns = {row[1] for row in db.execute("PRAGMA table_info(conversations)")}
    if "run_id" not in columns:
        db.execute("ALTER TABLE conversations ADD COLUMN run_id INTEGER")
    if "session_key" not in columns:
        db.execute("ALTER TABLE conversations ADD COLUMN session_key TEXT NOT NULL DEFAULT ''")
    schema_row = db.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='conversations'"
    ).fetchone()
    schema_sql = str(schema_row[0] if schema_row else "").upper()
    if "CHAT_ID INTEGER NOT NULL UNIQUE" in schema_sql:
        db.execute("ALTER TABLE conversations RENAME TO conversations_legacy")
        db.execute("""
            CREATE TABLE conversations (
                id TEXT PRIMARY KEY,
                chat_id INTEGER NOT NULL,
                kind TEXT NOT NULL,
                created_at REAL NOT NULL,
                expires_at REAL NOT NULL,
                choices_json TEXT NOT NULL DEFAULT '{}',
                response_json TEXT,
                run_id INTEGER,
                session_key TEXT NOT NULL DEFAULT ''
            )
        """)
        db.execute("""
            INSERT INTO conversations
            (id,chat_id,kind,created_at,expires_at,choices_json,response_json,run_id,session_key)
            SELECT id,chat_id,kind,created_at,expires_at,choices_json,response_json,run_id,session_key
            FROM conversations_legacy
        """)
        db.execute("DROP TABLE conversations_legacy")
    db.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_conversations_active_chat
        ON conversations(chat_id) WHERE response_json IS NULL
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS conversation_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id TEXT NOT NULL,
            direction TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at REAL NOT NULL
        )
    """)


class ConversationManager:

    @staticmethod
    def open(chat_id, kind, seconds, choices=None, session_key=""):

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
        run_id = current_run_id()
        session_key = str(session_key or "")[:100]

        with closing(connect()) as db:
            with db:

                db.execute(
                    "DELETE FROM conversations "
                    "WHERE expires_at <= ?",
                    (now,),
                )

                if run_id is not None:
                    existing = db.execute(
                        "SELECT id FROM conversations WHERE run_id=? AND session_key=? "
                        "AND chat_id=? AND expires_at>? ORDER BY created_at DESC LIMIT 1",
                        (int(run_id), session_key, chat_id, now),
                    ).fetchone()
                    if existing:
                        return existing[0]

                try:

                    db.execute(
                        """
                        INSERT INTO conversations
                        (
                            id, chat_id, kind,
                            created_at, expires_at,
                            choices_json, run_id, session_key
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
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
                            int(run_id) if run_id is not None else None,
                            session_key,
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
                    "DELETE FROM conversations WHERE id=? "
                    "AND (response_json IS NOT NULL OR expires_at<=?)",
                    (ident, time.time()),
                )

    @staticmethod
    def has_response(ident):
        with closing(connect()) as db:
            row = db.execute(
                "SELECT response_json FROM conversations WHERE id=?",
                (ident,),
            ).fetchone()
        return bool(row and row[0] is not None)

    @staticmethod
    def discard(ident):
        with closing(connect()) as db:
            with db:
                db.execute("DELETE FROM conversations WHERE id=?", (ident,))

    @staticmethod
    def run_session_exists(session_key):
        run_id = current_run_id()
        if run_id is None:
            return False
        with closing(connect()) as db:
            row = db.execute(
                "SELECT 1 FROM conversations WHERE run_id=? AND session_key=? LIMIT 1",
                (int(run_id), str(session_key or "")[:100]),
            ).fetchone()
        return row is not None

    @staticmethod
    def close_run_sessions(session_key_prefix=""):
        run_id = current_run_id()
        if run_id is None:
            return
        with closing(connect()) as db:
            with db:
                db.execute(
                    "DELETE FROM conversations WHERE run_id=? AND session_key LIKE ?",
                    (int(run_id), f"{str(session_key_prefix)[:90]}%"),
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

            run_id = current_run_id()
            if run_id is not None:
                raise ConversationPending(run_id)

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
        SELECT id, kind, created_at, choices_json, run_id
        FROM conversations
        WHERE chat_id=?
          AND response_json IS NULL
          AND expires_at > ?
        """,
        (ident, time.time()),
    ).fetchone()

    if not row:
        return False

    session_id, expected, created, choices_json, run_id = row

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

    if result.rowcount == 1:
        db.execute(
            "INSERT INTO conversation_messages "
            "(conversation_id,direction,payload_json,created_at) VALUES (?,?,?,?)",
            (session_id, "incoming", json.dumps(response, ensure_ascii=False), time.time()),
        )

    return int(run_id) if result.rowcount == 1 and type(run_id) is int else (result.rowcount == 1)
