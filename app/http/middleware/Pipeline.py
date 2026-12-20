"""Strict OOP & Typed HTTP Middleware Architecture (no string-based executable aliases).

Distinguishes clearly between:
- Global ASGI middleware (`MiddlewareConfig.append(SecurityHeaders)`)
- Route/Group/Controller HTTP middleware (`Middleware` subclasses, `ConfiguredMiddleware`
  created via `ThrottleRequests.with_options(limit=60, minutes=1)`, and typed
  `MiddlewareGroup` classes such as `WebMiddlewareGroup` / `ApiMiddlewareGroup`).
"""

from __future__ import annotations

import inspect
from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from fastapi import Request, Response

from app.exceptions.HttpExceptions import RoutingConfigurationException

NextHandler = Callable[[Request], Awaitable[Response]]


@dataclass(frozen=True)
class ConfiguredMiddleware:
    """Immutable typed middleware definition carrying constructor/option arguments."""

    middleware_cls: type[Middleware]
    options: tuple[tuple[str, Any], ...] = ()

    @property
    def options_dict(self) -> dict[str, Any]:
        return dict(self.options)

    @property
    def display_name(self) -> str:
        if not self.options:
            return self.middleware_cls.__name__
        formatted = ", ".join(f"{k}={v!r}" for k, v in self.options)
        return f"{self.middleware_cls.__name__}({formatted})"


class Middleware(ABC):
    """Base class for all route-level, group-level, and controller-level HTTP middleware."""

    @classmethod
    def with_options(cls, **options: Any) -> ConfiguredMiddleware:
        """Create an immutable, strongly typed parameterized middleware definition."""
        return ConfiguredMiddleware(
            middleware_cls=cls,
            options=tuple(sorted(options.items())),
        )

    @abstractmethod
    async def handle(
        self,
        request: Request,
        call_next: NextHandler,
        **options: Any,
    ) -> Response:
        """Process the request before and/or after calling `call_next(request)`."""


# Backward-compatible internal alias
HttpMiddleware = Middleware


class MiddlewareGroup:
    """Base class for typed middleware groups (e.g. `WebMiddlewareGroup`, `ApiMiddlewareGroup`)."""

    middlewares: tuple[MiddlewareSpec, ...] = ()


MiddlewareSpec = type[Middleware] | ConfiguredMiddleware | type[MiddlewareGroup]


@dataclass(frozen=True)
class GlobalMiddlewareEntry:
    """ASGI middleware entry for the global FastAPI/Starlette stack."""

    middleware_cls: type
    options: dict[str, Any] = field(default_factory=dict)
    mandatory: bool = False


@dataclass(frozen=True)
class ResolvedMiddleware:
    """Concrete validated middleware class + immutable typed options."""

    name: str
    middleware_cls: type[Middleware]
    options: tuple[tuple[str, Any], ...] = ()
    mandatory: bool = False


def _validate_middleware_spec(item: Any) -> None:
    if isinstance(item, str):
        raise RoutingConfigurationException(
            f"String-based middleware '{item}' is disallowed. Pass a Middleware class, "
            "ConfiguredMiddleware (.with_options(...)), or MiddlewareGroup class directly."
        )
    if isinstance(item, ConfiguredMiddleware):
        if not (isinstance(item.middleware_cls, type) and issubclass(item.middleware_cls, Middleware)):
            raise RoutingConfigurationException(
                f"ConfiguredMiddleware target must subclass Middleware, got {item.middleware_cls!r}."
            )
        return
    if isinstance(item, type) and (issubclass(item, Middleware) or issubclass(item, MiddlewareGroup)):
        return
    raise RoutingConfigurationException(
        f"Invalid middleware reference: {item!r}. Expected a Middleware subclass, "
        "ConfiguredMiddleware, or MiddlewareGroup subclass."
    )


def _middleware_identity(item: Any) -> type:
    if isinstance(item, GlobalMiddlewareEntry):
        return item.middleware_cls
    if isinstance(item, ConfiguredMiddleware):
        return item.middleware_cls
    if isinstance(item, ResolvedMiddleware):
        return item.middleware_cls
    if isinstance(item, type):
        return item
    raise RoutingConfigurationException(f"Invalid middleware reference: {item!r}")


class MiddlewareConfig:
    """Typed Laravel-inspired middleware configuration builder used in `bootstrap/app.py`."""

    def __init__(self) -> None:
        self._global: list[GlobalMiddlewareEntry] = []
        self._groups: dict[type[MiddlewareGroup], list[MiddlewareSpec]] = {}
        self._priority: list[type[Middleware]] = []
        self._mandatory_types: set[type] = set()

    # ------------------------------------------------------------------
    # Global ASGI middleware
    # ------------------------------------------------------------------
    def append(
        self,
        middleware_cls: type,
        *,
        mandatory: bool = False,
        **options: Any,
    ) -> MiddlewareConfig:
        if not isinstance(middleware_cls, type):
            raise RoutingConfigurationException(
                f"Global middleware must be a class, got {middleware_cls!r}."
            )
        entry = GlobalMiddlewareEntry(middleware_cls, options=options, mandatory=mandatory)
        self._global.append(entry)
        if mandatory:
            self._mandatory_types.add(middleware_cls)
        return self

    def prepend(
        self,
        middleware_cls: type,
        *,
        mandatory: bool = False,
        **options: Any,
    ) -> MiddlewareConfig:
        if not isinstance(middleware_cls, type):
            raise RoutingConfigurationException(
                f"Global middleware must be a class, got {middleware_cls!r}."
            )
        entry = GlobalMiddlewareEntry(middleware_cls, options=options, mandatory=mandatory)
        self._global.insert(0, entry)
        if mandatory:
            self._mandatory_types.add(middleware_cls)
        return self

    def remove(self, middleware_cls: type) -> MiddlewareConfig:
        self._global = [
            entry
            for entry in self._global
            if entry.middleware_cls is not middleware_cls or entry.mandatory
        ]
        return self

    def replace(
        self,
        target_cls: type,
        replacement_cls: type,
        **options: Any,
    ) -> MiddlewareConfig:
        updated: list[GlobalMiddlewareEntry] = []
        for entry in self._global:
            if entry.middleware_cls is target_cls:
                updated.append(
                    GlobalMiddlewareEntry(
                        replacement_cls,
                        options=options,
                        mandatory=entry.mandatory,
                    )
                )
            else:
                updated.append(entry)
        self._global = updated
        return self

    @property
    def global_middleware(self) -> list[GlobalMiddlewareEntry]:
        return list(self._global)

    # ------------------------------------------------------------------
    # Typed Middleware Groups, Mandatory Markers & Priority
    # ------------------------------------------------------------------
    def mark_mandatory(self, *middleware_classes: type) -> MiddlewareConfig:
        for cls in middleware_classes:
            if not isinstance(cls, type):
                raise RoutingConfigurationException(f"Expected middleware class, got {cls!r}")
            self._mandatory_types.add(cls)
        return self

    def group(
        self,
        group_cls: type[MiddlewareGroup],
        middlewares: Sequence[MiddlewareSpec],
    ) -> MiddlewareConfig:
        if not (isinstance(group_cls, type) and issubclass(group_cls, MiddlewareGroup)):
            raise RoutingConfigurationException(
                f"Middleware group must be a MiddlewareGroup subclass, got {group_cls!r}."
            )
        for item in middlewares:
            _validate_middleware_spec(item)
        self._groups[group_cls] = list(middlewares)
        return self

    def append_to_group(
        self,
        group_cls: type[MiddlewareGroup],
        *middlewares: MiddlewareSpec,
    ) -> MiddlewareConfig:
        bucket = self._groups.setdefault(group_cls, list(group_cls.middlewares))
        for item in middlewares:
            _validate_middleware_spec(item)
            bucket.append(item)
        return self

    def prepend_to_group(
        self,
        group_cls: type[MiddlewareGroup],
        *middlewares: MiddlewareSpec,
    ) -> MiddlewareConfig:
        bucket = self._groups.setdefault(group_cls, list(group_cls.middlewares))
        for item in middlewares:
            _validate_middleware_spec(item)
        self._groups[group_cls] = list(middlewares) + bucket
        return self

    def remove_from_group(
        self,
        group_cls: type[MiddlewareGroup],
        target: MiddlewareSpec,
    ) -> MiddlewareConfig:
        if group_cls not in self._groups:
            return self
        target_cls = _middleware_identity(target)
        self._groups[group_cls] = [
            item
            for item in self._groups[group_cls]
            if _middleware_identity(item) is not target_cls or self.is_mandatory(item)
        ]
        return self

    def replace_in_group(
        self,
        group_cls: type[MiddlewareGroup],
        target: MiddlewareSpec,
        replacement: MiddlewareSpec,
    ) -> MiddlewareConfig:
        if group_cls not in self._groups:
            return self
        _validate_middleware_spec(replacement)
        target_cls = _middleware_identity(target)
        self._groups[group_cls] = [
            replacement if _middleware_identity(item) is target_cls else item
            for item in self._groups[group_cls]
        ]
        return self

    def priority(self, order: Sequence[type[Middleware]]) -> MiddlewareConfig:
        for cls in order:
            if not (isinstance(cls, type) and issubclass(cls, Middleware)):
                raise RoutingConfigurationException(
                    f"Priority entries must be Middleware subclasses, got {cls!r}."
                )
        self._priority = list(order)
        return self

    @property
    def groups(self) -> dict[type[MiddlewareGroup], list[MiddlewareSpec]]:
        return {key: list(val) for key, val in self._groups.items()}

    @property
    def priority_list(self) -> list[type[Middleware]]:
        return list(self._priority)

    def is_mandatory(self, item: MiddlewareSpec) -> bool:
        cls = _middleware_identity(item)
        return cls in self._mandatory_types

    # ------------------------------------------------------------------
    # Resolution & Sorting
    # ------------------------------------------------------------------
    def resolve(
        self,
        specs: Iterable[MiddlewareSpec],
        *,
        excluded: Iterable[MiddlewareSpec] = (),
    ) -> list[ResolvedMiddleware]:
        """Expand typed groups, enforce exclusions (respecting mandatory middleware),
        deduplicate, and sort by configured middleware priority.
        """
        excluded_types: set[type] = set()
        for ex in excluded:
            _validate_middleware_spec(ex)
            if isinstance(ex, type) and issubclass(ex, MiddlewareGroup):
                members = self._groups.get(ex, list(ex.middlewares))
                for member in members:
                    excluded_types.add(_middleware_identity(member))
            else:
                excluded_types.add(_middleware_identity(ex))

        expanded: list[ResolvedMiddleware] = []
        seen_keys: set[tuple[type, tuple[tuple[str, Any], ...]]] = set()

        def _expand_item(item: MiddlewareSpec, visiting: set[type]) -> None:
            _validate_middleware_spec(item)

            if isinstance(item, type) and issubclass(item, MiddlewareGroup):
                if item in visiting:
                    raise RoutingConfigurationException(
                        f"Circular middleware group reference detected: {item.__name__}"
                    )
                members = self._groups.get(item, list(item.middlewares))
                for member in members:
                    _expand_item(member, visiting | {item})
                return

            if isinstance(item, ConfiguredMiddleware):
                cls = item.middleware_cls
                opts = item.options
                display = item.display_name
            else:
                cls = item  # type: ignore[assignment]
                opts = ()
                display = cls.__name__

            mandatory = cls in self._mandatory_types
            if not mandatory and cls in excluded_types:
                return

            dedup_key = (cls, opts)
            if dedup_key in seen_keys:
                return
            seen_keys.add(dedup_key)
            expanded.append(
                ResolvedMiddleware(
                    name=display,
                    middleware_cls=cls,
                    options=opts,
                    mandatory=mandatory,
                )
            )

        for spec in specs:
            _expand_item(spec, set())

        return self._sort_by_priority(expanded)

    def _priority_index(self, item: ResolvedMiddleware) -> tuple[int, int]:
        for idx, cls in enumerate(self._priority):
            if cls is item.middleware_cls:
                return (0, idx)
        return (1, 0)

    def _sort_by_priority(self, items: list[ResolvedMiddleware]) -> list[ResolvedMiddleware]:
        if not self._priority or len(items) <= 1:
            return items
        indexed = list(enumerate(items))
        indexed.sort(key=lambda pair: (*self._priority_index(pair[1]), pair[0]))
        return [pair[1] for pair in indexed]


def build_middleware_pipeline(
    middlewares: Sequence[ResolvedMiddleware],
    endpoint_handler: NextHandler,
) -> NextHandler:
    """Compose route middleware into a nested onion pipeline around `endpoint_handler`."""
    if not middlewares:
        return endpoint_handler

    pipeline: NextHandler = endpoint_handler
    for entry in reversed(middlewares):
        next_layer = pipeline
        opts = dict(entry.options)

        async def _layer(
            request: Request,
            _cls: type[Middleware] = entry.middleware_cls,
            _opts: dict[str, Any] = opts,
            _next: NextHandler = next_layer,
        ) -> Response:
            instance = _cls()
            result = instance.handle(request, _next, **_opts)
            if inspect.isawaitable(result):
                return await result
            return result

        pipeline = _layer

    return pipeline


__all__ = [
    "ConfiguredMiddleware",
    "GlobalMiddlewareEntry",
    "HttpMiddleware",
    "Middleware",
    "MiddlewareConfig",
    "MiddlewareGroup",
    "MiddlewareSpec",
    "NextHandler",
    "ResolvedMiddleware",
    "build_middleware_pipeline",
]
