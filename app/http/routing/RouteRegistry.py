"""Centralized Laravel-inspired Route registry, nested route groups, and Route facade."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from contextvars import ContextVar
from types import ModuleType
from typing import Any

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.core.Inertia import Inertia
from app.exceptions.HttpExceptions import RoutingConfigurationException
from app.http.ResponseNegotiation import ResponseFormat
from app.http.controllers.Controller import Controller
from app.http.middleware.BuiltinMiddleware import (
    Authorize,
    ThrottleRequests,
    VerifySignature,
)
from app.http.routing.RouteDefinition import (
    ALL_HTTP_METHODS,
    Action,
    CONSTRAINT_ALPHA,
    CONSTRAINT_ALPHA_NUMERIC,
    CONSTRAINT_NUMBER,
    CONSTRAINT_ULID,
    CONSTRAINT_UUID,
    PendingResourceRegistration,
    ResourceAction,
    RouteDefinition,
    RouteGroupAttributes,
    _flatten_specs,
)
from app.support.RateLimiter import RateLimit

# Request-scoped current matched route metadata (set by LaravelAPIRoute / RequestContextMiddleware)
_current_route_var: ContextVar[dict[str, Any] | None] = ContextVar("http_current_route", default=None)
_current_request_var: ContextVar[Request | None] = ContextVar("http_current_request", default=None)


def set_current_route_context(request: Request | None, route_meta: dict[str, Any] | None) -> tuple[Any, Any]:
    req_token = _current_request_var.set(request)
    route_token = _current_route_var.set(route_meta)
    return req_token, route_token


def reset_current_route_context(tokens: tuple[Any, Any]) -> None:
    req_token, route_token = tokens
    _current_request_var.reset(req_token)
    _current_route_var.reset(route_token)


def get_current_route_meta() -> dict[str, Any] | None:
    return _current_route_var.get()


def get_current_request() -> Request | None:
    return _current_request_var.get()


class RouteRegistry:
    """Deferred route collection holding all routes, resources, patterns, and bindings."""

    def __init__(self) -> None:
        self.routes: list[RouteDefinition] = []
        self.pending_resources: list[PendingResourceRegistration] = []
        self.patterns: dict[str, str] = {}
        self.explicit_bindings: dict[str, Any] = {}
        self.fallback_route: RouteDefinition | None = None
        self._group_stack: list[RouteGroupAttributes] = []
        self._compiled_routes: list[Any] = []
        self._named_routes: dict[str, Any] = {}

    def reset(self) -> None:
        self.routes.clear()
        self.pending_resources.clear()
        self.patterns.clear()
        self.explicit_bindings.clear()
        self.fallback_route = None
        self._group_stack.clear()
        self._compiled_routes.clear()
        self._named_routes.clear()

    def current_group(self) -> RouteGroupAttributes:
        if not self._group_stack:
            return RouteGroupAttributes()
        return self._group_stack[-1]

    def push_group(self, attrs: RouteGroupAttributes) -> None:
        merged = self.current_group().merge(attrs) if self._group_stack else attrs
        self._group_stack.append(merged)

    def pop_group(self) -> None:
        if self._group_stack:
            self._group_stack.pop()

    def add_route(self, route: RouteDefinition) -> RouteDefinition:
        self.routes.append(route)
        return route

    def add_resource(self, registration: PendingResourceRegistration) -> PendingResourceRegistration:
        self.pending_resources.append(registration)
        return registration

    def set_fallback(self, route: RouteDefinition) -> RouteDefinition:
        self.fallback_route = route
        return route

    def register_compiled(self, compiled_routes: list[Any]) -> None:
        self._compiled_routes = list(compiled_routes)
        self._named_routes = {}
        for item in compiled_routes:
            name = getattr(item, "route_name", None)
            if name:
                self._named_routes[name] = item

    @property
    def compiled_routes(self) -> list[Any]:
        return list(self._compiled_routes)

    @property
    def named_routes(self) -> dict[str, Any]:
        return dict(self._named_routes)


class RouteGroupContext:
    """Context manager returned by `.group()` that pushes/pops group attributes cleanly."""

    def __init__(self, registry: RouteRegistry, attrs: RouteGroupAttributes) -> None:
        self._registry = registry
        self._attrs = attrs
        self._registrar: RouteRegistrar | None = None

    def __enter__(self) -> RouteRegistrar:
        self._registry.push_group(self._attrs)
        self._registrar = RouteRegistrar(self._registry)
        return self._registrar

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self._registry.pop_group()
        self._registrar = None


class RouteGroupBuilder:
    """Fluent builder for composing group attributes before calling `.group()`."""

    def __init__(self, registry: RouteRegistry, attrs: RouteGroupAttributes | None = None) -> None:
        self._registry = registry
        self._attrs = attrs or RouteGroupAttributes()

    def _clone(self, **updates: Any) -> RouteGroupBuilder:
        current = self._attrs
        next_attrs = RouteGroupAttributes(
            prefix=updates.get("prefix", current.prefix),
            name_prefix=updates.get("name_prefix", current.name_prefix),
            namespace=updates.get("namespace", current.namespace),
            middleware=updates.get("middleware", list(current.middleware)),
            without_middleware=updates.get("without_middleware", list(current.without_middleware)),
            controller=updates.get("controller", current.controller),
            domain=updates.get("domain", current.domain),
            where=updates.get("where", dict(current.where)),
            defaults=updates.get("defaults", dict(current.defaults)),
            tags=updates.get("tags", list(current.tags)),
            include_in_schema=updates.get("include_in_schema", current.include_in_schema),
            scope_bindings=updates.get("scope_bindings", current.scope_bindings),
            with_trashed=updates.get("with_trashed", current.with_trashed),
            response_format=updates.get("response_format", current.response_format),
        )
        return RouteGroupBuilder(self._registry, next_attrs)

    def namespace(self, package: ModuleType) -> RouteGroupBuilder:
        if not isinstance(package, ModuleType):
            raise RoutingConfigurationException(
                f"namespace() requires a Python package/module object, got {package!r}."
            )
        return self._clone(namespace=package)

    def response_format(self, fmt: ResponseFormat) -> RouteGroupBuilder:
        if not isinstance(fmt, ResponseFormat):
            raise RoutingConfigurationException(f"Expected ResponseFormat enum, got {fmt!r}")
        return self._clone(response_format=fmt)

    def without_scoped_bindings(self) -> RouteGroupBuilder:
        return self._clone(scope_bindings=False)

    def prefix(self, value: str) -> RouteGroupBuilder:
        combined = RouteGroupAttributes(prefix=self._attrs.prefix).merge(
            RouteGroupAttributes(prefix=value)
        ).prefix
        return self._clone(prefix=combined)

    def name_prefix(self, value: str) -> RouteGroupBuilder:
        return self._clone(name_prefix=f"{self._attrs.name_prefix}{value}")

    def name(self, value: str) -> RouteGroupBuilder:
        return self.name_prefix(value)

    def middleware(self, *items: Any) -> RouteGroupBuilder:
        return self._clone(middleware=[*self._attrs.middleware, *_flatten_specs(items)])

    def without_middleware(self, *items: Any) -> RouteGroupBuilder:
        return self._clone(
            without_middleware=[*self._attrs.without_middleware, *_flatten_specs(items)]
        )

    def controller(self, controller_cls: type[Controller]) -> RouteGroupBuilder:
        if not (isinstance(controller_cls, type) and issubclass(controller_cls, Controller)):
            raise RoutingConfigurationException(
                f"controller() requires a Controller subclass, got {controller_cls!r}."
            )
        return self._clone(controller=controller_cls)

    def domain(self, value: str) -> RouteGroupBuilder:
        return self._clone(domain=value.strip().lower())

    def where(self, param: str | dict[str, str], pattern: str | None = None) -> RouteGroupBuilder:
        merged = dict(self._attrs.where)
        if isinstance(param, dict):
            merged.update(param)
        elif pattern is not None:
            merged[param] = pattern
        else:
            raise ValueError("where() requires either a dict or (param, pattern)")
        return self._clone(where=merged)

    def where_number(self, *params: str) -> RouteGroupBuilder:
        return self.where({str(p): CONSTRAINT_NUMBER for p in _flatten_specs(params)})

    def where_alpha(self, *params: str) -> RouteGroupBuilder:
        return self.where({str(p): CONSTRAINT_ALPHA for p in _flatten_specs(params)})

    def where_alpha_numeric(self, *params: str) -> RouteGroupBuilder:
        return self.where({str(p): CONSTRAINT_ALPHA_NUMERIC for p in _flatten_specs(params)})

    def where_uuid(self, *params: str) -> RouteGroupBuilder:
        return self.where({str(p): CONSTRAINT_UUID for p in _flatten_specs(params)})

    def where_ulid(self, *params: str) -> RouteGroupBuilder:
        return self.where({str(p): CONSTRAINT_ULID for p in _flatten_specs(params)})

    def where_in(self, param: str, values: Iterable[str]) -> RouteGroupBuilder:
        import re

        escaped = [re.escape(str(v)) for v in values]
        if not escaped:
            raise ValueError("where_in() requires at least one value")
        return self.where(param, "(?:" + "|".join(escaped) + ")")

    def defaults(self, **kwargs: Any) -> RouteGroupBuilder:
        return self._clone(defaults={**self._attrs.defaults, **kwargs})

    def tags(self, *tags: str) -> RouteGroupBuilder:
        existing = list(self._attrs.tags)
        for tag in _flatten_specs(tags):
            if str(tag) not in existing:
                existing.append(str(tag))
        return self._clone(tags=existing)

    def can(self, policy_method: Callable[..., Any], *, param: str | None = None) -> RouteGroupBuilder:
        if not callable(policy_method):
            raise RoutingConfigurationException(
                f"can() requires a direct policy method or gate callable, got {policy_method!r}."
            )
        return self.middleware(Authorize.with_options(policy_method=policy_method, param=param))

    def throttle(
        self,
        limiter: RateLimit | None = None,
        *,
        limit: int | None = None,
        minutes: int = 1,
    ) -> RouteGroupBuilder:
        if limiter is not None and not isinstance(limiter, RateLimit):
            raise RoutingConfigurationException(
                f"throttle() requires a RateLimit enum or limit=/minutes= kwargs, got {limiter!r}."
            )
        return self.middleware(ThrottleRequests.with_options(limiter=limiter, limit=limit, minutes=minutes))

    def signed(self) -> RouteGroupBuilder:
        return self.middleware(VerifySignature)

    def temporary_signed(self) -> RouteGroupBuilder:
        return self.middleware(VerifySignature.with_options(temporary=True))

    def include_in_schema(self, flag: bool) -> RouteGroupBuilder:
        return self._clone(include_in_schema=flag)

    def scope_bindings(self, flag: bool = True) -> RouteGroupBuilder:
        return self._clone(scope_bindings=flag)

    def with_trashed(self, flag: bool = True) -> RouteGroupBuilder:
        return self._clone(with_trashed=flag)

    def group(self) -> RouteGroupContext:
        return RouteGroupContext(self._registry, self._attrs)


class RouteRegistrar:
    """Route declaration API shared by the global `Route` facade and yielded group registrars."""

    def __init__(self, registry: RouteRegistry) -> None:
        self._registry = registry

    @property
    def registry(self) -> RouteRegistry:
        return self._registry

    def _create_route(
        self,
        methods: Sequence[str],
        uri: str,
        action: Any,
        *,
        kind: str = "http",
        status_code: int | None = None,
        response_model: Any = None,
        has_response_model: bool = False,
        include_in_schema: bool | None = None,
        tags: Sequence[str] | None = None,
        dependencies: Sequence[Any] | None = None,
        summary: str | None = None,
        description: str | None = None,
        response_class: Any = None,
        extra_meta: dict[str, Any] | None = None,
    ) -> RouteDefinition:
        grp = self._registry.current_group()
        merged_tags = list(grp.tags)
        if tags:
            for t in tags:
                if t not in merged_tags:
                    merged_tags.append(t)

        route = RouteDefinition(
            methods=tuple(m.upper() for m in methods),
            uri=uri,
            action=action,
            kind=kind,
            prefix_value=grp.prefix,
            name_prefix_value=grp.name_prefix,
            namespace_module=grp.namespace,
            controller_cls=grp.controller,
            middlewares=list(grp.middleware),
            excluded_middlewares=list(grp.without_middleware),
            domain_pattern=grp.domain,
            default_params=dict(grp.defaults),
            wheres=dict(grp.where),
            route_tags=merged_tags,
            status_code_value=status_code,
            response_model_value=response_model,
            has_response_model=has_response_model,
            response_class_value=response_class,
            include_in_schema_value=(
                grp.include_in_schema if include_in_schema is None else include_in_schema
            ),
            summary_value=summary,
            description_value=description,
            scope_bindings_value=grp.scope_bindings,
            with_trashed_value=grp.with_trashed,
            response_format_value=grp.response_format,
            dependencies_value=list(dependencies or []),
            extra_meta=dict(extra_meta or {}),
        )
        if kind == "fallback":
            return self._registry.set_fallback(route)
        return self._registry.add_route(route)

    # ------------------------------------------------------------------
    # HTTP Verb Methods
    # ------------------------------------------------------------------
    def get(self, uri: str, action: Any, **kwargs: Any) -> RouteDefinition:
        return self._create_route(("GET",), uri, action, **kwargs)

    def post(self, uri: str, action: Any, **kwargs: Any) -> RouteDefinition:
        return self._create_route(("POST",), uri, action, **kwargs)

    def put(self, uri: str, action: Any, **kwargs: Any) -> RouteDefinition:
        return self._create_route(("PUT",), uri, action, **kwargs)

    def patch(self, uri: str, action: Any, **kwargs: Any) -> RouteDefinition:
        return self._create_route(("PATCH",), uri, action, **kwargs)

    def delete(self, uri: str, action: Any, **kwargs: Any) -> RouteDefinition:
        return self._create_route(("DELETE",), uri, action, **kwargs)

    def head(self, uri: str, action: Any, **kwargs: Any) -> RouteDefinition:
        return self._create_route(("HEAD",), uri, action, **kwargs)

    def options(self, uri: str, action: Any, **kwargs: Any) -> RouteDefinition:
        return self._create_route(("OPTIONS",), uri, action, **kwargs)

    def any(self, uri: str, action: Any, **kwargs: Any) -> RouteDefinition:
        return self._create_route(ALL_HTTP_METHODS, uri, action, **kwargs)

    def match(self, methods: Sequence[str], uri: str, action: Any, **kwargs: Any) -> RouteDefinition:
        return self._create_route(methods, uri, action, **kwargs)

    # ------------------------------------------------------------------
    # Special Routes
    # ------------------------------------------------------------------
    def redirect(self, uri: str, destination: str, status: int = 302) -> RouteDefinition:
        def _redirect_handler() -> RedirectResponse:
            return RedirectResponse(url=destination, status_code=status)

        _redirect_handler.__name__ = f"redirect_{uri.strip('/').replace('/', '_') or 'root'}"
        return self._create_route(
            ("GET",),
            uri,
            _redirect_handler,
            include_in_schema=False,
            extra_meta={"redirect_to": destination, "redirect_status": status},
        )

    def permanent_redirect(self, uri: str, destination: str) -> RouteDefinition:
        return self.redirect(uri, destination, status=301)

    def view(
        self,
        uri: str,
        content_or_template: str | Callable[..., str],
        data: dict[str, Any] | None = None,
        status: int = 200,
    ) -> RouteDefinition:
        def _view_handler(request: Request) -> HTMLResponse:
            context = {**(data or {}), **dict(request.path_params)}
            if callable(content_or_template):
                html_text = content_or_template(request, context)
            else:
                html_text = content_or_template.format(**context) if context else content_or_template
            return HTMLResponse(content=html_text, status_code=status)

        _view_handler.__name__ = f"view_{uri.strip('/').replace('/', '_') or 'root'}"
        return self._create_route(("GET",), uri, _view_handler, include_in_schema=False)

    def inertia(
        self,
        uri: str,
        component: str,
        props: dict[str, Any] | Callable[[Request], dict[str, Any]] | None = None,
        *,
        title: str | None = None,
    ) -> RouteDefinition:
        def _inertia_handler(request: Request) -> Response:
            resolved_props: dict[str, Any] = {}
            if callable(props):
                resolved_props.update(props(request))
            elif isinstance(props, dict):
                resolved_props.update(props)
            if request.path_params:
                for key, val in request.path_params.items():
                    resolved_props.setdefault(key, val)
            return Inertia.render(request, component, resolved_props, title=title)

        _inertia_handler.__name__ = f"inertia_{component.replace('/', '_')}"
        return self._create_route(
            ("GET",),
            uri,
            _inertia_handler,
            include_in_schema=False,
            extra_meta={"inertia_component": component},
        )

    def fallback(self, action: Any) -> RouteDefinition:
        return self._create_route(
            ("GET", "HEAD"),
            "/{fallback_path:path}",
            action,
            kind="fallback",
            include_in_schema=False,
        )

    def websocket(self, uri: str, action: Any, **kwargs: Any) -> RouteDefinition:
        return self._create_route(
            ("WEBSOCKET",),
            uri,
            action,
            kind="websocket",
            include_in_schema=False,
            **kwargs,
        )

    # ------------------------------------------------------------------
    # Resource Routing
    # ------------------------------------------------------------------
    def resource(self, name: str, controller: Any) -> PendingResourceRegistration:
        reg = PendingResourceRegistration(
            name,
            controller,
            self._registry.current_group(),
            api_only=False,
            singleton=False,
        )
        return self._registry.add_resource(reg)

    def resources(self, mapping: Mapping[str, Any]) -> list[PendingResourceRegistration]:
        return [self.resource(name, ctrl) for name, ctrl in mapping.items()]

    def api_resource(self, name: str, controller: Any) -> PendingResourceRegistration:
        reg = PendingResourceRegistration(
            name,
            controller,
            self._registry.current_group(),
            api_only=True,
            singleton=False,
        )
        return self._registry.add_resource(reg)

    def api_resources(self, mapping: Mapping[str, Any]) -> list[PendingResourceRegistration]:
        return [self.api_resource(name, ctrl) for name, ctrl in mapping.items()]

    def singleton(self, name: str, controller: Any) -> PendingResourceRegistration:
        reg = PendingResourceRegistration(
            name,
            controller,
            self._registry.current_group(),
            api_only=False,
            singleton=True,
        )
        return self._registry.add_resource(reg)

    def singletons(self, mapping: Mapping[str, Any]) -> list[PendingResourceRegistration]:
        return [self.singleton(name, ctrl) for name, ctrl in mapping.items()]

    def api_singleton(self, name: str, controller: Any) -> PendingResourceRegistration:
        reg = PendingResourceRegistration(
            name,
            controller,
            self._registry.current_group(),
            api_only=True,
            singleton=True,
        )
        return self._registry.add_resource(reg)

    def api_singletons(self, mapping: Mapping[str, Any]) -> list[PendingResourceRegistration]:
        return [self.api_singleton(name, ctrl) for name, ctrl in mapping.items()]

    # ------------------------------------------------------------------
    # Group Builders
    # ------------------------------------------------------------------
    def namespace(self, package: ModuleType) -> RouteGroupBuilder:
        return RouteGroupBuilder(self._registry).namespace(package)

    def response_format(self, fmt: ResponseFormat) -> RouteGroupBuilder:
        return RouteGroupBuilder(self._registry).response_format(fmt)

    def without_scoped_bindings(self) -> RouteGroupBuilder:
        return RouteGroupBuilder(self._registry).without_scoped_bindings()

    def prefix(self, value: str) -> RouteGroupBuilder:
        return RouteGroupBuilder(self._registry).prefix(value)

    def name_prefix(self, value: str) -> RouteGroupBuilder:
        return RouteGroupBuilder(self._registry).name_prefix(value)

    def name(self, value: str) -> RouteGroupBuilder:
        return RouteGroupBuilder(self._registry).name_prefix(value)

    def middleware(self, *items: Any) -> RouteGroupBuilder:
        return RouteGroupBuilder(self._registry).middleware(*items)

    def without_middleware(self, *items: Any) -> RouteGroupBuilder:
        return RouteGroupBuilder(self._registry).without_middleware(*items)

    def controller(self, controller_cls: Any) -> RouteGroupBuilder:
        return RouteGroupBuilder(self._registry).controller(controller_cls)

    def domain(self, value: str) -> RouteGroupBuilder:
        return RouteGroupBuilder(self._registry).domain(value)

    def where(self, param: str | dict[str, str], pattern: str | None = None) -> RouteGroupBuilder:
        return RouteGroupBuilder(self._registry).where(param, pattern)

    def defaults(self, **kwargs: Any) -> RouteGroupBuilder:
        return RouteGroupBuilder(self._registry).defaults(**kwargs)

    def tags(self, *tags: str) -> RouteGroupBuilder:
        return RouteGroupBuilder(self._registry).tags(*tags)

    def can(self, policy_method: Callable[..., Any], *, param: str | None = None) -> RouteGroupBuilder:
        return RouteGroupBuilder(self._registry).can(policy_method, param=param)

    def throttle(
        self,
        limiter: RateLimit | None = None,
        *,
        limit: int | None = None,
        minutes: int = 1,
    ) -> RouteGroupBuilder:
        return RouteGroupBuilder(self._registry).throttle(limiter, limit=limit, minutes=minutes)

    def include_in_schema(self, flag: bool) -> RouteGroupBuilder:
        return RouteGroupBuilder(self._registry).include_in_schema(flag)

    def scope_bindings(self, flag: bool = True) -> RouteGroupBuilder:
        return RouteGroupBuilder(self._registry).scope_bindings(flag)

    def group(self) -> RouteGroupContext:
        return RouteGroupBuilder(self._registry).group()

    # ------------------------------------------------------------------
    # Global Patterns & Model Bindings
    # ------------------------------------------------------------------
    def pattern(self, param: str, regex: str) -> None:
        self._registry.patterns[param] = regex

    def bind(self, param: str, resolver: Callable[..., Any]) -> None:
        self._registry.explicit_bindings[param] = resolver

    def model(
        self,
        param: str,
        model_cls: type,
        *,
        key: str | None = None,
        missing: Callable[..., Any] | None = None,
    ) -> None:
        self._registry.explicit_bindings[param] = {
            "model": model_cls,
            "key": key,
            "missing": missing,
        }

    # ------------------------------------------------------------------
    # Inspection Helpers
    # ------------------------------------------------------------------
    def has(self, route_name: str) -> bool:
        return route_name in self._registry.named_routes

    def current(self) -> dict[str, Any] | None:
        return get_current_route_meta()

    def current_route_name(self) -> str | None:
        meta = get_current_route_meta()
        return meta.get("name") if meta else None

    def is_(self, *patterns: str) -> bool:
        import fnmatch

        current = self.current_route_name()
        if not current:
            return False
        return any(fnmatch.fnmatch(current, pat) for pat in patterns)

    def reset(self) -> None:
        self._registry.reset()


_default_registry = RouteRegistry()
Route = RouteRegistrar(_default_registry)


def get_default_registry() -> RouteRegistry:
    return _default_registry


__all__ = [
    "Route",
    "RouteGroupBuilder",
    "RouteGroupContext",
    "RouteRegistrar",
    "RouteRegistry",
    "get_current_request",
    "get_current_route_meta",
    "get_default_registry",
    "reset_current_route_context",
    "set_current_route_context",
]
