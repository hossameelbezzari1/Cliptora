"""Application exception classes and centralized HTTP exception handler."""

from app.exceptions.HttpExceptions import (
    AuthenticationException,
    AuthorizationException,
    DuplicateRouteException,
    DuplicateRouteNameException,
    HttpException,
    IntegrationException,
    InvalidSignatureException,
    ModelNotFoundException,
    RouteNotFoundException,
    RoutingConfigurationException,
    StorageException,
    ThrottleRequestsException,
    ValidationException,
)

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
