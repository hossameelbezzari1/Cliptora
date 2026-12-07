from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Integer,
    BigInteger,
    String,
    Text,
    DateTime,
    ForeignKey,
    UniqueConstraint,
)

from sqlalchemy.orm import (
    Mapped,
    mapped_column,
)

from app.core.Database import Base
from app.models.Timestamps import now


class TelegramExecutionSubscription(Base):

    __tablename__ = "telegram_execution_subscriptions"

    __table_args__ = (
        UniqueConstraint(
            "run_id",
            "node_id",
            name="uq_telegram_execution_node",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    user_id: Mapped[int] = mapped_column(
        Integer,
        index=True,
        nullable=False,
    )

    run_id: Mapped[int] = mapped_column(
        ForeignKey(
            "workflow_runs.id",
            ondelete="CASCADE",
        ),
        index=True,
        nullable=False,
    )

    credential_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    node_id: Mapped[str] = mapped_column(
        String(48),
        nullable=False,
    )

    chat_id: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
    )

    message_id: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    title: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    template: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    interval_seconds: Mapped[int] = mapped_column(
        Integer,
        default=10,
    )

    status: Mapped[str] = mapped_column(
        String(24),
        default="active",
        index=True,
    )

    last_text: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    last_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=now,
    )


class TelegramConversationSession(Base):

    __tablename__ = "telegram_conversation_sessions"

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "credential_id",
            "chat_id",
            "session_key",
            name="uq_telegram_conversation_session",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    user_id: Mapped[int] = mapped_column(
        Integer,
        index=True,
        nullable=False,
    )

    credential_id: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    chat_id: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
    )

    session_key: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    data_json: Mapped[str] = mapped_column(
        Text,
        default="{}",
        nullable=False,
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=now,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=now,
        onupdate=now,
    )