"""Typed branding configuration (`config/branding.py`)."""

from __future__ import annotations

from typing import Any

from app.core.Config import BrandingSettings, Settings, settings


def branding_config(cfg: Settings | None = None) -> dict[str, Any]:
    brand: BrandingSettings = (cfg or settings()).branding
    return {
        "name": brand.name,
        "tagline": brand.tagline,
        "description": brand.description,
        "logo": brand.logo,
        "logo_dark": brand.logo_dark,
        "favicon": brand.favicon,
        "primary_color": brand.primary_color,
    }


__all__ = ["BrandingSettings", "branding_config"]
