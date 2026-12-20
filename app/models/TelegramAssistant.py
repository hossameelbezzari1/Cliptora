from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.Database import Base
from app.models.Timestamps import now


class TelegramBotProfile(Base):
    __tablename__ = "telegram_bot_profiles"
    __table_args__ = (
        UniqueConstraint("user_id", "credential_id", name="uq_telegram_bot_profile_credential"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    credential_id: Mapped[int] = mapped_column(ForeignKey("credentials.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    delivery_mode: Mapped[str] = mapped_column(String(16), default="polling", nullable=False)
    assistant_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    memory_retention_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    default_language: Mapped[str] = mapped_column(String(12), default="en", nullable=False)
    notifications_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    config_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    connection_status: Mapped[str] = mapped_column(String(24), default="unknown", nullable=False)
    bot_username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    telegram_bot_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    last_connected_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now, nullable=False)


class TelegramBotCommand(Base):
    __tablename__ = "telegram_bot_commands"
    __table_args__ = (
        UniqueConstraint(
            "bot_id", "command", "scope_type", "scope_chat_id", "language_code",
            name="uq_telegram_bot_command_scope",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    bot_id: Mapped[int] = mapped_column(ForeignKey("telegram_bot_profiles.id", ondelete="CASCADE"), index=True)
    command: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str] = mapped_column(String(256), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    action_type: Mapped[str] = mapped_column(String(40), nullable=False)
    target_workflow_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    target_project_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    target_template_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    allowed_user_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    default_parameters_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    input_mapping_json: Mapped[str | None] = mapped_column(Text, default="{}", nullable=True)
    required_parameters_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    optional_parameters_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    confirmation_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    success_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    scope_type: Mapped[str] = mapped_column(String(32), default="default", nullable=False)
    scope_chat_id: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    language_code: Mapped[str] = mapped_column(String(12), default="", nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now, nullable=False)


class TelegramMessageTemplate(Base):
    __tablename__ = "telegram_message_templates"
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_telegram_template_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    bot_id: Mapped[int | None] = mapped_column(ForeignKey("telegram_bot_profiles.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(80), default="General", nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    favorite: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    variables_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    defaults_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    workflow_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now, nullable=False)


class TelegramMenu(Base):
    __tablename__ = "telegram_menus"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_telegram_menu_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    bot_id: Mapped[int] = mapped_column(ForeignKey("telegram_bot_profiles.id", ondelete="CASCADE"), index=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("telegram_menus.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    keyboard_type: Mapped[str] = mapped_column(String(16), default="inline", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    favorite: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    page_size: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    items_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    advanced_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now, nullable=False)


class TelegramBotPermission(Base):
    __tablename__ = "telegram_bot_permissions"
    __table_args__ = (
        UniqueConstraint("bot_id", "telegram_user_id", name="uq_telegram_bot_permission_user"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    bot_id: Mapped[int] = mapped_column(ForeignKey("telegram_bot_profiles.id", ondelete="CASCADE"), index=True)
    telegram_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="operator", nullable=False)
    permissions_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now, nullable=False)


class TelegramActivityLog(Base):
    __tablename__ = "telegram_activity_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    bot_id: Mapped[int | None] = mapped_column(ForeignKey("telegram_bot_profiles.id", ondelete="SET NULL"), index=True)
    telegram_user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    chat_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    details_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now, nullable=False, index=True)
