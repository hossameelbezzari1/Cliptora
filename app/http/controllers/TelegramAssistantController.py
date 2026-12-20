from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.Database import get_db
from app.core.Security import current_user
from app.http.requests.TelegramAssistantRequest import (
    BotIdentityUpdate,
    BotProfileCreate,
    BotProfileUpdate,
    TelegramCommandWrite,
    TelegramCommandPreview,
    TelegramPermissionWrite,
    TelegramTemplateWrite,
    TelegramMenuWrite,
)
from app.models import User
from app.services.telegram.BotManager import BotManager


class TemplateRender(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)


router = APIRouter(prefix="/telegram-assistant", tags=["Telegram Assistant"])
service = BotManager()


@router.get("/capabilities")
def capabilities(user: User = Depends(current_user)):
    return {"commands": service.capability_catalog()}


@router.get("/bots")
def bots(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.list_bots(db, user.id)


@router.post("/bots", status_code=201)
def create_bot(body: BotProfileCreate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.create_bot(db, user.id, body)


@router.patch("/bots/{bot_id}")
def update_bot(bot_id: int, body: BotProfileUpdate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.update_bot(db, user.id, bot_id, body)


@router.post("/bots/{bot_id}/test")
def test_bot(bot_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.test_bot(db, user.id, bot_id)


@router.patch("/bots/{bot_id}/identity")
def update_identity(bot_id: int, body: BotIdentityUpdate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.update_identity(db, user.id, bot_id, body)


@router.get("/bots/{bot_id}/commands")
def commands(bot_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.list_commands(db, user.id, bot_id)


@router.post("/bots/{bot_id}/commands/defaults", status_code=201)
def import_defaults(bot_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.import_defaults(db, user.id, bot_id)


@router.post("/bots/{bot_id}/commands/sync")
def sync_commands(bot_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.sync_commands(db, user.id, bot_id)


@router.post("/bots/{bot_id}/commands", status_code=201)
def create_command(bot_id: int, body: TelegramCommandWrite, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.save_command(db, user.id, bot_id, body)


@router.put("/bots/{bot_id}/commands/{command_id}")
def update_command(bot_id: int, command_id: int, body: TelegramCommandWrite,
                   db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.save_command(db, user.id, bot_id, body, command_id)


@router.post("/bots/{bot_id}/commands/{command_id}/preview")
def preview_command(bot_id: int, command_id: int, body: TelegramCommandPreview,
                    db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.preview_command(db, user.id, bot_id, command_id, body.message)


@router.delete("/bots/{bot_id}/commands/{command_id}", status_code=204)
def delete_command(bot_id: int, command_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    service.delete_command(db, user.id, bot_id, command_id)
    return Response(status_code=204)


@router.get("/templates")
def templates(q: str = Query(default="", max_length=100), db: Session = Depends(get_db),
              user: User = Depends(current_user)):
    return service.list_templates(db, user.id, q)


@router.post("/templates", status_code=201)
def create_template(body: TelegramTemplateWrite, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.save_template(db, user.id, body)


@router.put("/templates/{template_id}")
def update_template(template_id: int, body: TelegramTemplateWrite, db: Session = Depends(get_db),
                    user: User = Depends(current_user)):
    return service.save_template(db, user.id, body, template_id)


@router.post("/templates/{template_id}/duplicate", status_code=201)
def duplicate_template(template_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.duplicate_template(db, user.id, template_id)


@router.post("/templates/{template_id}/preview")
def preview_template(template_id: int, body: TemplateRender, db: Session = Depends(get_db),
                     user: User = Depends(current_user)):
    return service.render_template(db, user.id, template_id, body.values)


@router.delete("/templates/{template_id}", status_code=204)
def delete_template(template_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    service.delete_template(db, user.id, template_id)
    return Response(status_code=204)


@router.get("/menus")
def menus(bot_id: int | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.list_menus(db, user.id, bot_id)


@router.post("/menus", status_code=201)
def create_menu(body: TelegramMenuWrite, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.save_menu(db, user.id, body)


@router.put("/menus/{menu_id}")
def update_menu(menu_id: int, body: TelegramMenuWrite, db: Session = Depends(get_db),
                user: User = Depends(current_user)):
    return service.save_menu(db, user.id, body, menu_id)


@router.post("/menus/{menu_id}/duplicate", status_code=201)
def duplicate_menu(menu_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.duplicate_menu(db, user.id, menu_id)


@router.post("/menus/{menu_id}/preview")
def preview_menu(menu_id: int, body: TemplateRender, page: int = Query(default=1, ge=1, le=1000),
                 db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.preview_menu(db, user.id, menu_id, body.values, page)


@router.delete("/menus/{menu_id}", status_code=204)
def delete_menu(menu_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    service.delete_menu(db, user.id, menu_id)
    return Response(status_code=204)


@router.get("/activity")
def activity(bot_id: int | None = None, limit: int = Query(default=100, ge=1, le=200),
             db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.activity(db, user.id, bot_id, limit)


@router.get("/bots/{bot_id}/permissions")
def permissions(bot_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return service.list_permissions(db, user.id, bot_id)


@router.put("/bots/{bot_id}/permissions")
def save_permission(bot_id: int, body: TelegramPermissionWrite, db: Session = Depends(get_db),
                    user: User = Depends(current_user)):
    return service.save_permission(db, user.id, bot_id, body)


@router.delete("/bots/{bot_id}/permissions/{permission_id}", status_code=204)
def delete_permission(bot_id: int, permission_id: int, db: Session = Depends(get_db),
                      user: User = Depends(current_user)):
    service.delete_permission(db, user.id, bot_id, permission_id)
    return Response(status_code=204)
