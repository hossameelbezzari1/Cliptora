"""Domain controller for application and integration settings views."""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import Response

from app.http.controllers.Controller import Controller


class SettingsController(Controller):
    """Handles settings and Telegram manager Inertia views."""

    def index(self, request: Request) -> Response:
        return self.render(request, "settings/SettingsPage", title="Settings")

    def telegram(self, request: Request) -> Response:
        return self.render(request, "settings/TelegramManagerPage", title="Telegram Manager")
