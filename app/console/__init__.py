"""Application Console CLI package (`python -m app.console`)."""

from app.console.Commands import build_parser, main, render_typescript_routes

__all__ = ["build_parser", "main", "render_typescript_routes"]
