"""Class-based HTTP controller for Telegram Assistant management."""

from __future__ import annotations

from typing import Any

from fastapi import Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.Database import get_db
from app.core.Security import current_user
from app.http.controllers.Controller import Controller
from app.http.requests.TelegramAssistantRequest import (
    BotIdentityUpdate,
    BotProfileCreate,
    BotProfileUpdate,
    TelegramCommandPreview,
    TelegramCommandWrite,
    TelegramMenuWrite,
    TelegramPermissionWrite,
    TelegramTemplateWrite,
)
from app.models import User
from app.services.telegram.BotManager import BotManager


class TemplateRender(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)


class TelegramAssistantController(Controller):
    """Handles Telegram Assistant bots, commands, templates, menus, activity, and permissions."""

    def __init__(self) -> None:
        self.service = BotManager()

    def capabilities(self, user: User = Depends(current_user)):
        return {"commands": self.service.capability_catalog()}

    def bots(self, db: Session = Depends(get_db), user: User = Depends(current_user)):
        return self.service.list_bots(db, user.id)

    def create_bot(self, body: BotProfileCreate, db: Session = Depends(get_db), user: User = Depends(current_user)):
        return self.service.create_bot(db, user.id, body)

    def update_bot(
        self,
        bot_id: int,
        body: BotProfileUpdate,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.update_bot(db, user.id, bot_id, body)

    def test_bot(self, bot_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
        return self.service.test_bot(db, user.id, bot_id)

    def update_identity(
        self,
        bot_id: int,
        body: BotIdentityUpdate,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.update_identity(db, user.id, bot_id, body)

    def commands(self, bot_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
        return self.service.list_commands(db, user.id, bot_id)

    def import_defaults(self, bot_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
        return self.service.import_defaults(db, user.id, bot_id)

    def sync_commands(self, bot_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
        return self.service.sync_commands(db, user.id, bot_id)

    def create_command(
        self,
        bot_id: int,
        body: TelegramCommandWrite,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.save_command(db, user.id, bot_id, body)

    def update_command(
        self,
        bot_id: int,
        command_id: int,
        body: TelegramCommandWrite,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.save_command(db, user.id, bot_id, body, command_id)

    def preview_command(
        self,
        bot_id: int,
        command_id: int,
        body: TelegramCommandPreview,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.preview_command(db, user.id, bot_id, command_id, body.message)

    def delete_command(
        self,
        bot_id: int,
        command_id: int,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        self.service.delete_command(db, user.id, bot_id, command_id)
        return self.no_content()

    def templates(
        self,
        q: str = Query(default="", max_length=100),
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.list_templates(db, user.id, q)

    def create_template(
        self,
        body: TelegramTemplateWrite,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.save_template(db, user.id, body)

    def update_template(
        self,
        template_id: int,
        body: TelegramTemplateWrite,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.save_template(db, user.id, body, template_id)

    def duplicate_template(
        self,
        template_id: int,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.duplicate_template(db, user.id, template_id)

    def preview_template(
        self,
        template_id: int,
        body: TemplateRender,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.render_template(db, user.id, template_id, body.values)

    def delete_template(
        self,
        template_id: int,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        self.service.delete_template(db, user.id, template_id)
        return self.no_content()

    def menus(
        self,
        bot_id: int | None = None,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.list_menus(db, user.id, bot_id)

    def create_menu(
        self,
        body: TelegramMenuWrite,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.save_menu(db, user.id, body)

    def update_menu(
        self,
        menu_id: int,
        body: TelegramMenuWrite,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.save_menu(db, user.id, body, menu_id)

    def duplicate_menu(
        self,
        menu_id: int,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.duplicate_menu(db, user.id, menu_id)

    def preview_menu(
        self,
        menu_id: int,
        body: TemplateRender,
        page: int = Query(default=1, ge=1, le=1000),
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.preview_menu(db, user.id, menu_id, body.values, page)

    def delete_menu(
        self,
        menu_id: int,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        self.service.delete_menu(db, user.id, menu_id)
        return self.no_content()

    def activity(
        self,
        bot_id: int | None = None,
        limit: int = Query(default=100, ge=1, le=200),
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.activity(db, user.id, bot_id, limit)

    def permissions(
        self,
        bot_id: int,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.list_permissions(db, user.id, bot_id)

    def save_permission(
        self,
        bot_id: int,
        body: TelegramPermissionWrite,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.save_permission(db, user.id, bot_id, body)

    def delete_permission(
        self,
        bot_id: int,
        permission_id: int,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        self.service.delete_permission(db, user.id, bot_id, permission_id)
        return self.no_content()
