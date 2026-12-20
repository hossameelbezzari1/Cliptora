"""Class-based HTTP controller for project media assets."""

from __future__ import annotations

from fastapi import Depends, File, UploadFile
from sqlalchemy.orm import Session

from app.core.Database import get_db
from app.core.Security import current_user
from app.http.Dependencies import owned_project
from app.http.controllers.Controller import Controller
from app.models import Project, User
from app.services.MediaService import MediaService


class MediaController(Controller):
    def __init__(self):
        self.service = MediaService()

    def listing(self, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
        return self.service.listing(project=project, db=db)

    async def upload(
        self,
        file: UploadFile = File(...),
        project: Project = Depends(owned_project),
        db: Session = Depends(get_db),
    ):
        return await self.service.upload(file=file, project=project, db=db)

    async def upload_form_file(
        self,
        file: UploadFile = File(...),
        project: Project = Depends(owned_project),
        db: Session = Depends(get_db),
    ):
        return await self.service.upload_form_file(file, project, db)

    def download(
        self,
        media_id: int,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.download(media_id=media_id, db=db, user=user)

    def delete_media(
        self,
        media_id: int,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.delete_media(media_id=media_id, db=db, user=user)
