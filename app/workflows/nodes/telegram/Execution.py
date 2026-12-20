from __future__ import annotations

from app.core.Database import SessionLocal

from app.services.telegram.ProgressManager import (
    ProgressManager,
    DEFAULT_TEMPLATE,
)

from app.services.telegram.SessionManager import (
    SessionManager,
)

from app.services.telegram.ConversationManager import (
    ConversationManager,
    ConversationCancelled,
    ConversationError,
)

from app.services.telegram.KeyboardBuilder import (
    KeyboardBuilder,
)

from .TelegramNodeBase import (
    TelegramNodeBase,
    COMMON,
    CHAT,
    metadata,
    string_field,
    integer_field,
    boolean_field,
    textarea_field,
    object_field,
    choice_field,
    chat_id,
    text_value,
)


PROGRESS_FIELDS = {
    "chat_id": CHAT,

    "title": string_field(
        "Execution Title",
        "CLIPTORA Workflow",
    ),

    "template": textarea_field(
        "Message Template",
        DEFAULT_TEMPLATE,
    ),

    "interval_seconds": integer_field(
        "Update Interval (seconds)",
        10,
    ),
}


FIELDS = {

    "telegram.execution_progress": {
        **PROGRESS_FIELDS,
    },

    "telegram.execution_notification": {

        "chat_id": CHAT,

        "title": string_field(
            "Notification Title",
            "CLIPTORA Notification",
        ),

        "message": textarea_field(
            "Message",
            "Workflow status: {status}\nProgress: {progress}%",
        ),

        "disable_notification": boolean_field(
            "Silent Notification"
        ),
    },

    "telegram.request_approval": {

        "chat_id": CHAT,

        "message": textarea_field(
            "Approval Message",
            "Do you approve this operation?",
        ),

        "approve_label": string_field(
            "Approve Button",
            "Approve",
        ),

        "reject_label": string_field(
            "Reject Button",
            "Reject",
        ),

        "wait_seconds": integer_field(
            "Approval Timeout (seconds)",
            300,
        ),

        "reject_policy": choice_field(
            "On Rejection",
            ["continue", "stop"],
            "continue",
        ),
    },

    "telegram.status_dashboard": {

        **PROGRESS_FIELDS,

        "run_id": integer_field(
            "Execution ID (0 = Current)",
            0,
        ),

        "live_update": boolean_field(
            "Live Update",
            False,
        ),
    },

    "telegram.conversation_session": {

        "chat_id": CHAT,

        "action": choice_field(
            "Session Action",
            [
                "get",
                "set",
                "merge",
                "delete",
                "exists",
            ],
            "get",
        ),

        "session_key": string_field(
            "Session Key",
            "default",
        ),

        "values": object_field(
            "Session Data"
        ),

        "ttl_seconds": integer_field(
            "Session Expiration (seconds)",
            86400,
        ),
    },
}


SPECS = {

    "telegram.execution_progress": (
        "Telegram Execution Progress",
        "chart-no-axes-column",
    ),

    "telegram.execution_notification": (
        "Telegram Execution Notification",
        "bell",
    ),

    "telegram.request_approval": (
        "Telegram Request Approval",
        "shield-check",
    ),

    "telegram.status_dashboard": (
        "Telegram Status Dashboard",
        "layout-dashboard",
    ),

    "telegram.conversation_session": (
        "Telegram Conversation Session",
        "message-square-text",
    ),
}


class TelegramExecutionNode(TelegramNodeBase):

    family = "telegram_execution"

    group = "Telegram"

    operations = {
        key: metadata(
            spec[0],
            spec[1],
            FIELDS[key],
        )
        for key, spec in SPECS.items()
    }

    parameter_fields = {
        key: {
            **fields,
            **COMMON,
        }
        for key, fields in FIELDS.items()
    }

    def execute_operation(
        self,
        operation,
        node,
        outputs,
        source,
        workdir,
    ):

        config = self.config(
            node,
            outputs,
        )

        if config.get("execution_mode", "once") != "once":
            raise ValueError(
                "Telegram execution nodes require once mode"
            )

        chat = chat_id(
            config.get("chat_id")
        )

        if operation == "telegram.conversation_session":

            return SessionManager.execute(
                node=node,
                chat_id=chat,
                action=config.get(
                    "action", "get"
                ),
                session_key=config.get(
                    "session_key", "default"
                ),
                values=config.get("values", {}),
                ttl_seconds=config.get(
                    "ttl_seconds", 86400
                ),
            )

        client = self.client(config)

        if operation == "telegram.execution_progress":

            return ProgressManager.subscribe(
                node,
                config,
                client,
                chat,
            )

        if operation == "telegram.execution_notification":

            with SessionLocal() as db:

                run = ProgressManager.owned_run(db)

                text = ProgressManager.render(
                    run,
                    config.get("title", ""),
                    config.get("message", ""),
                )

            result = client.call(
                "sendMessage",
                {
                    "chat_id": chat,
                    "text": text_value(text),
                    "disable_notification": bool(
                        config.get(
                            "disable_notification"
                        )
                    ),
                },
            )

            return self.response(
                "sendMessage",
                result,
            )

        if operation == "telegram.status_dashboard":

            run_id = int(
                config.get("run_id") or 0
            )

            if config.get("live_update"):

                if run_id:
                    raise ValueError(
                        "Live dashboard supports "
                        "the current run only"
                    )

                return ProgressManager.subscribe(
                    node,
                    config,
                    client,
                    chat,
                )

            with SessionLocal() as db:

                run = ProgressManager.owned_run(
                    db,
                    run_id or None,
                )

                snapshot = ProgressManager.snapshot(
                    run
                )

                text = ProgressManager.render(
                    run,
                    config.get(
                        "title",
                        "CLIPTORA Dashboard",
                    ),
                    config.get(
                        "template",
                        DEFAULT_TEMPLATE,
                    ),
                )

            result = client.call(
                "sendMessage",
                {
                    "chat_id": chat,
                    "text": text,
                },
            )

            return {
                **self.response(
                    "sendMessage",
                    result,
                ),
                "execution": snapshot,
            }

        if operation == "telegram.request_approval":

            return self._approval(
                node,
                config,
                client,
                chat,
            )

        raise ValueError(
            f"Unknown Telegram execution node: {operation}"
        )

    def _approval(
        self,
        node,
        config,
        client,
        chat,
    ):

        choices = [
            {
                "label": config.get(
                    "approve_label",
                    "Approve",
                ),
                "value": "approve",
                "row": 1,
            },
            {
                "label": config.get(
                    "reject_label",
                    "Reject",
                ),
                "value": "reject",
                "row": 1,
            },
        ]

        session = ConversationManager.open(
            chat,
            "callback",
            config.get("wait_seconds", 300),
            KeyboardBuilder.choices(choices),
        )

        message = None

        try:

            message = client.call(
                "sendMessage",
                {
                    "chat_id": chat,
                    "text": text_value(
                        config.get("message")
                    ),
                    "reply_markup": (
                        KeyboardBuilder.inline(
                            choices,
                            session,
                        )
                    ),
                },
            )

            reply = ConversationManager.wait(
                session,
                node.get("_cancelled_callback"),
                node.get("_progress_callback"),
            )

            if reply.get("cancelled"):
                raise ConversationCancelled(
                    "Approval cancelled"
                )

            approved = (
                reply.get("value") == "approve"
            )

            try:

                client.call(
                    "answerCallbackQuery",
                    {
                        "callback_query_id": reply[
                            "callback_query_id"
                        ],
                        "text": (
                            "Approved"
                            if approved
                            else "Rejected"
                        ),
                    },
                )

            except Exception:
                pass

            if (
                not approved
                and config.get("reject_policy") == "stop"
            ):

                raise ConversationError(
                    "Operation rejected by user"
                )

            return {
                "ok": True,
                "approved": approved,
                "decision": reply.get("value"),
                "chat_id": chat,
                "sender_id": reply.get("sender_id"),
                "message_id": reply.get("message_id"),
            }

        finally:

            ConversationManager.close(session)

            if isinstance(message, dict):

                try:

                    client.call(
                        "editMessageReplyMarkup",
                        {
                            "chat_id": chat,
                            "message_id": message[
                                "message_id"
                            ],
                            "reply_markup": {
                                "inline_keyboard": [],
                            },
                        },
                    )

                except Exception:
                    pass
