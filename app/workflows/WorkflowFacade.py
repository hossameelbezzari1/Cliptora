"""Typed OOP Workflow Facade & Manager reusing the existing Workflow Engine and Services.

Allows Python code and the Workflow Console CLI to operate on workflows via
a clean, brand-agnostic, type-safe interface:

    workflow = Workflow.find(15, db=db, user=user)
    run = workflow.run(options=ExecutionOptions(use_cache=True, debug=True))
"""

from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.Database import SessionLocal
from app.models import WorkflowDefinition, WorkflowRun, WorkflowVersion
from app.policies.Gate import Gate
from app.services.WorkflowService import (
    owned_definition,
    process_run,
    referenced_project_ids,
    snapshot,
    sync_definition_projects,
    view_definition,
    view_run,
)
from app.workflows.engine.ExecutionRunner import ExecutionMode
from app.workflows.engine.Validation import validate_workflow


@dataclass(frozen=True)
class ExecutionOptions:
    """Typed execution options for running a workflow."""

    use_cache: bool = True
    debug: bool = False
    dry_run: bool = False
    mode: ExecutionMode = "fresh"
    source_id: int | None = None
    target_node_id: str | None = None
    parent_run_id: int | None = None
    inputs: dict[str, Any] = field(default_factory=dict)
    synchronous: bool = True


class Workflow:
    """OOP entity wrapper around a persisted WorkflowDefinition."""

    def __init__(
        self,
        definition: WorkflowDefinition,
        *,
        db: Session,
        user: Any,
    ) -> None:
        self._db = db
        self._user = user
        self.definition = definition

    @classmethod
    def find(
        cls,
        workflow_id: int,
        *,
        db: Session | None = None,
        user: Any = None,
        project_id: int | None = None,
    ) -> Workflow:
        session = db or SessionLocal()
        if user is not None and project_id is not None:
            row = owned_definition(session, workflow_id, user.id, project_id)
            Gate.authorize(user, "view", row)
        else:
            row = session.get(WorkflowDefinition, workflow_id)
            if row is None:
                from fastapi import HTTPException

                raise HTTPException(404, f"Workflow {workflow_id} not found.")
            if user is not None:
                Gate.authorize(user, "view", row)
        return cls(row, db=session, user=user)

    @property
    def id(self) -> int:
        return int(self.definition.id)

    @property
    def name(self) -> str:
        return str(self.definition.name)

    @property
    def project_id(self) -> int:
        return int(self.definition.project_id)

    @property
    def nodes(self) -> list[dict[str, Any]]:
        try:
            parsed = json.loads(self.definition.nodes_json or "[]")
            return parsed if isinstance(parsed, list) else []
        except (TypeError, ValueError):
            return []

    def to_dict(self) -> dict[str, Any]:
        return view_definition(self.definition)

    def validate(self, *, allow_empty: bool = False) -> list[dict[str, Any]]:
        return validate_workflow(self.nodes, allow_empty=allow_empty)

    def save_nodes(
        self,
        nodes: list[dict[str, Any]],
        *,
        action_label: str = "Updated via Workflow CLI",
        allow_empty: bool = True,
    ) -> dict[str, Any]:
        if self._user is not None:
            Gate.authorize(self._user, "update", self.definition)
        validated = validate_workflow(nodes, allow_empty=allow_empty)
        self.definition.nodes_json = json.dumps(validated, ensure_ascii=False)
        self.definition.current_version = int(self.definition.current_version or 0) + 1
        self._db.flush()
        sync_definition_projects(self._db, self.definition, sorted({self.definition.project_id} | referenced_project_ids(validated)))
        snapshot(self._db, self.definition, action_label=action_label)
        self._db.commit()
        self._db.refresh(self.definition)
        return self.to_dict()

    def versions(self) -> list[WorkflowVersion]:
        return list(
            self._db.scalars(
                select(WorkflowVersion)
                .where(WorkflowVersion.workflow_id == self.id)
                .order_by(WorkflowVersion.version.desc())
            ).all()
        )

    def run(
        self,
        *,
        options: ExecutionOptions | None = None,
    ) -> dict[str, Any]:
        opts = options or ExecutionOptions()
        if self._user is not None:
            Gate.authorize(self._user, "update", self.definition)

        nodes = deepcopy(self.nodes)
        validated = validate_workflow(nodes, allow_empty=False)

        if not opts.use_cache:
            for node in validated:
                node["cache"] = False

        if opts.inputs:
            # Inject runtime inputs onto manual/form/unified trigger nodes if present
            for node in validated:
                if node.get("type") in (
                    "core.manual_trigger",
                    "core.form_trigger",
                    "core.unified_input",
                ):
                    cfg = dict(node.get("settings") or {})
                    cfg["cli_inputs"] = opts.inputs
                    if node.get("type") == "core.form_trigger":
                        cfg["submitted_values"] = opts.inputs
                        cfg["__cliptora_form_submission"] = {"values": opts.inputs}
                        for field in cfg.get("fields") or []:
                            if isinstance(field, dict) and field.get("type") == "select" and field.get("option_source"):
                                selected = opts.inputs.get(field.get("name"))
                                field["options"] = [selected] if selected is not None else []
                    node["settings"] = cfg

        if opts.dry_run:
            return {
                "dry_run": True,
                "workflow_id": self.id,
                "name": self.name,
                "mode": opts.mode,
                "node_count": len(validated),
                "node_order": [n["id"] for n in validated],
                "use_cache": opts.use_cache,
            }

        row = WorkflowRun(
            user_id=self.definition.user_id,
            project_id=self.definition.project_id,
            workflow_id=self.id,
            source_id=opts.source_id,
            workflow_json=json.dumps(validated, ensure_ascii=False),
            state="queued",
            progress=0,
            execution_mode=opts.mode,
            parent_run_id=opts.parent_run_id,
            target_node_id=opts.target_node_id,
        )
        self._db.add(row)
        self._db.commit()
        self._db.refresh(row)

        if opts.synchronous:
            process_run(row.id)
            self._db.expire_all()
            refreshed = self._db.get(WorkflowRun, row.id)
            if refreshed is not None:
                row = refreshed

        return view_run(row)


__all__ = [
    "ExecutionOptions",
    "Workflow",
]
