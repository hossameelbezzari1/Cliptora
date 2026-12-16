from __future__ import annotations

import math
import re
from datetime import date
from typing import Any

from app.workflows.engine.Node import Node


FORM_TYPE = "core.form_trigger"

FIELD_TYPES = {
    "text",
    "textarea",
    "number",
    "email",
    "url",
    "date",
    "select",
    "checkbox",
    "video",
    "image",
}


def validate_submission(
    fields: list,
    values: dict,
) -> dict[str, Any]:

    if not isinstance(fields, list):
        raise ValueError("Form fields must be an array.")

    if not isinstance(values, dict):
        raise ValueError("Form values must be an object.")

    if len(fields) > 100:
        raise ValueError("Maximum 100 form fields.")

    result = {}
    names = set()

    for field in fields:

        if not isinstance(field, dict):
            raise ValueError("Invalid form field.")

        name = str(field.get("name") or "").strip()
        label = str(field.get("label") or name)
        kind = str(field.get("type") or "text")

        if not re.fullmatch(
            r"[A-Za-z][A-Za-z0-9_]{0,63}",
            name,
        ):
            raise ValueError(
                f"Invalid field name: {name}"
            )

        if name in names:
            raise ValueError(
                f"Duplicate field: {name}"
            )

        names.add(name)

        if kind not in FIELD_TYPES:
            raise ValueError(
                f"Unsupported field type: {kind}"
            )

        value = values.get(
            name,
            field.get("default"),
        )

        required = field.get("required") is True

        missing = (
            value is None
            or (
                isinstance(value, str)
                and not value.strip()
            )
        )

        if missing:

            if required:
                raise ValueError(
                    f"{label} is required."
                )

            result[name] = None
            continue

        if kind == "number":

            if isinstance(value, bool):
                raise ValueError(
                    f"{label} must be a number."
                )

            try:
                value = float(value)
            except (ValueError, TypeError, OverflowError):
                raise ValueError(
                    f"{label} must be a number."
                ) from None

            if not math.isfinite(value):
                raise ValueError(
                    f"{label} must be finite."
                )

            if value.is_integer():
                value = int(value)

        elif kind == "checkbox":

            if not isinstance(value, bool):
                raise ValueError(
                    f"{label} must be boolean."
                )

            if required and not value:
                raise ValueError(
                    f"{label} must be checked."
                )

        elif kind in {"video", "image"}:

            if not isinstance(value, dict):
                raise ValueError(
                    f"{label} must be uploaded before submission."
                )

            allowed_keys = {
                "media_id", "name", "kind", "mime", "size_bytes"
            }

            if set(value) - allowed_keys:
                raise ValueError(
                    f"{label} contains unsupported upload metadata."
                )

            if (
                type(value.get("media_id")) is not int
                or value["media_id"] < 1
                or value.get("kind") != kind
                or not isinstance(value.get("name"), str)
                or not isinstance(value.get("mime"), str)
                or type(value.get("size_bytes")) is not int
                or value["size_bytes"] < 1
            ):
                raise ValueError(
                    f"{label} upload metadata is invalid."
                )

            value = {
                key: value[key]
                for key in allowed_keys
                if key in value
            }

        else:

            if not isinstance(value, str):
                raise ValueError(
                    f"{label} must be text."
                )

            value = value.strip()

            if len(value) > 20000:
                raise ValueError(
                    f"{label} is too long."
                )

            if kind == "email":
                if not re.fullmatch(
                    r"[^@\s]+@[^@\s]+\.[^@\s]+",
                    value,
                ):
                    raise ValueError(
                        f"{label}: invalid email."
                    )

            elif kind == "url":

                from urllib.parse import urlsplit

                parsed = urlsplit(value)

                if (
                    parsed.scheme not in {"http", "https"}
                    or not parsed.hostname
                    or parsed.username is not None
                    or parsed.password is not None
                ):
                    raise ValueError(
                        f"{label}: invalid URL."
                    )

            elif kind == "date":

                try:
                    value = date.fromisoformat(
                        value
                    ).isoformat()
                except ValueError:
                    raise ValueError(
                        f"{label}: invalid date."
                    ) from None

            elif kind == "select":

                options = field.get("options", [])

                if not isinstance(options, list):
                    raise ValueError(
                        f"{label}: invalid options."
                    )

                allowed = [
                    item.get("value")
                    if isinstance(item, dict)
                    else item
                    for item in options
                ]

                if value not in allowed:
                    raise ValueError(
                        f"{label}: invalid selection."
                    )

        result[name] = value

    unknown = set(values) - names

    if unknown:
        raise ValueError(
            "Unknown form fields: "
            + ", ".join(sorted(unknown))
        )

    return result


class FormTriggerNode(Node):

    family = "form_trigger"

    group = "Triggers"

    icon = "lucide:clipboard-list"

    operations = {

        FORM_TYPE: {

            "label": "Form Trigger",

            "icon": "lucide:clipboard-list",

            "settings": {

                "form_title": "New Form",

                "form_description": "",

                "submit_label": "Submit",

                "success_message": (
                    "Form submitted successfully."
                ),

                "enabled": True,

                "or_trigger": False,

                "fields": [
                    {
                        "name": "title",
                        "label": "Title",
                        "type": "text",
                        "required": True,
                        "placeholder": "Enter title",
                        "default": "",
                    }
                ],

                "test_mode": False,

                "test_values": {},
            },

            "input_types": [],

            "output_types": ["json"],

            "output_contract": {
                "type": "object",
                "properties": {
                    "trigger": {
                        "type": "string",
                    },
                    "submitted": {
                        "type": "boolean",
                    },
                    "test": {
                        "type": "boolean",
                    },
                    "data": {
                        "type": "object",
                    },
                },
                "required": [
                    "trigger",
                    "submitted",
                    "test",
                    "data",
                ],
            },
        }
    }

    parameter_fields = {
        FORM_TYPE: {
            "form_title": {
                "type": "string",
                "title": "Form Title",
                "allow_expression": False,
            },
            "form_description": {
                "type": "string",
                "title": "Description",
                "widget": "textarea",
                "allow_expression": False,
            },
            "submit_label": {
                "type": "string",
                "title": "Submit Button",
                "allow_expression": False,
            },
            "success_message": {
                "type": "string",
                "title": "Success Message",
                "widget": "textarea",
                "allow_expression": False,
            },
            "enabled": {
                "type": "boolean",
                "title": "Enabled",
                "default": True,
                "allow_expression": False,
            },
            "or_trigger": {
                "type": "boolean",
                "title": "Independent OR Trigger",
                "default": False,
                "allow_expression": False,
            },
            "fields": {
                "type": "array",
                "title": "Form Fields",
                "allow_expression": False,
                "item_title": "label",
                "item_subtitle": "name",
                "add_label": "Add Form Field",
                "sortable": True,
                "duplicable": False,
                "collapsible": True,
                "maxItems": 100,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "name": {
                            "type": "string",
                            "title": "Field Name",
                            "description": "Unique workflow field identifier.",
                            "default": "field",
                        },
                        "label": {
                            "type": "string",
                            "title": "Label",
                            "default": "New Field",
                        },
                        "type": {
                            "type": "string",
                            "title": "Field Type",
                            "enum": sorted(FIELD_TYPES),
                            "default": "text",
                        },
                        "required": {
                            "type": "boolean",
                            "default": False,
                        },
                        "placeholder": {
                            "type": "string",
                            "visible_if": {
                                "type": [
                                    "text",
                                    "textarea",
                                    "number",
                                    "email",
                                    "url",
                                ]
                            },
                        },
                        "options": {
                            "type": "array",
                            "visible_if": {
                                "type": "select"
                            },
                            "items": {
                                "type": "string"
                            },
                            "add_label": "Add Option",
                            "sortable": True,
                        },
                        "default": {
                            "title": "Default Value",
                            "type": "string",
                            "dynamic_schema": {
                                "depends_on": "type",
                                "cases": {
                                    "text": {
                                        "type": "string"
                                    },
                                    "textarea": {
                                        "type": "string",
                                        "widget": "textarea",
                                    },
                                    "number": {
                                        "type": "number"
                                    },
                                    "email": {
                                        "type": "string",
                                        "format": "email",
                                    },
                                    "url": {
                                        "type": "string",
                                        "format": "url",
                                    },
                                    "date": {
                                        "type": "string",
                                        "format": "date",
                                    },
                                    "checkbox": {
                                        "type": "boolean"
                                    },
                                    "video": {
                                        "type": "object"
                                    },
                                    "image": {
                                        "type": "object"
                                    },
                                    "select": {
                                        "type": "string",
                                        "options_from": "options",
                                    },
                                },
                            },
                        },
                    },
                },
            },
            "test_mode": {
                "type": "boolean",
                "title": "Test Mode",
                "default": False,
                "group": "Testing",
                "allow_expression": False,
            },
            "test_values": {
                "type": "object",
                "title": "Test Values",
                "group": "Testing",
                "allow_expression": False,
                "visible_if": {
                    "test_mode": True
                },
            },
        }
    }

    def execute_operation(
        self,
        operation,
        node,
        outputs,
        source,
        workdir,
    ):

        if operation != FORM_TYPE:
            raise ValueError(
                f"Unsupported operation: {operation}"
            )

        if node.get("depends_on"):
            raise ValueError(
                "Form Trigger cannot have incoming dependencies."
            )

        settings = node.get("settings") or {}

        if settings.get("enabled") is False:
            raise ValueError(
                "Form Trigger is disabled."
            )

        fields = settings.get("fields", [])

        event = settings.get("__cliptora_form_submission")

        if isinstance(event, dict):
            values = event.get("values")
            is_test = False

        elif settings.get("test_mode") is True:
            values = settings.get("test_values", {})
            is_test = True

        elif settings.get("or_trigger") is True:
            return {
                "trigger": "form", "submitted": False,
                "test": False, "data": {}, "inactive": True,
            }

        else:
            raise ValueError(
                "Form submission required. "
                "Start a new execution and complete the form."
            )

        data = validate_submission(fields, values)

        return {
            "trigger": "form",
            "submitted": True,
            "test": is_test,
            "data": data,
        }
