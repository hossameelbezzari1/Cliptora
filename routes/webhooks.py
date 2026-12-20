"""External webhook route group (isolated from authenticated API routes)."""

from __future__ import annotations

from app.http.ResponseNegotiation import ResponseFormat
from app.http.middleware import WebhookMiddlewareGroup
from app.http.routing.RouteRegistry import RouteRegistrar


def register(route: RouteRegistrar) -> None:
    """Register external webhook endpoints under `/api/v1/webhooks`."""
    with (
        route
        .prefix("/api/v1/webhooks")
        .name_prefix("webhooks.")
        .middleware(WebhookMiddlewareGroup)
        .response_format(ResponseFormat.JSON)
        .tags("Webhooks")
        .group()
    ) as webhooks:
        # Provider webhook endpoints are registered here with `VerifyWebhookSignature.with_options(provider=...)`.
        _ = webhooks
