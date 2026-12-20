"""Domain controller for the application dashboard."""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import Response

from app.http.controllers.Controller import Controller


class DashboardController(Controller):
    """Handles dashboard page rendering."""

    def index(self, request: Request) -> Response:
        return self.render(request, "HomePage", title="Dashboard")
