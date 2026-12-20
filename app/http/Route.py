"""Centralized Laravel-inspired typed Route facade (`from app.http.Route import Action, ResourceAction, Route`)."""

from app.http.ResponseNegotiation import ResponseFormat
from app.http.routing.RouteDefinition import Action, ResourceAction
from app.http.routing.RouteRegistry import (
    Route,
    RouteGroupBuilder,
    RouteGroupContext,
    RouteRegistrar,
    RouteRegistry,
    get_default_registry,
)

__all__ = [
    "Action",
    "ResourceAction",
    "ResponseFormat",
    "Route",
    "RouteGroupBuilder",
    "RouteGroupContext",
    "RouteRegistrar",
    "RouteRegistry",
    "get_default_registry",
]
