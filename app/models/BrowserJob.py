from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.core.Database import Base
from app.models.Timestamps import now


class BrowserJob(Base):
    __tablename__ = "browser_jobs"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_browser_job_idempotency"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    connection_id: Mapped[str] = mapped_column(
        ForeignKey("browser_connections.id", ondelete="CASCADE"), index=True, nullable=False
    )
    account_id: Mapped[int | None] = mapped_column(
        ForeignKey("browser_accounts.id", ondelete="SET NULL"), index=True, nullable=True
    )
    workflow_run_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    node_id: Mapped[str] = mapped_column(String(48), nullable=False)
    credential_id: Mapped[int | None] = mapped_column(
        ForeignKey("credentials.id", ondelete="SET NULL"), nullable=True
    )
    provider: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    operation: Mapped[str] = mapped_column(String(80), nullable=False)
    state: Mapped[str] = mapped_column(
        String(32), default="queued", server_default="queued", index=True, nullable=False
    )
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    parameters_json: Mapped[str] = mapped_column(
        Text().with_variant(LONGTEXT(), "mysql"), default="{}", nullable=False
    )
    result_json: Mapped[str | None] = mapped_column(
        Text().with_variant(LONGTEXT(), "mysql"), nullable=True
    )
    logs_json: Mapped[str] = mapped_column(
        Text().with_variant(LONGTEXT(), "mysql"), default="[]", nullable=False
    )
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(96), nullable=False)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=900, nullable=False)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=now, onupdate=now, nullable=False
    )

