from __future__ import annotations

from app.services.telegram.ConversationManager import (
    ConversationManager,
    ConversationCancelled,
    ConversationError,
)

from app.services.telegram.KeyboardBuilder import (
    KeyboardBuilder,
)

from app.services.telegram.InputValidator import (
    InputValidator,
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
    choice_field,
    chat_id,
    text_value,
)


RESPONSE_TYPES = [
    "text",
    "integer",
    "number",
    "boolean",
    "url",
    "date",
    "json",
    "object",
    "array",
]


WAIT_FIELDS = {
    "wait_seconds": {
        "type": "integer",
        "title": "Wait Duration (seconds)",
        "default": 300,
        "minimum": 5,
        "maximum": 3600,
    },
    "output_variable": string_field(
        "Output Variable", "answer"
    ),
    "response_type": choice_field(
        "Response Type",
        RESPONSE_TYPES,
        "text",
    ),
    "max_attempts": {
        "type": "integer",
        "title": "Maximum Attempts",
        "default": 3,
        "minimum": 1,
        "maximum": 10,
    },
    "invalid_message": textarea_field(
        "Invalid Response Message",
        "Invalid response. Please try again.",
    ),
}


BUTTONS = {
    "type": "array",
    "title": "Buttons",
    "default": [
        {
            "label": "Yes",
            "value": "yes",
            "row": 1,
        },
        {
            "label": "No",
            "value": "no",
            "row": 1,
        },
    ],
    "items": {
        "type": "object",
        "properties": {
            "label": string_field("Label"),
            "value": string_field("Value"),
            "row": integer_field("Row", 1),
        },
    },
}


INPUT_FIELDS = {
    "type": "array",
    "title": "Dynamic Inputs",
    "default": [
        {
            "name": "title",
            "question": "Enter the movie title:",
            "type": "text",
            "required": True,
        },
        {
            "name": "url",
            "question": "Send the video source URL:",
            "type": "url",
            "required": True,
        },
    ],
    "items": {
        "type": "object",
        "properties": {
            "name": string_field(
                "Variable Name"
            ),
            "question": textarea_field(
                "Question"
            ),
            "type": choice_field(
                "Response Type",
                RESPONSE_TYPES,
                "text",
            ),
            "required": boolean_field(
                "Required", True
            ),
        },
    },
}


MENU_FIELDS = {
    "chat_id": CHAT,
    "message": textarea_field(
        "Message",
        "Choose an option:",
    ),
    "buttons": BUTTONS,
    "output_variable": string_field(
        "Output Variable",
        "selection",
    ),
    "wait_for_selection": boolean_field(
        "Wait for Selection", True
    ),
    "wait_seconds": WAIT_FIELDS["wait_seconds"],
    "remove_after_selection": boolean_field(
        "Remove Buttons After Selection", True
    ),
    "confirmation_message": string_field(
        "Confirmation Message",
        "Selection received.",
    ),
}


FIELDS = {
    "telegram.send_message": {
        "chat_id": CHAT,
        "message": textarea_field(
            "Message",
            "Workflow completed successfully.",
        ),
        "disable_notification": boolean_field(
            "Silent Notification", False
        ),
    },

    "telegram.ask_question": {
        "chat_id": CHAT,
        "question": textarea_field(
            "Question",
            "Enter your response:",
        ),
        **WAIT_FIELDS,
    },

    "telegram.wait_for_reply": {
        "chat_id": CHAT,
        **WAIT_FIELDS,
    },

    "telegram.collect_inputs": {
        "chat_id": CHAT,
        "welcome_message": textarea_field(
            "Welcome Message",
            "Let's configure your project.",
        ),
        "fields": INPUT_FIELDS,
        "wait_seconds": WAIT_FIELDS["wait_seconds"],
        "max_attempts": WAIT_FIELDS["max_attempts"],
        "invalid_message": WAIT_FIELDS[
            "invalid_message"
        ],
        "completion_message": textarea_field(
            "Completion Message",
            "All information received.",
        ),
    },

    "telegram.send_menu": {
        **MENU_FIELDS,
    },

    "telegram.inline_keyboard": {
        **MENU_FIELDS,
        "wait_for_selection": boolean_field(
            "Wait for Selection", False
        ),
    },

    "telegram.reply_keyboard": {
        "chat_id": CHAT,
        "message": textarea_field(
            "Message",
            "Choose an option:",
        ),
        "buttons": BUTTONS,
        "resize_keyboard": boolean_field(
            "Resize Keyboard", True
        ),
        "one_time_keyboard": boolean_field(
            "One Time Keyboard", False
        ),
        "remove_keyboard": boolean_field(
            "Remove Keyboard", False
        ),
    },

    "telegram.answer_callback": {
        "callback_query_id": string_field(
            "Callback Query ID"
        ),
        "message": string_field(
            "Notification Text",
            "Done",
        ),
        "show_alert": boolean_field(
            "Show Alert", False
        ),
    },
}


SPECS = {
    "telegram.send_message": (
        "Telegram Send Message",
        "send",
    ),
    "telegram.ask_question": (
        "Telegram Ask Question",
        "message-circle-question",
    ),
    "telegram.wait_for_reply": (
        "Telegram Wait for Reply",
        "hourglass",
    ),
    "telegram.collect_inputs": (
        "Telegram Collect Inputs",
        "clipboard-list",
    ),
    "telegram.send_menu": (
        "Telegram Send Menu",
        "list",
    ),
    "telegram.inline_keyboard": (
        "Telegram Inline Keyboard",
        "keyboard",
    ),
    "telegram.reply_keyboard": (
        "Telegram Reply Keyboard",
        "keyboard",
    ),
    "telegram.answer_callback": (
        "Telegram Answer Callback",
        "check-circle",
    ),
}


class TelegramInteractionsNode(TelegramNodeBase):

    family = "telegram_interactions"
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

    def _send(
        self,
        client,
        chat,
        message,
        markup=None,
    ):

        return client.call(
            "sendMessage",
            {
                "chat_id": chat,
                "text": text_value(message),
                "reply_markup": markup,
            },
        )

    def _ask(
        self,
        client,
        chat,
        config,
        node,
        question=None,
        session_key=None,
        retain_completed=False,
    ):

        attempts = int(
            config.get("max_attempts", 3)
        )

        if not 1 <= attempts <= 10:
            raise ValueError(
                "Invalid maximum attempts"
            )

        variable = InputValidator.name(
            config.get(
                "output_variable",
                "answer",
            )
        )

        kind = config.get(
            "response_type", "text"
        )

        for attempt in range(attempts):

            session = ConversationManager.open(
                chat,
                "text",
                config.get("wait_seconds", 300),
                session_key=str(session_key or node.get("id") or ""),
            )

            try:

                if question and not ConversationManager.has_response(session):

                    self._send(
                        client,
                        chat,
                        question,
                        KeyboardBuilder.force_reply(),
                    )

                try:
                    reply = ConversationManager.wait(
                        session,
                        node.get("_cancelled_callback"),
                        node.get("_progress_callback"),
                    )
                except ConversationError:
                    if retain_completed:
                        ConversationManager.close_run_sessions(
                            f"{node.get('id') or 'collect'}:"
                        )
                    raise

                if reply.get("cancelled"):
                    if retain_completed:
                        ConversationManager.close_run_sessions(
                            f"{node.get('id') or 'collect'}:"
                        )
                    raise ConversationCancelled(
                        "User cancelled conversation"
                    )

                raw = reply.get("text", "")

                if raw.casefold() == "skip":

                    if config.get(
                        "required", True
                    ) is False:

                        return {
                            **reply,
                            "value": None,
                            "variable": variable,
                            "values": {
                                variable: None,
                            },
                        }

                try:

                    value = InputValidator.validate(
                        raw, kind
                    )

                except (
                    ValueError,
                    TypeError,
                    OverflowError,
                ):

                    if attempt + 1 >= attempts:
                        if retain_completed:
                            ConversationManager.close_run_sessions(
                                f"{node.get('id') or 'collect'}:"
                            )
                        raise ConversationError(
                            "Maximum response attempts reached"
                        ) from None
                    ConversationManager.discard(session)

                else:

                    return {
                        **reply,
                        "value": value,
                        "variable": variable,
                        "values": {
                            variable: value,
                        },
                    }

            finally:

                if not retain_completed:
                    ConversationManager.close(session)

            question = config.get(
                "invalid_message",
                "Invalid response. Please try again.",
            )

    def _menu(
        self,
        client,
        chat,
        config,
        node,
        operation,
    ):

        items = config.get("buttons") or []

        wait = config.get(
            "wait_for_selection",
            operation == "telegram.send_menu",
        )

        message = config.get(
            "message",
            "Choose an option:",
        )

        if not wait:

            result = self._send(
                client,
                chat,
                message,
                KeyboardBuilder.inline(items),
            )

            return self.response(
                "sendMessage",
                result,
            )

        variable = InputValidator.name(
            config.get(
                "output_variable",
                "selection",
            )
        )

        session = ConversationManager.open(
            chat,
            "callback",
            config.get("wait_seconds", 300),
            KeyboardBuilder.choices(items),
            session_key=str(node.get("id") or ""),
        )

        sent = None

        try:

            if not ConversationManager.has_response(session):
                sent = self._send(
                    client,
                    chat,
                    message,
                    KeyboardBuilder.inline(
                        items,
                        session,
                    ),
                )

            reply = ConversationManager.wait(
                session,
                node.get("_cancelled_callback"),
                node.get("_progress_callback"),
            )

            if reply.get("cancelled"):
                raise ConversationCancelled(
                    "User cancelled conversation"
                )

            try:

                client.call(
                    "answerCallbackQuery",
                    {
                        "callback_query_id": reply[
                            "callback_query_id"
                        ],
                        "text": str(
                            config.get(
                                "confirmation_message",
                                "Selection received.",
                            )
                        )[:200],
                    },
                )

            except Exception:
                # A callback can expire even though
                # its selected value was received.
                pass

            return {
                **reply,
                "variable": variable,
                "values": {
                    variable: reply["value"],
                },
            }

        finally:

            ConversationManager.close(session)

            if (
                isinstance(sent, dict)
                and sent.get("message_id")
                and config.get(
                    "remove_after_selection", True
                )
            ):

                try:

                    client.call(
                        "editMessageReplyMarkup",
                        {
                            "chat_id": chat,
                            "message_id": sent[
                                "message_id"
                            ],
                            "reply_markup": {
                                "inline_keyboard": [],
                            },
                        },
                    )

                except Exception:
                    pass

    def execute_operation(
        self,
        operation,
        node,
        outputs,
        source,
        workdir,
    ):

        config = self.config(node, outputs)
        client = self.client(config)

        if config.get(
            "execution_mode", "once"
        ) != "once":

            raise ValueError(
                "Interactive nodes require execution mode once"
            )

        if operation == "telegram.answer_callback":

            callback_id = str(
                config.get(
                    "callback_query_id", ""
                )
            ).strip()

            if not callback_id:
                raise ValueError(
                    "Callback Query ID is required"
                )

            result = client.call(
                "answerCallbackQuery",
                {
                    "callback_query_id": callback_id,
                    "text": str(
                        config.get("message") or ""
                    )[:200],
                    "show_alert": bool(
                        config.get("show_alert")
                    ),
                },
            )

            return self.response(
                "answerCallbackQuery",
                result,
            )

        chat = chat_id(
            config.get("chat_id")
        )

        if operation == "telegram.send_message":
            result = client.call(
                "sendMessage",
                {
                    "chat_id": chat,
                    "text": text_value(config.get("message")),
                    "disable_notification": bool(
                        config.get("disable_notification", False)
                    ),
                },
            )
            return self.response("sendMessage", result)

        if operation in (
            "telegram.ask_question",
            "telegram.wait_for_reply",
        ):

            question = (
                config.get("question")
                if operation == "telegram.ask_question"
                else None
            )

            return self._ask(
                client,
                chat,
                config,
                node,
                question,
            )

        if operation in (
            "telegram.send_menu",
            "telegram.inline_keyboard",
        ):

            return self._menu(
                client,
                chat,
                config,
                node,
                operation,
            )

        if operation == "telegram.reply_keyboard":

            markup = (
                KeyboardBuilder.remove()
                if config.get("remove_keyboard")
                else KeyboardBuilder.reply(
                    config.get("buttons") or [],
                    config.get(
                        "resize_keyboard", True
                    ),
                    config.get(
                        "one_time_keyboard", False
                    ),
                )
            )

            result = self._send(
                client,
                chat,
                config.get("message"),
                markup,
            )

            return self.response(
                "sendMessage",
                result,
            )

        if operation == "telegram.collect_inputs":

            fields = config.get("fields") or []

            if (
                not isinstance(fields, list)
                or not 1 <= len(fields) <= 50
            ):
                raise ValueError(
                    "Configure between 1 and 50 fields"
                )

            names = set()

            for field in fields:

                if not isinstance(field, dict):
                    raise ValueError("Invalid input field")

                name = InputValidator.name(
                    field.get("name")
                )

                if name in names:
                    raise ValueError(
                        f"Duplicate variable: {name}"
                    )

                names.add(name)

                text_value(field.get("question"))

                if field.get(
                    "type", "text"
                ) not in RESPONSE_TYPES:
                    raise ValueError(
                        "Unsupported input field type"
                    )

            values = {}

            welcome = config.get(
                "welcome_message"
            )

            first_name = InputValidator.name(fields[0].get("name"))
            first_session_key = f"{node.get('id') or 'collect'}:{first_name}"
            if welcome and not ConversationManager.run_session_exists(first_session_key):
                self._send(
                    client, chat, welcome
                )

            for index, field in enumerate(fields):

                name = InputValidator.name(
                    field.get("name")
                )

                question = (
                    f"Step {index + 1}/{len(fields)}"
                    f"\n\n{field['question']}"
                )

                if not field.get("required", True):
                    question += "\n\nType skip to skip."

                reply = self._ask(
                    client,
                    chat,
                    {
                        **config,
                        "output_variable": name,
                        "response_type": field.get(
                            "type", "text"
                        ),
                        "required": field.get(
                            "required", True
                        ),
                    },
                    node,
                    question,
                    session_key=f"{node.get('id') or 'collect'}:{name}",
                    retain_completed=True,
                )

                values[name] = reply["value"]

            completion = config.get(
                "completion_message"
            )

            if completion:
                self._send(
                    client,
                    chat,
                    completion,
                )

            ConversationManager.close_run_sessions(
                f"{node.get('id') or 'collect'}:"
            )

            return {
                "ok": True,
                "chat_id": chat,
                "values": values,
                "fields_completed": len(values),
            }

        raise ValueError(
            f"Unknown Telegram interaction: {operation}"
        )
