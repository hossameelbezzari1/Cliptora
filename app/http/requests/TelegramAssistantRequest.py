from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class BotProfileCreate(BaseModel):
    credential_id: int = Field(ge=1)
    name: str = Field(min_length=2, max_length=160)
    enabled: bool = True
    delivery_mode: Literal["polling", "webhook"] = "polling"
    assistant_enabled: bool = False
    memory_retention_days: int = Field(default=30, ge=1, le=365)
    default_language: str = Field(default="en", pattern=r"^[A-Za-z]{2,3}(?:-[A-Za-z]{2})?$")
    notifications: dict[str, bool] = Field(default_factory=dict)
    config: dict[str, Any] = Field(default_factory=dict)


class BotProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    enabled: bool | None = None
    delivery_mode: Literal["polling", "webhook"] | None = None
    assistant_enabled: bool | None = None
    memory_retention_days: int | None = Field(default=None, ge=1, le=365)
    default_language: str | None = Field(default=None, pattern=r"^[A-Za-z]{2,3}(?:-[A-Za-z]{2})?$")
    notifications: dict[str, bool] | None = None
    config: dict[str, Any] | None = None


class BotIdentityUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=64)
    description: str | None = Field(default=None, max_length=512)
    short_description: str | None = Field(default=None, max_length=120)
    language_code: str = Field(default="", max_length=12)


class TelegramCommandWrite(BaseModel):
    command: str = Field(min_length=1, max_length=32)
    description: str = Field(min_length=1, max_length=256)
    enabled: bool = True
    action_type: Literal[
        "run_workflow", "open_menu", "internal_operation", "retrieve_information",
        "send_saved_message", "assistant_tool", "interactive_conversation",
    ]
    target_workflow_id: int | None = Field(default=None, ge=1)
    target_project_id: int | None = Field(default=None, ge=1)
    target_template_id: int | None = Field(default=None, ge=1)
    allowed_user_ids: list[int] = Field(default_factory=list, max_length=500)
    default_parameters: dict[str, Any] = Field(default_factory=dict)
    input_mapping: dict[str, str] = Field(default_factory=dict)
    required_parameters: list[str] = Field(default_factory=list, max_length=50)
    optional_parameters: list[str] = Field(default_factory=list, max_length=50)
    confirmation_required: bool = False
    success_response: str | None = Field(default=None, max_length=4000)
    error_response: str | None = Field(default=None, max_length=4000)
    scope_type: Literal[
        "default", "all_private_chats", "all_group_chats", "all_chat_administrators",
        "chat", "chat_administrators", "chat_member",
    ] = "default"
    scope_chat_id: str = Field(default="", max_length=80)
    language_code: str = Field(default="", max_length=12)

    @field_validator("command")
    @classmethod
    def normalize_command(cls, value: str) -> str:
        value = value.strip().lower().removeprefix("/")
        if not value or any(ch not in "abcdefghijklmnopqrstuvwxyz0123456789_" for ch in value):
            raise ValueError("Command may contain only lowercase letters, numbers and underscores")
        return value

    @field_validator("required_parameters", "optional_parameters")
    @classmethod
    def unique_parameters(cls, values: list[str]) -> list[str]:
        result: list[str] = []
        for raw in values:
            value = raw.strip()
            if not value or len(value) > 80 or not value.replace("_", "a").isalnum():
                raise ValueError("Invalid parameter name")
            if value not in result:
                result.append(value)
        return result

    @field_validator("input_mapping")
    @classmethod
    def valid_input_mapping(cls, value: dict[str, str]) -> dict[str, str]:
        if len(value) > 100:
            raise ValueError("Input mapping may contain at most 100 fields")
        result: dict[str, str] = {}
        for source, destination in value.items():
            source = source.strip()
            destination = destination.strip()
            valid = lambda item: bool(item) and len(item) <= 80 and item.replace("_", "a").isalnum()
            if not valid(source) or not valid(destination):
                raise ValueError("Input mappings must use simple parameter names")
            result[source] = destination
        return result

    @model_validator(mode="after")
    def validate_targets(self):
        if self.action_type == "run_workflow" and not self.target_workflow_id:
            raise ValueError("Run workflow commands require target_workflow_id")
        if self.action_type == "send_saved_message" and not self.target_template_id:
            raise ValueError("Saved-message commands require target_template_id")
        if self.scope_type in {"chat", "chat_administrators", "chat_member"} and not self.scope_chat_id:
            raise ValueError("This command scope requires scope_chat_id")
        if self.scope_type == "chat_member" and not self.allowed_user_ids:
            raise ValueError("chat_member scope requires an allowed Telegram user")
        overlap = set(self.required_parameters) & set(self.optional_parameters)
        if overlap:
            raise ValueError("A parameter cannot be both required and optional")
        return self


class TelegramCommandPreview(BaseModel):
    message: str = Field(min_length=1, max_length=4096)


class TelegramTemplateWrite(BaseModel):
    bot_id: int | None = Field(default=None, ge=1)
    name: str = Field(min_length=2, max_length=160)
    category: str = Field(default="General", min_length=1, max_length=80)
    body: str = Field(min_length=1, max_length=20000)
    favorite: bool = False
    enabled: bool = True
    variables: list[str] = Field(default_factory=list, max_length=100)
    defaults: dict[str, Any] = Field(default_factory=dict)
    workflow_id: int | None = Field(default=None, ge=1)


class TelegramMenuWrite(BaseModel):
    bot_id: int = Field(ge=1)
    parent_id: int | None = Field(default=None, ge=1)
    name: str = Field(min_length=2, max_length=160)
    message: str = Field(min_length=1, max_length=4000)
    keyboard_type: Literal["inline", "reply"] = "inline"
    enabled: bool = True
    favorite: bool = False
    page_size: int = Field(default=20, ge=1, le=100)
    items: list[dict[str, Any]] = Field(min_length=1, max_length=100)
    advanced: dict[str, Any] = Field(default_factory=dict)

    @field_validator("items")
    @classmethod
    def validate_items(cls, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        allowed_actions = {"command", "menu", "back", "saved_message", "workflow", "internal", "value"}
        result = []
        for item in items:
            label = str(item.get("label") or "").strip()
            value = str(item.get("value") or label).strip()
            action = str(item.get("action") or "value")
            row = item.get("row", 1)
            column = item.get("column", 1)
            if not 1 <= len(label) <= 64 or not value or len(value.encode("utf-8")) > 64:
                raise ValueError("Menu buttons require a label and a value of at most 64 bytes")
            if action not in allowed_actions or type(row) is not int or not 1 <= row <= 20:
                raise ValueError("Invalid menu button action or row")
            if type(column) is not int or not 1 <= column <= 8:
                raise ValueError("Menu button column must be between 1 and 8")
            result.append({**item, "label": label, "value": value, "action": action, "row": row, "column": column})
        if len({(item["row"], item["column"]) for item in result}) != len(result):
            raise ValueError("Two menu buttons cannot occupy the same row and column")
        return result


class TelegramPermissionWrite(BaseModel):
    telegram_user_id: int
    role: Literal["viewer", "operator", "publisher", "admin"] = "operator"
    permissions: list[str] = Field(default_factory=list, max_length=100)
    enabled: bool = True
