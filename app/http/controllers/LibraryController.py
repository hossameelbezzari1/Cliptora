"""Class-based HTTP controller for personal library items."""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.LibrarySchema import get_library_db
from app.core.Security import current_user
from app.http.controllers.Controller import Controller
from app.http.requests.LibraryRequest import ItemIn, ItemPatch, Kind
from app.models import User
from app.services.LibraryService import LibraryService


class LibraryController(Controller):
    def __init__(self):
        self.service = LibraryService()

    def listing(
        self,
        kind: Kind | None = None,
        user: User = Depends(current_user),
        db: Session = Depends(get_library_db),
    ):
        return self.service.listing(kind=kind, user=user, db=db)

    def create(
        self,
        data: ItemIn,
        user: User = Depends(current_user),
        db: Session = Depends(get_library_db),
    ):
        return self.service.create(data=data, user=user, db=db)

    def update(
        self,
        item_id: int,
        data: ItemPatch,
        user: User = Depends(current_user),
        db: Session = Depends(get_library_db),
    ):
        return self.service.update(item_id=item_id, data=data, user=user, db=db)

    def delete(
        self,
        item_id: int,
        user: User = Depends(current_user),
        db: Session = Depends(get_library_db),
    ):
        return self.service.delete(item_id=item_id, user=user, db=db)
