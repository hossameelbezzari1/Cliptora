from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


Provider = Literal["youtube", "tiktok", "instagram", "facebook"]


class PairingStart(BaseModel):
    name: str = Field(default="CLIPTORA Browser Bridge", min_length=2, max_length=160)


class PairingComplete(BaseModel):
    code: str = Field(min_length=8, max_length=32)
    installation_id: str = Field(min_length=12, max_length=120, pattern=r"^[A-Za-z0-9._-]+$")
    name: str = Field(default="CLIPTORA Browser Bridge", min_length=2, max_length=160)
    extension_version: str = Field(default="1.0.0", max_length=32)
    browser_name: Literal["chrome", "edge"] = "chrome"


class AutoAuthorizationStart(BaseModel):
    installation_id: str = Field(min_length=12, max_length=120, pattern=r"^[A-Za-z0-9._-]+$")
    extension_id: str = Field(min_length=32, max_length=32, pattern=r"^[a-p]{32}$")
    page_nonce: str = Field(min_length=24, max_length=120, pattern=r"^[A-Za-z0-9_-]+$")


class AutoPairingComplete(BaseModel):
    ticket: str = Field(min_length=40, max_length=160)
    installation_id: str = Field(min_length=12, max_length=120, pattern=r"^[A-Za-z0-9._-]+$")
    extension_id: str = Field(min_length=32, max_length=32, pattern=r"^[a-p]{32}$")
    page_origin: str = Field(min_length=8, max_length=255)
    page_nonce: str = Field(min_length=24, max_length=120, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(default="CLIPTORA Browser Bridge", min_length=2, max_length=160)
    extension_version: str = Field(default="1.0.0", max_length=32)
    browser_name: Literal["chrome", "edge"] = "chrome"


class DiscoverAccounts(BaseModel):
    connection_id: str = Field(min_length=36, max_length=36)
    provider: Provider


class AccountAction(BaseModel):
    action: Literal["verify", "refresh", "open"]

