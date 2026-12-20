from __future__ import annotations

import re

from sqlalchemy import select

from app.core.Database import SessionLocal
from app.models.Timestamps import now
from app.models.WorkflowRun import WorkflowRun
from app.models.TelegramExecution import (
    TelegramExecutionSubscription,
)

from app.services.CredentialService import CredentialService
from app.services.telegram.BotClient import (
    BotClient,
    TelegramAPIError,
)

from app.services.telegram.ExecutionIdentity import (
    current_run_id,
)

from app.workflows.utils.Credentials import _owner


TERMINAL_STATES = {
    "completed",
    "failed",
    "cancelled",
}


DEFAULT_TEMPLATE = (
    "{title}\n\n"
    "Execution #{run_id}\n"
    "Status: {status}\n\n"
    "{progress_bar} {progress}%\n\n"
    "Current step: {current_node}"
)


class ProgressManager:

    @staticmethod
    def owned_run(db, run_id=None):

        owner = _owner.get()

        if owner is None:
            raise ValueError(
                "Authenticated workflow owner required"
            )

        ident = run_id or current_run_id()

        if not ident:
            raise ValueError(
                "Workflow execution ID unavailable"
            )

        row = db.get(
            WorkflowRun,
            int(ident),
        )

        if row is None or row.user_id != owner:

            raise ValueError(
                "Workflow execution not found"
            )

        return row

    @staticmethod
    def snapshot(row):

        progress = max(
            0,
            min(int(row.progress or 0), 100),
        )

        filled = progress // 10

        return {
            "run_id": row.id,
            "project_id": row.project_id,
            "workflow_id": row.workflow_id,
            "status": row.state,
            "progress": progress,
            "progress_bar": (
                "\u2588" * filled
                + "\u2591" * (10 - filled)
            ),
            "current_node": (
                row.current_node or "-"
            ),
        }

    @classmethod
    def render(
        cls,
        row,
        title,
        template,
    ):

        values = {
            **cls.snapshot(row),
            "title": title,
        }

        result = re.sub(
            r"\{([a-z_]+)\}",
            lambda match: str(
                values.get(
                    match.group(1),
                    match.group(0),
                )
            ),
            template or DEFAULT_TEMPLATE,
        )

        return result[:4096]

    @classmethod
    def subscribe(
        cls,
        node,
        config,
        client,
        chat_id,
    ):

        credential_id = (
            node.get("settings") or {}
        ).get("credential_id")

        if type(credential_id) is not int:
            raise ValueError(
                "Telegram credential required"
            )

        node_id = str(node.get("id") or "")

        if not node_id:
            raise ValueError("Node ID required")

        title = str(
            config.get("title")
            or "CLIPTORA Workflow"
        )[:200]

        template = str(
            config.get("template")
            or DEFAULT_TEMPLATE
        )

        interval = int(
            config.get(
                "interval_seconds",
                10,
            )
        )

        if not 5 <= interval <= 300:
            raise ValueError(
                "Update interval must be 5 to 300 seconds"
            )

        with SessionLocal() as db:

            run = cls.owned_run(db)

            existing = db.scalar(
                select(
                    TelegramExecutionSubscription
                ).where(
                    TelegramExecutionSubscription.run_id
                    == run.id,
                    TelegramExecutionSubscription.node_id
                    == node_id,
                )
            )

            if existing is not None:

                return {
                    "ok": True,
                    "run_id": run.id,
                    "chat_id": existing.chat_id,
                    "message_id": existing.message_id,
                    "subscription_id": existing.id,
                    "reused": True,
                }

            text = cls.render(
                run,
                title,
                template,
            )

            result = client.call(
                "sendMessage",
                {
                    "chat_id": chat_id,
                    "text": text,
                },
            )

            subscription = TelegramExecutionSubscription(
                user_id=run.user_id,
                run_id=run.id,
                credential_id=credential_id,
                node_id=node_id,
                chat_id=str(chat_id),
                message_id=int(result["message_id"]),
                title=title,
                template=template,
                interval_seconds=interval,
                status="active",
                last_text=text,
                last_updated_at=now(),
            )

            db.add(subscription)
            db.commit()
            db.refresh(subscription)

            return {
                "ok": True,
                "run_id": run.id,
                "chat_id": chat_id,
                "message_id": subscription.message_id,
                "subscription_id": subscription.id,
                "reused": False,
            }

    @classmethod
    def update_pending(cls):

        with SessionLocal() as db:

            rows = db.scalars(
                select(
                    TelegramExecutionSubscription
                ).where(
                    TelegramExecutionSubscription.status
                    == "active"
                ).order_by(
                    TelegramExecutionSubscription.last_updated_at
                ).limit(30)
            ).all()

            identifiers = [
                row.id for row in rows
            ]

        for ident in identifiers:

            try:
                cls.update_one(ident)

            except Exception:
                # Never interrupt workflow execution
                # because a notification could not be sent.
                continue

    @classmethod
    def update_one(cls, subscription_id):

        with SessionLocal() as db:

            row = db.get(
                TelegramExecutionSubscription,
                subscription_id,
            )

            if row is None or row.status != "active":
                return

            run = db.get(
                WorkflowRun,
                row.run_id,
            )

            if (
                run is None
                or run.user_id != row.user_id
            ):
                row.status = "failed"
                db.commit()
                return

            terminal = (
                run.state in TERMINAL_STATES
            )

            current_time = now()

            if row.last_updated_at and not terminal:

                elapsed = (
                    current_time
                    - row.last_updated_at
                ).total_seconds()

                if elapsed < row.interval_seconds:
                    return

            text = cls.render(
                run,
                row.title,
                row.template,
            )

            if text == row.last_text:

                row.last_updated_at = current_time

                if terminal:
                    row.status = "completed"

                db.commit()
                return

            credentials = CredentialService().resolve(
                db,
                row.user_id,
                row.credential_id,
                "telegram",
            )

            client = BotClient(
                credentials.get("bot_token", ""),
                timeout=10,
            )

            try:

                client.call(
                    "editMessageText",
                    {
                        "chat_id": row.chat_id,
                        "message_id": row.message_id,
                        "text": text,
                    },
                )

            except TelegramAPIError as exc:

                message = str(exc).lower()

                if "message is not modified" not in message:

                    if exc.code in (
                        400,
                        401,
                        403,
                    ):
                        row.status = "failed"

                    row.last_updated_at = current_time

                    db.commit()
                    return

            row.last_text = text
            row.last_updated_at = current_time

            if terminal:
                row.status = "completed"

            db.commit()