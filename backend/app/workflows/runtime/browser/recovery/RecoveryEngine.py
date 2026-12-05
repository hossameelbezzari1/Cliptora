"""Facade around browser recovery classification and page replacement."""
from __future__ import annotations

from .ProbabilisticRecovery import (
    ProbabilisticRecovery,
    classify_exception,
    find_replacement_page,
    page_is_alive,
)


class RecoveryEngine:
    policy = ProbabilisticRecovery

    @staticmethod
    def classify(error: BaseException) -> str:
        return classify_exception(error)

    @staticmethod
    def page_alive(page) -> bool:
        return page_is_alive(page)

    @staticmethod
    def replacement(context, expected_url: str):
        return find_replacement_page(context, expected_url)
