"""Laravel-style Web routes using strict OOP controller Actions and typed middleware.

Every page route is declared here in Python (single source of truth) and binds
directly to cohesive domain controllers (`AuthController`, `DashboardController`,
`ProjectsController`, `WorkflowController`, `UsersController`, `SettingsController`).
Static public asset serving lives in `app/http/StaticAssets.py`.
"""

from __future__ import annotations

from app.http import controllers
from app.http.ResponseNegotiation import ResponseFormat
from app.http.Route import Action
from app.http.StaticAssets import serve_public_asset_or_fallback
from app.http.controllers.AuthController import AuthController
from app.http.controllers.DashboardController import DashboardController
from app.http.controllers.ProjectsController import ProjectsController
from app.http.controllers.SettingsController import SettingsController
from app.http.controllers.UsersController import UsersController
from app.http.controllers.WorkflowController import WorkflowController
from app.http.middleware import (
    Authenticate,
    RedirectIfAuthenticated,
    WebMiddlewareGroup,
)
from app.http.routing.RouteRegistry import RouteRegistrar


def register(route: RouteRegistrar) -> None:
    """Register all web / Inertia routes and the guarded public-asset fallback."""
    with (
        route
        .namespace(controllers)
        .middleware(WebMiddlewareGroup)
        .response_format(ResponseFormat.INERTIA)
        .include_in_schema(False)
        .group()
    ) as web:
        web.redirect("/", "/dashboard").name("home")

        # Guest-only auth views
        with web.middleware(RedirectIfAuthenticated).group() as guest:
            guest.get("/login", Action(AuthController, AuthController.show_login)).name("login")
            guest.get("/register", Action(AuthController, AuthController.show_register)).name("register")

        # Password recovery views (accessible to guests and authenticated users)
        web.get("/forgot-password", Action(AuthController, AuthController.show_forgot_password)).name(
            "password.forgot"
        )
        web.get("/reset-password", Action(AuthController, AuthController.show_reset_password)).name(
            "password.reset"
        )

        # Authenticated web views
        with web.middleware(Authenticate).group() as protected:
            protected.get("/dashboard", Action(DashboardController, DashboardController.index)).name("dashboard")
            protected.get("/projects/{id}/editor", Action(ProjectsController, ProjectsController.editor)).where_number(
                "id"
            ).name("projects.editor")
            protected.get(
                "/projects/{id}/ai-studio", Action(ProjectsController, ProjectsController.ai_studio)
            ).where_number("id").name("projects.ai-studio")
            protected.get("/workflows/{workflowId}", Action(WorkflowController, WorkflowController.show_page)).name(
                "workflows.show"
            )
            protected.get(
                "/projects/{id}/workflows/{workflowId}",
                Action(WorkflowController, WorkflowController.show_project_page),
            ).where_number("id").name("projects.workflows.show")
            protected.get("/profile", Action(UsersController, UsersController.show_profile)).name("profile")
            protected.get("/settings", Action(SettingsController, SettingsController.index)).name("settings")
            protected.get("/settings/telegram", Action(SettingsController, SettingsController.telegram)).name(
                "settings.telegram"
            )

        web.fallback(serve_public_asset_or_fallback).name("web.fallback")
