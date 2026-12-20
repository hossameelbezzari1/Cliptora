
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


ExecutionMode = Literal[
    "fresh",
    "resume",
    "retry_failed",
    "from_node",
    "step",
]


NODE_ID_PATTERN = r"^[A-Za-z][A-Za-z0-9_-]{0,47}$"


class DefinitionBody(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    nodes: list[dict[str, Any]]
    project_ids: list[int] | None = Field(default=None, min_length=1)
    action_label: str | None = Field(default=None, min_length=1, max_length=160)


class WorkflowEditBody(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    nodes: list[dict[str, Any]]
    action_label: str = Field(min_length=1, max_length=160)


class FormDraftBody(BaseModel):
    values: dict[str, Any] = Field(max_length=100)


class StartRun(BaseModel):
    workflow_id: int = Field(ge=1)
    source_id: int | None = Field(default=None, ge=1)

    # Backward-compatible default: a normal Run starts fresh.
    execution_mode: ExecutionMode = "fresh"

    form_values: dict[str, Any] | None = Field(
        default=None,
        max_length=100,
    )

    # A specific, authorized previous execution.
    resume_run_id: int | None = Field(default=None, ge=1)

    # Used for from_node and step execution.
    target_node_id: str | None = Field(
        default=None,
        pattern=NODE_ID_PATTERN,
    )

    @model_validator(mode="after")
    def validate_execution_mode(self):
        mode = self.execution_mode

        if mode == "fresh":
            if self.resume_run_id is not None:
                raise ValueError(
                    "Fresh execution cannot specify resume_run_id."
                )
            if self.target_node_id is not None:
                # Compatibility with the existing Execute Step UI.
                self.execution_mode = "step"

        elif mode in ("resume", "retry_failed"):
            if self.resume_run_id is None:
                raise ValueError(
                    f"{mode} requires resume_run_id."
                )
            if self.target_node_id is not None:
                raise ValueError(
                    f"{mode} cannot specify target_node_id."
                )

        elif mode == "from_node":
            if not self.target_node_id:
                raise ValueError(
                    "from_node requires target_node_id."
                )
            if self.resume_run_id is None:
                raise ValueError(
                    "from_node requires resume_run_id."
                )

        elif mode == "step":
            if not self.target_node_id:
                raise ValueError(
                    "Execute Step requires target_node_id."
                )

        return self


class BrowserDevStart(BaseModel):
    browser_node_id: str = Field(
        pattern=NODE_ID_PATTERN
    )


class BrowserDevCommand(BaseModel):
    browser_node_id: str = Field(
        pattern=NODE_ID_PATTERN
    )
    commands_node_id: str = Field(
        pattern=NODE_ID_PATTERN
    )
    command_index: int = Field(ge=0, le=99)


class TelegramTestRequest(BaseModel):
    node_id: str = Field(pattern=NODE_ID_PATTERN)


class WorkflowTypeCompatibilityRequest(BaseModel):
    source_type: str = Field(min_length=1, max_length=128)
    target_type: str = Field(min_length=1, max_length=128)
    source_path: str = Field(default="", max_length=240)
    target_path: str = Field(default="", max_length=240)
