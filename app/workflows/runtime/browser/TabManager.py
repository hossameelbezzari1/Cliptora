"""Provider-neutral browser tab selection helpers."""
from __future__ import annotations

from typing import Any


class TabManager:
    @staticmethod
    def pages(context: Any) -> list[Any]:
        pages = getattr(context, "pages", None)
        return list(pages) if pages is not None else []

    @classmethod
    def select(cls, context: Any, index: int) -> Any:
        pages = cls.pages(context)
        if not 0 <= index < len(pages):
            raise ValueError("Browser tab index is out of range")
        return pages[index]

    @classmethod
    def count(cls, context: Any) -> int:
        return len(cls.pages(context))
