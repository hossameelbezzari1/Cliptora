from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    environment: str = "development"
    database_url: str = "mysql+pymysql://root:@127.0.0.1:3306/cliptora_v2?charset=utf8mb4"
    secret_key: str = "local-development-key-not-for-production"
    session_days: int = 14
    max_upload_mb: int = 250
    storage_dir: str = "storage"
    filesystem_disk: str = "local"
    frontend_origin: str = "http://localhost:5173"
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_security: Literal["starttls", "ssl"] = "starttls"
    smtp_from: str = ""
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    allow_local_reset_links: bool = False
    cliptora_telegram_bot_token: str = ""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        extra="ignore",
    )

    @property
    def production(self) -> bool:
        return self.environment.strip().lower() == "production"

    @property
    def storage_path(self) -> Path:
        raw = self.storage_dir.strip() or "storage"
        # Backward compatibility if an existing .env still specifies "../storage" from the legacy backend/ layout.
        if raw in {"../storage", "..\\storage"}:
            raw = "storage"
        path = Path(raw)
        return (path if path.is_absolute() else PROJECT_ROOT / path).resolve()


@lru_cache
def settings() -> Settings:
    return Settings()
