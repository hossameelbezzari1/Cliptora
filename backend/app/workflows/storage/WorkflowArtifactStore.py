
"""CLIPTORA workflow artifacts stored in MySQL.

Stores node JSON outputs, SHA256 content hashes and executable
fingerprints. Media files are not stored in this table.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    select,
)
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.core.Database import Base, SessionLocal, engine
from app.models.WorkflowRun import WorkflowRun


def now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class WorkflowNodeArtifact(Base):
    __tablename__ = "workflow_node_artifacts"

    __table_args__ = (
        UniqueConstraint(
            "run_id",
            "node_id",
            name="uq_workflow_node_artifact",
        ),
        Index(
            "ix_workflow_artifact_lookup",
            "workflow_id",
            "node_id",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )

    run_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("workflow_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    project_id: Mapped[int] = mapped_column(Integer, nullable=False)
    workflow_id: Mapped[int] = mapped_column(Integer, nullable=False)

    node_id: Mapped[str] = mapped_column(
        String(48), nullable=False
    )

    node_type: Mapped[str] = mapped_column(
        String(128), nullable=False
    )

    fingerprint: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )

    payload_json: Mapped[str] = mapped_column(
        LONGTEXT, nullable=False
    )

    payload_sha256: Mapped[str] = mapped_column(
        String(64), nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=now, nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=now, onupdate=now, nullable=False
    )


_schema_ready = False


def ensure_schema() -> None:
    global _schema_ready

    if _schema_ready:
        return

    Base.metadata.create_all(
        bind=engine,
        tables=[WorkflowNodeArtifact.__table__],
        checkfirst=True,
    )

    _schema_ready = True


def encode_payload(result: dict[str, Any]) -> tuple[str, str]:
    if not isinstance(result, dict):
        raise ValueError("Node output must be a JSON object")

    payload = json.dumps(
        result,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )

    digest = hashlib.sha256(
        payload.encode("utf-8")
    ).hexdigest()

    return payload, digest


def save_artifact(
    *,
    run_id: int,
    node_id: str,
    node_type: str,
    result: dict[str, Any],
    fingerprint: str | None = None,
) -> None:
    ensure_schema()
    payload, digest = encode_payload(result)

    with SessionLocal() as db:
        run = db.get(WorkflowRun, run_id)

        if run is None:
            raise ValueError(
                f"Workflow run #{run_id} does not exist"
            )

        row = db.scalar(
            select(WorkflowNodeArtifact).where(
                WorkflowNodeArtifact.run_id == run_id,
                WorkflowNodeArtifact.node_id == node_id,
            )
        )

        if row is None:
            row = WorkflowNodeArtifact(
                run_id=run_id,
                user_id=run.user_id,
                project_id=run.project_id,
                workflow_id=run.workflow_id,
                node_id=node_id,
                node_type=node_type,
                fingerprint=fingerprint,
                payload_json=payload,
                payload_sha256=digest,
            )
            db.add(row)
        else:
            row.node_type = node_type
            row.fingerprint = fingerprint
            row.payload_json = payload
            row.payload_sha256 = digest
            row.updated_at = now()

        db.commit()


def load_artifact(
    *,
    run_id: int,
    node_id: str,
    user_id: int | None = None,
    project_id: int | None = None,
) -> dict[str, Any] | None:
    ensure_schema()

    with SessionLocal() as db:
        query = select(WorkflowNodeArtifact).where(
            WorkflowNodeArtifact.run_id == run_id,
            WorkflowNodeArtifact.node_id == node_id,
        )

        if user_id is not None:
            query = query.where(
                WorkflowNodeArtifact.user_id == user_id
            )

        if project_id is not None:
            query = query.where(
                WorkflowNodeArtifact.project_id == project_id
            )

        row = db.scalar(query)

        if row is None:
            return None

        actual_digest = hashlib.sha256(
            row.payload_json.encode("utf-8")
        ).hexdigest()

        if actual_digest != row.payload_sha256:
            raise ValueError(
                f"Corrupted stored artifact: {node_id}"
            )

        value = json.loads(row.payload_json)

        if not isinstance(value, dict):
            raise ValueError("Stored artifact is not an object")

        return value


def load_record(
    *,
    run_id: int,
    node_id: str,
) -> tuple[dict[str, Any], str | None] | None:
    ensure_schema()

    with SessionLocal() as db:
        row = db.scalar(
            select(WorkflowNodeArtifact).where(
                WorkflowNodeArtifact.run_id == run_id,
                WorkflowNodeArtifact.node_id == node_id,
            )
        )

        if row is None:
            return None

        payload = row.payload_json

        if hashlib.sha256(
            payload.encode("utf-8")
        ).hexdigest() != row.payload_sha256:
            raise ValueError("Artifact SHA256 mismatch")

        value = json.loads(payload)

        if not isinstance(value, dict):
            raise ValueError("Artifact must be a JSON object")

        return value, row.fingerprint


def node_records(
    *,
    run_id: int,
    user_id: int,
    project_id: int,
) -> dict[str, dict[str, Any]]:
    """Return metadata, not full JSON, for all nodes of one run."""
    ensure_schema()

    with SessionLocal() as db:
        rows = db.scalars(
            select(WorkflowNodeArtifact).where(
                WorkflowNodeArtifact.run_id == run_id,
                WorkflowNodeArtifact.user_id == user_id,
                WorkflowNodeArtifact.project_id == project_id,
            )
        ).all()

        return {
            row.node_id: {
                "node_id": row.node_id,
                "node_type": row.node_type,
                "artifact": True,
                "payload_sha256": row.payload_sha256,
                "has_checkpoint": bool(row.fingerprint),
                "updated_at": row.updated_at.isoformat(),
            }
            for row in rows
        }
