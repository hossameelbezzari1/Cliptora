"""CLIPTORA unified entry point.

Run in development:
    uvicorn main:app --reload --port 8000
"""

from bootstrap.app import app, create_app

__all__ = ["app", "create_app"]
