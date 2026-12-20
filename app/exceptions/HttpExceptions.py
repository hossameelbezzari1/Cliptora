"""Centralized HTTP and application domain exceptions."""

from __future__ import annotations

from typing import Any


class HttpException(Exception):
    """Base Laravel-inspired HTTP exception with status code and headers."""

    def __init__(
        self,
        status_code: int = 500,
        message: str = "Server Error",
        *,
        headers: dict[str, str] | None = None,
        code: str | None = None,
        errors: dict[str, list[str]] | None = None,
        context: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.headers = dict(headers or {})
        self.code = code or self.__class__.__name__
        self.errors = errors
        self.context = context or {}


class AuthenticationException(HttpException):
    """Raised when an unauthenticated request accesses a protected resource."""

    def __init__(
        self,
        message: str = "Unauthenticated.",
        *,
        redirect_to: str | None = None,
        guards: list[str] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(401, message, headers=headers, code="unauthenticated")
        self.redirect_to = redirect_to
        self.guards = guards or []


class AuthorizationException(HttpException):
    """Raised when an authenticated user lacks permission for an action."""

    def __init__(
        self,
        message: str = "This action is unauthorized.",
        *,
        ability: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(403, message, headers=headers, code="forbidden")
        self.ability = ability


class ModelNotFoundException(HttpException):
    """Raised when route model binding or repository lookup cannot find a model."""

    def __init__(
        self,
        model_name: str = "Resource",
        identifier: Any = None,
        message: str | None = None,
    ) -> None:
        detail = message or f"{model_name} not found."
        super().__init__(404, detail, code="model_not_found")
        self.model_name = model_name
        self.identifier = identifier


class RouteNotFoundException(HttpException):
    """Raised when a route or named route cannot be resolved."""

    def __init__(self, message: str = "Not found.") -> None:
        super().__init__(404, message, code="route_not_found")


class ValidationException(HttpException):
    """Raised on structured FormRequest or domain validation failure."""

    def __init__(
        self,
        errors: dict[str, list[str]],
        message: str = "The given data was invalid.",
        *,
        status_code: int = 422,
    ) -> None:
        super().__init__(status_code, message, code="validation_error", errors=errors)


class ThrottleRequestsException(HttpException):
    """Raised when a rate limiter rejects a request (HTTP 429)."""

    def __init__(
        self,
        message: str = "Too Many Attempts.",
        *,
        retry_after: int = 60,
        limit: int | None = None,
        remaining: int = 0,
    ) -> None:
        headers = {"Retry-After": str(max(1, int(retry_after)))}
        if limit is not None:
            headers["X-RateLimit-Limit"] = str(limit)
            headers["X-RateLimit-Remaining"] = str(max(0, remaining))
        super().__init__(429, message, headers=headers, code="too_many_requests")
        self.retry_after = retry_after


class InvalidSignatureException(HttpException):
    """Raised when a signed or temporary signed URL fails verification."""

    def __init__(self, message: str = "Invalid or expired signature.") -> None:
        super().__init__(403, message, code="invalid_signature")


class StorageException(HttpException):
    """Raised on storage access, integrity, or path-safety failures."""

    def __init__(self, message: str = "Storage error.", *, status_code: int = 500) -> None:
        super().__init__(status_code, message, code="storage_error")


class IntegrationException(HttpException):
    """Raised when an external provider or integration fails."""

    def __init__(
        self,
        message: str = "External integration error.",
        *,
        provider: str | None = None,
        status_code: int = 502,
    ) -> None:
        super().__init__(status_code, message, code="integration_error", context={"provider": provider})
        self.provider = provider


class RoutingConfigurationException(RuntimeError):
    """Raised during route registration or compilation when definitions are invalid."""


class DuplicateRouteException(RoutingConfigurationException):
    """Raised when two routes register the same HTTP method, domain, and path."""


class DuplicateRouteNameException(RoutingConfigurationException):
    """Raised when two routes share the same route name."""


__all__ = [
    "AuthenticationException",
    "AuthorizationException",
    "DuplicateRouteException",
    "DuplicateRouteNameException",
    "HttpException",
    "IntegrationException",
    "InvalidSignatureException",
    "ModelNotFoundException",
    "RouteNotFoundException",
    "RoutingConfigurationException",
    "StorageException",
    "ThrottleRequestsException",
    "ValidationException",
]
