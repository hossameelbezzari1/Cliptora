from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.Database import Base
from app.models.Timestamps import now


class BrowserAccount(Base):
    __tablename__ = "browser_accounts"
    __table_args__ = (
        UniqueConstraint(
            "connection_id", "provider", "external_account_id", "channel_id",
            name="uq_browser_account_identity",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    connection_id: Mapped[str] = mapped_column(
        ForeignKey("browser_connections.id", ondelete="CASCADE"), index=True, nullable=False
    )
    credential_id: Mapped[int | None] = mapped_column(
        ForeignKey("credentials.id", ondelete="SET NULL"), index=True, nullable=True
    )
    provider: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    external_account_id: Mapped[str] = mapped_column(String(190), nullable=False)
    channel_id: Mapped[str] = mapped_column(String(190), default="", server_default="", nullable=False)
    account_name: Mapped[str] = mapped_column(String(190), nullable=False)
    username: Mapped[str | None] = mapped_column(String(190), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    channel_name: Mapped[str | None] = mapped_column(String(190), nullable=True)
    session_status: Mapped[str] = mapped_column(
        String(32), default="available", server_default="available", nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    metadata_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=now, onupdate=now, nullable=False
    )

