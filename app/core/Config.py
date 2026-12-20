"""Centralized Laravel-style application settings for CLIPTORA.

Every environment variable has a canonical Laravel-style name (e.g. ``APP_NAME``,
``APP_ENV``, ``APP_KEY``, ``APP_URL``, ``MAIL_HOST``, ``DB_HOST``, ``LOG_LEVEL``)
while preserving full backward compatibility with legacy CLIPTORA variable names
(``ENVIRONMENT``, ``SECRET_KEY``, ``FRONTEND_ORIGIN``, ``SMTP_*``, ``DATABASE_URL``).
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote_plus

from pydantic import AliasChoices, BaseModel, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]

_DEFAULT_DATABASE_URL = "mysql+pymysql://root:@127.0.0.1:3306/cliptora_v2?charset=utf8mb4"
_SLUG_RE = re.compile(r"[^a-z0-9]+")


def _slugify(value: str, fallback: str = "app") -> str:
    slug = _SLUG_RE.sub("-", value.strip().lower()).strip("-")
    return slug or fallback


class BrandingSettings(BaseModel):
    """Typed visual branding configuration (data only — never controls technical identity)."""

    name: str
    tagline: str
    description: str
    logo: str
    logo_dark: str
    favicon: str
    primary_color: str

    def to_public_dict(self) -> dict[str, str]:
        return {
            "logo": self.logo,
            "logoDark": self.logo_dark,
            "favicon": self.favicon,
            "primaryColor": self.primary_color,
        }


class Settings(BaseSettings):
    # ------------------------------------------------------------------
    # Application & Branding (Laravel APP_*)
    # ------------------------------------------------------------------
    app_id: str = Field(
        default="cliptora",
        validation_alias=AliasChoices("APP_ID", "app_id"),
    )
    app_name: str = Field(
        default="Cliptora",
        validation_alias=AliasChoices("APP_NAME", "app_name"),
    )
    app_tagline: str = Field(
        default="AI Video Editor",
        validation_alias=AliasChoices("APP_TAGLINE", "app_tagline"),
    )
    app_description: str = Field(
        default="",
        validation_alias=AliasChoices("APP_DESCRIPTION", "app_description"),
    )
    app_logo: str = Field(
        default="/assets/logo.png",
        validation_alias=AliasChoices("APP_LOGO", "app_logo"),
    )
    app_logo_dark: str = Field(
        default="",
        validation_alias=AliasChoices("APP_LOGO_DARK", "app_logo_dark"),
    )
    app_favicon: str = Field(
        default="/assets/logo.png",
        validation_alias=AliasChoices("APP_FAVICON", "app_favicon"),
    )
    app_primary_color: str = Field(
        default="#7c3aed",
        validation_alias=AliasChoices("APP_PRIMARY_COLOR", "app_primary_color"),
    )
    app_version: str = Field(
        default="3.0.5",
        validation_alias=AliasChoices("APP_VERSION", "app_version"),
    )
    environment: str = Field(
        default="development",
        validation_alias=AliasChoices("APP_ENV", "ENVIRONMENT", "environment"),
    )
    app_debug: bool | None = Field(
        default=None,
        validation_alias=AliasChoices("APP_DEBUG", "app_debug"),
    )
    frontend_origin: str = Field(
        default="http://localhost:5173",
        validation_alias=AliasChoices("APP_URL", "FRONTEND_ORIGIN", "frontend_origin"),
    )
    backend_url: str = Field(
        default="http://127.0.0.1:8000",
        validation_alias=AliasChoices("APP_BACKEND_URL", "BACKEND_URL", "backend_url"),
    )
    app_timezone: str = Field(
        default="UTC",
        validation_alias=AliasChoices("APP_TIMEZONE", "app_timezone"),
    )
    app_locale: str = Field(
        default="en",
        validation_alias=AliasChoices("APP_LOCALE", "app_locale"),
    )
    app_fallback_locale: str = Field(
        default="en",
        validation_alias=AliasChoices("APP_FALLBACK_LOCALE", "app_fallback_locale"),
    )
    secret_key: str = Field(
        default="local-development-key-not-for-production",
        validation_alias=AliasChoices("APP_KEY", "SECRET_KEY", "secret_key"),
    )
    app_maintenance_mode: bool = Field(
        default=False,
        validation_alias=AliasChoices("APP_MAINTENANCE_MODE", "app_maintenance_mode"),
    )
    app_support_email: str = Field(
        default="",
        validation_alias=AliasChoices("APP_SUPPORT_EMAIL", "app_support_email"),
    )

    # ------------------------------------------------------------------
    # Logging (Laravel LOG_*)
    # ------------------------------------------------------------------
    log_channel: str = Field(
        default="single",
        validation_alias=AliasChoices("LOG_CHANNEL", "log_channel"),
    )
    log_level: Literal["debug", "info", "warning", "error", "critical"] = Field(
        default="debug",
        validation_alias=AliasChoices("LOG_LEVEL", "log_level"),
    )
    log_file: str = Field(
        default="",
        validation_alias=AliasChoices("LOG_FILE", "CLIPTORA_LOG_FILE", "log_file"),
    )

    # ------------------------------------------------------------------
    # Database (Laravel DB_* + DATABASE_URL)
    # ------------------------------------------------------------------
    db_connection: str = Field(
        default="mysql",
        validation_alias=AliasChoices("DB_CONNECTION", "db_connection"),
    )
    db_host: str = Field(
        default="127.0.0.1",
        validation_alias=AliasChoices("DB_HOST", "db_host"),
    )
    db_port: int = Field(
        default=3306,
        ge=1,
        le=65535,
        validation_alias=AliasChoices("DB_PORT", "db_port"),
    )
    db_database: str = Field(
        default="cliptora_v2",
        validation_alias=AliasChoices("DB_DATABASE", "db_database"),
    )
    db_username: str = Field(
        default="root",
        validation_alias=AliasChoices("DB_USERNAME", "db_username"),
    )
    db_password: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("DB_PASSWORD", "db_password"),
    )
    db_charset: str = Field(
        default="utf8mb4",
        validation_alias=AliasChoices("DB_CHARSET", "db_charset"),
    )
    database_url: str = Field(
        default="",
        validation_alias=AliasChoices("DATABASE_URL", "database_url"),
    )

    # ------------------------------------------------------------------
    # Sessions & Cookies (Laravel SESSION_*)
    # ------------------------------------------------------------------
    session_days: int = Field(
        default=14,
        ge=1,
        validation_alias=AliasChoices("SESSION_LIFETIME_DAYS", "SESSION_DAYS", "session_days"),
    )
    session_cookie: str = Field(
        default="cliptora_session",
        validation_alias=AliasChoices("SESSION_COOKIE", "session_cookie"),
    )
    csrf_cookie: str = Field(
        default="cliptora_csrf",
        validation_alias=AliasChoices("CSRF_COOKIE", "csrf_cookie"),
    )
    session_same_site: Literal["lax", "strict", "none"] = Field(
        default="lax",
        validation_alias=AliasChoices("SESSION_SAME_SITE", "session_same_site"),
    )
    session_secure_cookie: bool | None = Field(
        default=None,
        validation_alias=AliasChoices("SESSION_SECURE_COOKIE", "session_secure_cookie"),
    )

    # ------------------------------------------------------------------
    # Filesystem & Uploads
    # ------------------------------------------------------------------
    max_upload_mb: int = Field(
        default=250,
        ge=1,
        validation_alias=AliasChoices("MAX_UPLOAD_MB", "max_upload_mb"),
    )
    storage_dir: str = Field(
        default="storage",
        validation_alias=AliasChoices("STORAGE_DIR", "storage_dir"),
    )
    filesystem_disk: str = Field(
        default="local",
        validation_alias=AliasChoices("FILESYSTEM_DISK", "filesystem_disk"),
    )

    # ------------------------------------------------------------------
    # Mail / Password Recovery (Laravel MAIL_* + legacy SMTP_*)
    # ------------------------------------------------------------------
    mail_mailer: str = Field(
        default="smtp",
        validation_alias=AliasChoices("MAIL_MAILER", "mail_mailer"),
    )
    smtp_host: str = Field(
        default="",
        validation_alias=AliasChoices("MAIL_HOST", "SMTP_HOST", "smtp_host"),
    )
    smtp_port: int = Field(
        default=587,
        ge=1,
        le=65535,
        validation_alias=AliasChoices("MAIL_PORT", "SMTP_PORT", "smtp_port"),
    )
    smtp_security: Literal["starttls", "ssl"] = Field(
        default="starttls",
        validation_alias=AliasChoices("MAIL_ENCRYPTION", "SMTP_SECURITY", "smtp_security"),
    )
    smtp_from: str = Field(
        default="",
        validation_alias=AliasChoices("MAIL_FROM_ADDRESS", "SMTP_FROM", "smtp_from"),
    )
    mail_from_name: str = Field(
        default="",
        validation_alias=AliasChoices("MAIL_FROM_NAME", "mail_from_name"),
    )
    smtp_username: str = Field(
        default="",
        validation_alias=AliasChoices("MAIL_USERNAME", "SMTP_USERNAME", "smtp_username"),
    )
    smtp_password: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("MAIL_PASSWORD", "SMTP_PASSWORD", "smtp_password"),
    )
    allow_local_reset_links: bool = Field(
        default=False,
        validation_alias=AliasChoices("ALLOW_LOCAL_RESET_LINKS", "allow_local_reset_links"),
    )

    # ------------------------------------------------------------------
    # Queue, Workflows & Integrations
    # ------------------------------------------------------------------
    queue_connection: str = Field(
        default="local",
        validation_alias=AliasChoices("QUEUE_CONNECTION", "WORKFLOW_QUEUE", "queue_connection"),
    )
    redis_url: str = Field(
        default="redis://127.0.0.1:6379/0",
        validation_alias=AliasChoices("REDIS_URL", "redis_url"),
    )
    workflow_max_upload_mb: int = Field(
        default=4096,
        ge=1,
        validation_alias=AliasChoices(
            "WORKFLOW_MAX_UPLOAD_MB",
            "CLIPTORA_WORKFLOW_MAX_UPLOAD_MB",
            "workflow_max_upload_mb",
        ),
    )
    workflow_http_allowed_hosts: str = Field(
        default="",
        validation_alias=AliasChoices(
            "WORKFLOW_HTTP_ALLOWED_HOSTS",
            "CLIPTORA_WORKFLOW_HTTP_ALLOWED_HOSTS",
            "workflow_http_allowed_hosts",
        ),
    )
    cliptora_telegram_bot_token: str = Field(
        default="",
        validation_alias=AliasChoices(
            "TELEGRAM_BOT_TOKEN",
            "CLIPTORA_TELEGRAM_BOT_TOKEN",
            "cliptora_telegram_bot_token",
        ),
    )
    openai_api_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("OPENAI_API_KEY", "openai_api_key"),
    )
    openai_model: str = Field(
        default="gpt-4o-mini",
        validation_alias=AliasChoices("OPENAI_MODEL", "CLIPTORA_OPENAI_MODEL", "openai_model"),
    )
    ollama_base_url: str = Field(
        default="http://127.0.0.1:11434",
        validation_alias=AliasChoices("OLLAMA_BASE_URL", "ollama_base_url"),
    )
    ollama_allowed_hosts: str = Field(
        default="",
        validation_alias=AliasChoices(
            "OLLAMA_ALLOWED_HOSTS",
            "CLIPTORA_OLLAMA_ALLOWED_HOSTS",
            "ollama_allowed_hosts",
        ),
    )

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        extra="ignore",
        populate_by_name=True,
    )

    @field_validator("app_debug", "session_secure_cookie", mode="before")
    @classmethod
    def _empty_string_to_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("db_port", "smtp_port", "session_days", "max_upload_mb", "workflow_max_upload_mb", mode="before")
    @classmethod
    def _empty_int_fallback(cls, value: Any, info: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            field = cls.model_fields.get(info.field_name)
            return field.default if field is not None else value
        return value

    @field_validator("log_level", "smtp_security", "session_same_site", mode="before")
    @classmethod
    def _normalize_lowercase_literal(cls, value: Any, info: Any) -> Any:
        if isinstance(value, str):
            cleaned = value.strip().lower()
            if not cleaned:
                field = cls.model_fields.get(info.field_name)
                return field.default if field is not None else cleaned
            if info.field_name == "smtp_security" and cleaned == "tls":
                return "starttls"
            return cleaned
        return value

    @model_validator(mode="after")
    def _finalize_derived_defaults(self) -> "Settings":
        if not self.app_name.strip():
            self.app_name = "Cliptora"
        if not self.app_tagline.strip():
            self.app_tagline = "AI Video Editor"
        if not self.database_url.strip():
            conn = self.db_connection.strip().lower() or "mysql"
            if conn in {"mysql", "mariadb"}:
                user = quote_plus(self.db_username.strip() or "root")
                pwd = self.db_password.get_secret_value()
                auth = f"{user}:{quote_plus(pwd)}" if pwd else f"{user}:"
                host = self.db_host.strip() or "127.0.0.1"
                db = self.db_database.strip() or "cliptora_v2"
                charset = self.db_charset.strip() or "utf8mb4"
                self.database_url = f"mysql+pymysql://{auth}@{host}:{self.db_port}/{db}?charset={charset}"
            elif conn == "sqlite":
                db = self.db_database.strip() or "storage/database.sqlite"
                self.database_url = f"sqlite:///{db}"
            else:
                self.database_url = _DEFAULT_DATABASE_URL
        return self

    # ------------------------------------------------------------------
    # Laravel-style convenience properties
    # ------------------------------------------------------------------
    @property
    def app_env(self) -> str:
        return self.environment.strip().lower() or "development"

    @property
    def app_key(self) -> str:
        return self.secret_key

    @property
    def app_url(self) -> str:
        return self.frontend_origin

    @property
    def app_slug(self) -> str:
        return _slugify(self.app_name)

    @property
    def production(self) -> bool:
        return self.app_env == "production"

    @property
    def is_local(self) -> bool:
        return self.app_env in {"local", "development", "dev"}

    @property
    def is_testing(self) -> bool:
        return self.app_env in {"test", "testing"}

    @property
    def debug(self) -> bool:
        if self.app_debug is not None:
            return self.app_debug
        return not self.production

    @property
    def effective_session_secure(self) -> bool:
        if self.session_secure_cookie is not None:
            return self.session_secure_cookie
        return self.production

    @property
    def effective_mail_from_name(self) -> str:
        return self.mail_from_name.strip() or self.app_name

    @property
    def storage_path(self) -> Path:
        raw = self.storage_dir.strip() or "storage"
        # Backward compatibility if an existing .env still specifies "../storage" from the legacy backend/ layout.
        if raw in {"../storage", "..\\storage"}:
            raw = "storage"
        path = Path(raw)
        return (path if path.is_absolute() else PROJECT_ROOT / path).resolve()

    @property
    def branding(self) -> BrandingSettings:
        logo = self.app_logo.strip() or "/assets/logo.png"
        return BrandingSettings(
            name=self.app_name,
            tagline=self.app_tagline,
            description=self.app_description.strip() or self.app_tagline,
            logo=logo,
            logo_dark=self.app_logo_dark.strip() or logo,
            favicon=self.app_favicon.strip() or logo,
            primary_color=self.app_primary_color.strip() or "#7c3aed",
        )

    def public_app_config(self) -> dict[str, Any]:
        """Return ONLY safe, non-secret application metadata exposed to Inertia/React."""
        brand = self.branding
        return {
            "name": self.app_name,
            "tagline": self.app_tagline,
            "description": brand.description,
            "slug": self.app_slug,
            "version": self.app_version,
            "env": self.app_env,
            "debug": self.debug,
            "url": self.frontend_origin,
            "locale": self.app_locale,
            "fallbackLocale": self.app_fallback_locale,
            "timezone": self.app_timezone,
            "maxUploadMb": self.max_upload_mb,
            "maintenance": self.app_maintenance_mode,
            "supportEmail": self.app_support_email,
            "branding": brand.to_public_dict(),
        }


@lru_cache
def settings() -> Settings:
    return Settings()


def clear_settings_cache() -> None:
    """Reset the cached Settings instance (useful in tests or config reloads)."""
    settings.cache_clear()
