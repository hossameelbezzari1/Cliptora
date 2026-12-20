"""User API resource & Pydantic response schema."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.http.resources.ApiResource import ApiResource


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    display_name: str
    created_at: datetime


class UserResource(ApiResource[UserOut]):
    """Centralized safe public user serializer (never exposes password hashes or tokens)."""

    schema = UserOut

    @classmethod
    def make(cls, user: Any) -> dict[str, Any] | None:
        if user is None:
            return None
        return cls(user).to_dict()


__all__ = ["UserOut", "UserResource"]
