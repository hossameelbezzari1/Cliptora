"""Unified domain HTTP controller for user profile (Inertia view + API)."""

from __future__ import annotations

from fastapi import Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.Database import get_db
from app.core.Security import current_user
from app.http.controllers.Controller import Controller
from app.http.requests.UserRequest import ProfileIn
from app.models import User
from app.services.UsersService import UsersService


class UsersController(Controller):
    def __init__(self) -> None:
        self.service = UsersService()

    def show_profile(self, request: Request) -> Response:
        return self.render(request, "profile/ProfilePage", title="Profile")

    def update_profile(
        self,
        data: ProfileIn,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.update_profile(data=data, db=db, user=user)
