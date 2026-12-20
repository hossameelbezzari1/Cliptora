"""Class-based HTTP controller for project timelines."""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.Database import get_db
from app.http.Dependencies import owned_project
from app.http.controllers.Controller import Controller
from app.http.requests.TimelineRequest import TimelineIn
from app.models import Project
from app.services.TimelineService import TimelineService


class TimelineController(Controller):
    def __init__(self):
        self.service = TimelineService()

    def get(self, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
        return self.service.get(project=project, db=db)

    def put(
        self,
        data: TimelineIn,
        project: Project = Depends(owned_project),
        db: Session = Depends(get_db),
    ):
        return self.service.put(data=data, project=project, db=db)
