"""Unified domain HTTP controller for authentication (Inertia views + API)."""

from __future__ import annotations

from fastapi import BackgroundTasks, Cookie, Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.Database import get_db
from app.core.Security import CSRF_COOKIE, SESSION_COOKIE, current_user, valid_csrf
from app.http.controllers.Controller import Controller
from app.http.requests.AuthRequest import ForgotIn, LoginIn, RegisterIn, ResetIn
from app.models import User
from app.services.AuthService import AuthService


class AuthController(Controller):
    def __init__(self) -> None:
        self.service = AuthService()

    # ------------------------------------------------------------------
    # Web / Inertia Views
    # ------------------------------------------------------------------
    def show_login(self, request: Request) -> Response:
        return self.render(request, "auth/LoginPage", title="Sign in")

    def show_register(self, request: Request) -> Response:
        return self.render(request, "auth/RegisterPage", title="Create account")

    def show_forgot_password(self, request: Request) -> Response:
        return self.render(request, "auth/ForgotPage", title="Forgot password")

    def show_reset_password(self, request: Request) -> Response:
        return self.render(request, "auth/ResetPage", title="Reset password")

    # ------------------------------------------------------------------
    # API Actions
    # ------------------------------------------------------------------
    def csrf(self, response: Response, cookie: str | None = Cookie(default=None, alias=CSRF_COOKIE)):
        response.headers["Cache-Control"] = "no-store"
        if cookie and valid_csrf(cookie):
            return {"csrf_token": cookie}
        return self.service.csrf(response=response)

    def register(self, data: RegisterIn, response: Response, db: Session = Depends(get_db)):
        return self.service.register(data=data, response=response, db=db)

    def login(self, data: LoginIn, response: Response, db: Session = Depends(get_db)):
        return self.service.login(data=data, response=response, db=db)

    def me(self, user: User = Depends(current_user)):
        return self.service.me(user=user)

    def logout(
        self,
        response: Response,
        session: str | None = Cookie(default=None, alias=SESSION_COOKIE),
        db: Session = Depends(get_db),
    ):
        return self.service.logout(response=response, session=session, db=db)

    def forgot(self, data: ForgotIn, tasks: BackgroundTasks, db: Session = Depends(get_db)):
        return self.service.forgot(data=data, tasks=tasks, db=db)

    def reset(self, data: ResetIn, db: Session = Depends(get_db)):
        return self.service.reset(data=data, db=db)
