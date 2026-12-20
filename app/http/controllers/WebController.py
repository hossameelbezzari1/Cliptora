"""Web page controller rendering React views directly from Python via Inertia.render().

Example:
    return Inertia.render(request, "editor/EditorPage", {
        "projectId": id,
    })
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from fastapi import Request
from fastapi.responses import Response

from app.core.Inertia import Inertia, always
from app.http.resources.UserResource import UserOut
from app.models import User


def _serialize_user(user: User | None) -> dict[str, Any] | None:
    if user is None:
        return None
    return UserOut.model_validate(user).model_dump(mode="json")


def _auth_props(user: User | None) -> dict[str, Any]:
    return {"auth": always({"user": _serialize_user(user)})}


def _login_redirect(request: Request) -> Response:
    path = request.url.path or "/dashboard"
    query = request.url.query
    target = f"{path}?{query}" if query else path
    if target in {"/", "/dashboard", "/login"}:
        return Inertia.redirect("/login")
    return Inertia.redirect(f"/login?from={quote(target, safe='/?=&')}")


class WebController:
    """Server-driven Inertia page handlers for CLIPTORA."""

    @staticmethod
    def home() -> Response:
        return Inertia.redirect("/dashboard")

    @staticmethod
    def login(request: Request, user: User | None) -> Response:
        if user is not None:
            return Inertia.redirect("/dashboard")
        return Inertia.render(
            request,
            "auth/LoginPage",
            _auth_props(None),
            title="Sign in — Cliptora",
        )

    @staticmethod
    def register(request: Request, user: User | None) -> Response:
        if user is not None:
            return Inertia.redirect("/dashboard")
        return Inertia.render(
            request,
            "auth/RegisterPage",
            _auth_props(None),
            title="Create account — Cliptora",
        )

    @staticmethod
    def forgot_password(request: Request, user: User | None) -> Response:
        return Inertia.render(
            request,
            "auth/ForgotPage",
            _auth_props(user),
            title="Forgot password — Cliptora",
        )

    @staticmethod
    def reset_password(request: Request, user: User | None) -> Response:
        return Inertia.render(
            request,
            "auth/ResetPage",
            _auth_props(user),
            title="Reset password — Cliptora",
        )

    @staticmethod
    def dashboard(request: Request, user: User | None) -> Response:
        if user is None:
            return _login_redirect(request)
        return Inertia.render(
            request,
            "HomePage",
            _auth_props(user),
            title="Dashboard — Cliptora",
        )

    @staticmethod
    def editor(request: Request, project_id: int, user: User | None) -> Response:
        if user is None:
            return _login_redirect(request)
        return Inertia.render(
            request,
            "editor/EditorPage",
            {
                **_auth_props(user),
                "projectId": project_id,
            },
            title="Editor — Cliptora",
        )

    @staticmethod
    def workflow(
        request: Request,
        workflow_id: str,
        user: User | None,
        *,
        project_id: int | None = None,
    ) -> Response:
        if user is None:
            return _login_redirect(request)
        props: dict[str, Any] = {
            **_auth_props(user),
            "workflowId": workflow_id,
        }
        if project_id is not None:
            props["projectId"] = project_id
        return Inertia.render(
            request,
            "workflows/index",
            props,
            title="Workflows — Cliptora",
        )

    @staticmethod
    def ai_studio(request: Request, project_id: int, user: User | None) -> Response:
        if user is None:
            return _login_redirect(request)
        return Inertia.render(
            request,
            "ai-studio/AIStudioPage",
            {
                **_auth_props(user),
                "projectId": project_id,
            },
            title="AI Studio — Cliptora",
        )

    @staticmethod
    def profile(request: Request, user: User | None) -> Response:
        if user is None:
            return _login_redirect(request)
        return Inertia.render(
            request,
            "profile/ProfilePage",
            _auth_props(user),
            title="Profile — Cliptora",
        )

    @staticmethod
    def settings(request: Request, user: User | None) -> Response:
        if user is None:
            return _login_redirect(request)
        return Inertia.render(
            request,
            "settings/SettingsPage",
            _auth_props(user),
            title="Settings — Cliptora",
        )

    @staticmethod
    def telegram_manager(request: Request, user: User | None) -> Response:
        if user is None:
            return _login_redirect(request)
        return Inertia.render(
            request,
            "settings/TelegramManagerPage",
            _auth_props(user),
            title="Telegram Manager — Cliptora",
        )
