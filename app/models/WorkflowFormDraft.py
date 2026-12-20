from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.Database import Base
from app.models.Timestamps import now


class WorkflowFormDraft(Base):
    __tablename__ = "workflow_form_drafts"

    # The link identifies the owner, project and workflow, including shared definitions.
    project_link_id: Mapped[int] = mapped_column(
        ForeignKey("workflow_project_links.id", ondelete="CASCADE"), primary_key=True,
    )
    node_id: Mapped[str] = mapped_column(
        String(48).with_variant(String(48, collation="utf8mb4_bin"), "mysql"), primary_key=True,
    )
    fields: Mapped[dict] = mapped_column(JSON, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)
