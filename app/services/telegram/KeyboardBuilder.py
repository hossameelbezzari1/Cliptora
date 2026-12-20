from __future__ import annotations


class KeyboardBuilder:

    @staticmethod
    def normalize(items):

        if not isinstance(items, list):
            raise ValueError(
                "Buttons must be an array"
            )

        if not 1 <= len(items) <= 100:
            raise ValueError(
                "Configure between 1 and 100 buttons"
            )

        result = []

        for item in items:

            if not isinstance(item, dict):
                raise ValueError("Invalid button")

            label = str(
                item.get("label") or ""
            ).strip()

            if not 1 <= len(label) <= 64:
                raise ValueError("Invalid button label")

            value = item.get("value", label)

            if value is None or value == "":
                value = label

            if not isinstance(
                value, (str, int, float, bool)
            ):
                raise ValueError("Invalid button value")

            row = int(item.get("row", 1))

            if not 1 <= row <= 20:
                raise ValueError(
                    "Button row must be between 1 and 20"
                )

            result.append({
                "label": label,
                "value": value,
                "row": row,
            })

        return result

    @classmethod
    def inline(cls, items, session_id=None):

        items = cls.normalize(items)

        rows = {}

        for index, item in enumerate(items):

            data = (
                f"ct:{session_id}:{index}"
                if session_id
                else str(item["value"])
            )

            if not 1 <= len(data.encode("utf-8")) <= 64:
                raise ValueError(
                    "Callback data must contain 1 to 64 bytes"
                )

            button = {
                "text": item["label"],
                "callback_data": data,
            }

            rows.setdefault(
                item["row"], []
            ).append(button)

        if any(len(row) > 8 for row in rows.values()):
            raise ValueError(
                "Maximum 8 buttons per row"
            )

        return {
            "inline_keyboard": [
                rows[key] for key in sorted(rows)
            ]
        }

    @classmethod
    def choices(cls, items):

        return {
            str(index): {
                "label": item["label"],
                "value": item["value"],
            }
            for index, item in enumerate(
                cls.normalize(items)
            )
        }

    @classmethod
    def reply(
        cls,
        items,
        resize=True,
        one_time=False,
    ):

        rows = {}

        for item in cls.normalize(items):

            rows.setdefault(
                item["row"], []
            ).append({
                "text": item["label"],
            })

        if any(len(row) > 8 for row in rows.values()):
            raise ValueError(
                "Maximum 8 buttons per row"
            )

        return {
            "keyboard": [
                rows[key] for key in sorted(rows)
            ],
            "resize_keyboard": bool(resize),
            "one_time_keyboard": bool(one_time),
        }

    @staticmethod
    def force_reply():

        return {
            "force_reply": True,
            "selective": True,
        }

    @staticmethod
    def remove():

        return {
            "remove_keyboard": True,
        }