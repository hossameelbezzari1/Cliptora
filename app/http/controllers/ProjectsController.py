"""Unified domain HTTP controller for projects (Inertia views + API)."""

from __future__ import annotations

from fastapi import Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.Database import get_db
from app.core.Security import current_user
from app.http.Dependencies import owned_project
from app.http.controllers.Controller import Controller
from app.http.requests.ProjectRequest import ProjectIn
from app.models import Project, User
from app.services.ProjectsService import ProjectsService


class ProjectsController(Controller):
    def __init__(self) -> None:
        self.service = ProjectsService()

    # ------------------------------------------------------------------
    # Web / Inertia Views
    # ------------------------------------------------------------------
    def editor(self, id: int, request: Request) -> Response:
        return self.render(request, "editor/EditorPage", {"projectId": id}, title="Editor")

    def ai_studio(self, id: int, request: Request) -> Response:
        return self.render(request, "ai-studio/AIStudioPage", {"projectId": id}, title="AI Studio")

    # ------------------------------------------------------------------
    # API Actions
    # ------------------------------------------------------------------
    def listing(self, db: Session = Depends(get_db), user: User = Depends(current_user)):
        return self.service.listing(db=db, user=user)

    def create(self, data: ProjectIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
        return self.service.create(data=data, db=db, user=user)

    def get(self, project: Project = Depends(owned_project)):
        return self.service.get(project=project)

    def update(
        self,
        data: ProjectIn,
        project: Project = Depends(owned_project),
        db: Session = Depends(get_db),
    ):
        return self.service.update(data=data, project=project, db=db)

    def remove(self, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
        return self.service.remove(project=project, db=db)

    def duplicate(self, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
        return self.service.duplicate(project=project, db=db)
