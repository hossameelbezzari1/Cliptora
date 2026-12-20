"""Authenticated Credentials HTTP controller. Never returns key material."""

from __future__ import annotations

from fastapi import Depends, Response
from sqlalchemy.orm import Session

from app.core.Database import get_db
from app.core.Security import current_user
from app.http.controllers.Controller import Controller
from app.http.requests.CredentialRequest import (
    BrowserCredentialStart,
    CredentialCreate,
    CredentialUpdate,
)
from app.models import User
from app.services.BrowserSessionService import browser_sessions
from app.services.CredentialService import CredentialService

service = CredentialService()


class CredentialsController(Controller):
    """Handles encrypted user credentials and browser credential capture sessions."""

    def __init__(self) -> None:
        self.service = service
        self.browser_sessions = browser_sessions

    def listing(self, db: Session = Depends(get_db), user: User = Depends(current_user)):
        return self.service.list(db, user.id)

    def create(
        self,
        data: CredentialCreate,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.create(db, user.id, data.name, data.provider, data.data)

    def update(
        self,
        credential_id: int,
        data: CredentialUpdate,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.update(db, user.id, credential_id, data.name, data.data)

    def delete(
        self,
        credential_id: int,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        self.service.delete(db, user.id, credential_id)
        return self.no_content()

    def models(
        self,
        credential_id: int,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        return self.service.available_models(db, user.id, credential_id)

    def test_connection(
        self,
        credential_id: int,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        available = self.service.available_models(db, user.id, credential_id)
        return {
            "connected": True,
            "provider": available["provider"],
            "models_available": len(available["models"]),
        }

    def start_browser_capture(
        self,
        data: BrowserCredentialStart,
        user: User = Depends(current_user),
    ):
        return self.browser_sessions.start(
            user.id,
            data.provider,
            data.name,
        )

    def reopen_browser_capture(
        self,
        credential_id: int,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        row, snapshot = self.service.load_browser(
            db,
            user.id,
            credential_id,
        )
        return self.browser_sessions.start(
            user.id,
            row.provider,
            row.name,
            credential_id=row.id,
            snapshot=snapshot,
        )

    def save_browser_capture(
        self,
        capture_id: str,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ):
        session, snapshot = self.browser_sessions.capture(
            user.id,
            capture_id,
        )
        credential = self.service.save_browser(
            db,
            user.id,
            session.name,
            session.provider,
            snapshot,
            ident=session.credential_id,
        )
        self.browser_sessions.close(user.id, capture_id)
        warnings = snapshot.get("warnings") or []
        return {
            "credential": credential,
            "status": "saved",
            "warnings": [
                str(item)[:300]
                for item in warnings[:20]
                if isinstance(item, str)
            ],
        }

    def close_browser_capture(
        self,
        capture_id: str,
        user: User = Depends(current_user),
    ):
        self.browser_sessions.close(user.id, capture_id)
        return self.no_content()
