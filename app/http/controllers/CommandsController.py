"""Class-based HTTP controller for clip automation commands."""

from __future__ import annotations

from typing import Any

from fastapi import BackgroundTasks, Depends
from sqlalchemy.orm import Session

from app.core.Security import current_user
from app.http.controllers.Controller import Controller
from app.http.requests.CommandRequest import NewBinding, NewCommand, PatchBinding
from app.models import User
from app.services.CommandsService import CommandsService, command_db


class CommandsController(Controller):
    def __init__(self):
        self.service = CommandsService()

    def list_commands(self, db: Session = Depends(command_db), user: User = Depends(current_user)):
        return self.service.list_commands(db=db, user=user)

    def create_command(
        self,
        body: NewCommand,
        db: Session = Depends(command_db),
        user: User = Depends(current_user),
    ):
        return self.service.create_command(body=body, db=db, user=user)

    def delete_command(
        self,
        command_id: int,
        db: Session = Depends(command_db),
        user: User = Depends(current_user),
    ):
        return self.service.delete_command(command_id=command_id, db=db, user=user)

    def list_bindings(
        self,
        project_id: int,
        clip_id: str | None = None,
        db: Session = Depends(command_db),
        user: User = Depends(current_user),
    ):
        return self.service.list_bindings(project_id=project_id, clip_id=clip_id, db=db, user=user)

    def bind_command(
        self,
        body: NewBinding,
        db: Session = Depends(command_db),
        user: User = Depends(current_user),
    ):
        return self.service.bind_command(body=body, db=db, user=user)

    def change_binding(
        self,
        binding_id: int,
        body: PatchBinding,
        db: Session = Depends(command_db),
        user: User = Depends(current_user),
    ):
        return self.service.change_binding(binding_id=binding_id, body=body, db=db, user=user)

    def unbind_command(
        self,
        binding_id: int,
        db: Session = Depends(command_db),
        user: User = Depends(current_user),
    ):
        return self.service.unbind_command(binding_id=binding_id, db=db, user=user)

    def run_binding(
        self,
        binding_id: int,
        background: BackgroundTasks,
        db: Session = Depends(command_db),
        user: User = Depends(current_user),
    ):
        return self.service.run_binding(binding_id=binding_id, background=background, db=db, user=user)

    def dispatch_event(
        self,
        body: dict[str, Any],
        background: BackgroundTasks,
        db: Session = Depends(command_db),
        user: User = Depends(current_user),
    ):
        return self.service.dispatch_event(body=body, background=background, db=db, user=user)

    def list_runs(
        self,
        project_id: int,
        clip_id: str | None = None,
        db: Session = Depends(command_db),
        user: User = Depends(current_user),
    ):
        return self.service.list_runs(project_id=project_id, clip_id=clip_id, db=db, user=user)

    def get_run(
        self,
        run_id: int,
        db: Session = Depends(command_db),
        user: User = Depends(current_user),
    ):
        return self.service.get_run(run_id=run_id, db=db, user=user)
