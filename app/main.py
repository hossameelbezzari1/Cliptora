"""Backward-compatible FastAPI entry point (uvicorn app.main:app)."""

from bootstrap.app import app, create_app

__all__ = ["app", "create_app"]
