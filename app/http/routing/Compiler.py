"""Deferred Route Compiler: validates, orders, and compiles RouteDefinitions into FastAPI."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.datastructures import Default
from fastapi.routing import APIRoute
from starlette.routing import Match
from starlette.types import Scope

from app.exceptions.HttpExceptions import (
    DuplicateRouteException,
    DuplicateRouteNameException,
    RoutingConfigurationException,
)
from app.http.middleware.Pipeline import (
    MiddlewareConfig,
    ResolvedMiddleware,
    build_middleware_pipeline,
)
from app.http.routing.ModelBinding import (
    ModelBindingSpec,
    adapt_endpoint_for_bindings,
    extract_binding_specs,
)
from app.http.routing.RouteDefinition import (
    RouteDefinition,
    expand_optional_paths,
    extract_controller_middleware,
    parse_route_parameters,
)
from app.http.routing.RouteRegistry import (
    RouteRegistry,
    reset_current_route_context,
    set_current_route_context,
)

_PARAM_NAME_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)(?::[^}]+)?\}")
_NORMALIZE_PARAM_RE = re.compile(r"\{[^}]+\}")

FALLBACK_RESERVED_PREFIXES = (
    "/api",
    "/webhooks",
    "/storage",
    "/docs",
    "/redoc",
    "/openapi.json",
)


def _compile_domain_regex(domain_pattern: str) -> re.Pattern[str]:
    """Compile a domain pattern like `{account}.example.com` into a host regex."""
    escaped_parts: list[str] = []
    pos = 0
    for match in re.finditer(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", domain_pattern):
        escaped_parts.append(re.escape(domain_pattern[pos : match.start()]))
        param = match.group(1)
        escaped_parts.append(f"(?P<{param}>[^.]+)")
        pos = match.end()
    escaped_parts.append(re.escape(domain_pattern[pos:]))
    return re.compile("^" + "".join(escaped_parts) + "$", re.IGNORECASE)


def _extract_host(scope: Scope) -> str:
    for raw_key, raw_val in scope.get("headers") or ():
        if raw_key.lower() == b"host":
            host = raw_val.decode("latin1").strip().lower()
            if ":" in host and not host.startswith("["):
                host = host.split(":", 1)[0]
            return host
    server = scope.get("server")
    if server and isinstance(server, (tuple, list)) and server[0]:
        return str(server[0]).lower()
    return ""


def _route_sort_key(item: CompiledRouteInfo) -> tuple[int, int, int, int, int]:
    """Sort routes so static paths match before dynamic paths, constrained before unconstrained,
    and fallback routes always last.
    """
    if item.kind == "fallback":
        return (2, 0, 0, 0, item.registration_index)
    if item.kind == "websocket":
        return (0, 0, 0, 0, item.registration_index)

    segments = [seg for seg in item.uri.strip("/").split("/") if seg]
    has_catchall = any(":path}" in seg for seg in segments)
    dynamic_count = sum(1 for seg in segments if "{" in seg)
    constraint_count = len(item.wheres)
    # 0 = normal routes, 1 = catchall routes, 2 = fallback
    tier = 1 if has_catchall else 0
    # More static segments / fewer dynamic params first; constrained before unconstrained
    return (tier, dynamic_count, -constraint_count, -len(segments), item.registration_index)


def _handler_qualname(handler: Any) -> str:
    module = getattr(handler, "__module__", "")
    qual = getattr(handler, "__qualname__", getattr(handler, "__name__", repr(handler)))
    return f"{module}:{qual}" if module else qual


@dataclass
class CompiledRouteInfo:
    """Introspectable metadata for every compiled route."""

    methods: tuple[str, ...]
    uri: str
    fastapi_path: str
    route_name: str | None
    kind: str
    domain: str | None
    wheres: dict[str, str]
    defaults: dict[str, Any]
    binding_keys: dict[str, str]
    binding_specs: dict[str, ModelBindingSpec]
    middleware: list[ResolvedMiddleware]
    tags: list[str]
    handler_name: str
    include_in_schema: bool
    deprecated: bool
    scope_bindings: bool
    with_trashed: bool
    registration_index: int
    response_format: Any = None
    extra_meta: dict[str, Any] = field(default_factory=dict)

    def to_manifest_entry(self) -> dict[str, Any]:
        params = _PARAM_NAME_RE.findall(self.fastapi_path)
        if self.domain:
            domain_params = re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", self.domain)
            params = [*domain_params, *[p for p in params if p not in domain_params]]
        return {
            "name": self.route_name,
            "uri": self.fastapi_path,
            "methods": list(self.methods),
            "domain": self.domain,
            "parameters": params,
            "wheres": dict(self.wheres),
            "defaults": dict(self.defaults),
            "middleware": [m.name for m in self.middleware],
            "tags": list(self.tags),
            "handler": self.handler_name,
            "kind": self.kind,
        }


class LaravelAPIRoute(APIRoute):
    """FastAPI APIRoute extension supporting domain routing, regex matching constraints,
    fallback boundary guards, and true before/after route middleware pipelines.
    """

    def __init__(
        self,
        *args: Any,
        route_info: CompiledRouteInfo,
        missing_callback: Callable[..., Any] | None = None,
        **kwargs: Any,
    ) -> None:
        self.route_info = route_info
        self.missing_callback = missing_callback
        self._domain_regex = (
            _compile_domain_regex(route_info.domain) if route_info.domain else None
        )
        self._compiled_wheres: dict[str, re.Pattern[str]] = {
            param: re.compile(f"^(?:{pattern})$")
            for param, pattern in route_info.wheres.items()
        }
        super().__init__(*args, **kwargs)

    def matches(self, scope: Scope) -> tuple[Match, Scope]:
        # Fallback routes must NEVER intercept reserved system/API/storage/WebSocket prefixes
        if self.route_info.kind == "fallback":
            if scope.get("type") != "http":
                return Match.NONE, {}
            path = scope.get("path", "")
            for prefix in FALLBACK_RESERVED_PREFIXES:
                if path == prefix or path.startswith(prefix + "/"):
                    return Match.NONE, {}

        # Domain / subdomain matching
        domain_params: dict[str, Any] = {}
        if self._domain_regex is not None:
            host = _extract_host(scope)
            domain_match = self._domain_regex.match(host)
            if not domain_match:
                return Match.NONE, {}
            domain_params = domain_match.groupdict()

        match, child_scope = super().matches(scope)
        if match == Match.NONE:
            return Match.NONE, {}

        # Route parameter regex constraints participate in actual route matching
        path_params = dict(child_scope.get("path_params") or {})
        if domain_params:
            path_params.update(domain_params)
            child_scope["path_params"] = path_params

        if self._compiled_wheres:
            for param_name, regex in self._compiled_wheres.items():
                if param_name in path_params:
                    val = str(path_params[param_name])
                    if regex.match(val) is None:
                        return Match.NONE, {}

        return match, child_scope

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        base_handler = super().get_route_handler()
        pipeline = build_middleware_pipeline(self.route_info.middleware, base_handler)
        info = self.route_info
        missing_cb = self.missing_callback

        async def _laravel_route_handler(request: Request) -> Response:
            route_meta = {
                "name": info.route_name,
                "uri": info.fastapi_path,
                "methods": info.methods,
                "domain": info.domain,
                "params": dict(request.path_params),
                "middleware": [m.name for m in info.middleware],
                "kind": info.kind,
            }
            request.state.route_meta = route_meta
            request.state.route_info = info
            request.state.route_binding_specs = info.binding_specs
            request.state.route_scoped_bindings = info.scope_bindings
            request.state.route_missing_callback = missing_cb
            if info.response_format is not None:
                request.state.response_format = info.response_format
            if not hasattr(request.state, "route_bindings"):
                request.state.route_bindings = {}

            tokens = set_current_route_context(request, route_meta)
            try:
                return await pipeline(request)
            finally:
                reset_current_route_context(tokens)

        return _laravel_route_handler


def _duplicate_key(domain: str | None, method: str, fastapi_path: str) -> tuple[str, str, str]:
    normalized_path = _NORMALIZE_PARAM_RE.sub("{}", fastapi_path).rstrip("/") or "/"
    return ((domain or "").lower(), method.upper(), normalized_path)


class RouteCompiler:
    """Validates and compiles a `RouteRegistry` into a FastAPI application or APIRouter."""

    def __init__(
        self,
        registry: RouteRegistry,
        middleware_config: MiddlewareConfig,
    ) -> None:
        self.registry = registry
        self.middleware_config = middleware_config

    def compile(
        self,
        target: FastAPI | APIRouter,
        *,
        preserve_order: bool = False,
    ) -> list[CompiledRouteInfo]:
        # 1. Collect all explicit routes + expanded resource routes
        all_defs: list[RouteDefinition] = list(self.registry.routes)
        for pending in self.registry.pending_resources:
            all_defs.extend(pending.expand())
        if self.registry.fallback_route is not None:
            all_defs.append(self.registry.fallback_route)

        compiled_entries: list[tuple[CompiledRouteInfo, Callable[..., Any], RouteDefinition]] = []
        seen_method_paths: dict[tuple[str, str, str], CompiledRouteInfo] = {}
        seen_names: dict[str, CompiledRouteInfo] = {}
        reg_index = 0

        for route_def in all_defs:
            handler, resolved_ctrl_cls, action_name = route_def.resolve_handler()
            ctrl_mw, ctrl_excl = extract_controller_middleware(
                resolved_ctrl_cls or route_def.controller_cls,
                action_name,
            )

            # Expand optional parameters like `/posts/{id?}` into concrete paths
            variants = expand_optional_paths(route_def.full_uri)
            for variant_idx, (concrete_uri, omitted_params) in enumerate(variants):
                fastapi_path, binding_keys, _ = parse_route_parameters(concrete_uri)
                path_params = _PARAM_NAME_RE.findall(fastapi_path)

                # Merge global patterns -> route/group wheres
                merged_wheres: dict[str, str] = {}
                for param in path_params:
                    if param in self.registry.patterns:
                        merged_wheres[param] = self.registry.patterns[param]
                if route_def.domain_pattern:
                    for d_param in re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", route_def.domain_pattern):
                        if d_param in self.registry.patterns:
                            merged_wheres[d_param] = self.registry.patterns[d_param]
                merged_wheres.update(route_def.wheres)

                # Validate where patterns compile cleanly
                for param_name, pattern in merged_wheres.items():
                    try:
                        re.compile(pattern)
                    except re.error as exc:
                        raise RoutingConfigurationException(
                            f"Invalid regex constraint for parameter '{param_name}' on '{fastapi_path}': {exc}"
                        ) from exc

                # Duplicate route detection (when constraints differ on the same path, allow disambiguation)
                if route_def.kind != "fallback":
                    constraint_sig = tuple(sorted(merged_wheres.items()))
                    for method in route_def.methods:
                        dup_key = (*_duplicate_key(route_def.domain_pattern, method, fastapi_path), str(constraint_sig))
                        if dup_key in seen_method_paths:
                            existing = seen_method_paths[dup_key]
                            raise DuplicateRouteException(
                                f"Duplicate route detected for {method} {fastapi_path} "
                                f"(already registered by {existing.handler_name})."
                            )

                # Unique route names (only primary variant gets the route name for optional param routes)
                full_name = route_def.full_name if variant_idx == 0 else None
                if full_name:
                    if full_name in seen_names:
                        raise DuplicateRouteNameException(
                            f"Duplicate route name '{full_name}' "
                            f"(paths: '{seen_names[full_name].fastapi_path}' and '{fastapi_path}')."
                        )

                # Extract model binding specs
                binding_specs = extract_binding_specs(
                    handler,
                    path_params,
                    binding_keys,
                    self.registry.explicit_bindings,
                    with_trashed=route_def.with_trashed_value,
                    missing_callback=route_def.missing_callback,
                )

                # Auto-enable scoped bindings when custom binding key is used on a child model
                scoped_bindings = (
                    route_def.scope_bindings_value
                    if route_def.scope_bindings_value is not None
                    else (len(binding_specs) > 1 and bool(binding_keys))
                )

                # Resolve middleware stack
                all_mw_specs = [*route_def.middlewares, *ctrl_mw]
                all_excl_specs = [*route_def.excluded_middlewares, *ctrl_excl]
                resolved_mw = (
                    self.middleware_config.resolve(all_mw_specs, excluded=all_excl_specs)
                    if route_def.kind != "websocket"
                    else []
                )

                # Adapt endpoint signature for SQLAlchemy model bindings, domain params, and omitted optional params
                domain_param_names = (
                    tuple(re.findall(r"\{([A-Za-z_][A-Za-z0-9_]*)\}", route_def.domain_pattern))
                    if route_def.domain_pattern
                    else ()
                )
                adapted_handler = (
                    adapt_endpoint_for_bindings(
                        handler,
                        binding_specs,
                        route_def.default_params,
                        omitted_params=omitted_params,
                        domain_params=domain_param_names,
                    )
                    if route_def.kind != "websocket"
                    else handler
                )

                info = CompiledRouteInfo(
                    methods=route_def.methods,
                    uri=concrete_uri,
                    fastapi_path=fastapi_path,
                    route_name=full_name,
                    kind=route_def.kind,
                    domain=route_def.domain_pattern,
                    wheres=merged_wheres,
                    defaults=dict(route_def.default_params),
                    binding_keys=binding_keys,
                    binding_specs=binding_specs,
                    middleware=resolved_mw,
                    tags=list(route_def.route_tags),
                    handler_name=_handler_qualname(handler),
                    include_in_schema=route_def.include_in_schema_value,
                    deprecated=route_def.is_deprecated,
                    scope_bindings=bool(scoped_bindings),
                    with_trashed=route_def.with_trashed_value,
                    registration_index=reg_index,
                    response_format=route_def.response_format_value,
                    extra_meta=dict(route_def.extra_meta),
                )
                reg_index += 1

                if route_def.kind != "fallback":
                    constraint_sig = tuple(sorted(merged_wheres.items()))
                    for method in route_def.methods:
                        dup_key = (*_duplicate_key(route_def.domain_pattern, method, fastapi_path), str(constraint_sig))
                        seen_method_paths[dup_key] = info
                if full_name:
                    seen_names[full_name] = info

                compiled_entries.append((info, adapted_handler, route_def))

        # 2. Order routes deterministically (static -> dynamic -> catchall -> fallback)
        if not preserve_order:
            compiled_entries.sort(key=lambda pair: _route_sort_key(pair[0]))

        # 3. Register compiled routes on FastAPI / APIRouter
        compiled_infos: list[CompiledRouteInfo] = []
        for info, adapted_handler, route_def in compiled_entries:
            compiled_infos.append(info)
            if info.kind == "websocket":
                target.add_api_websocket_route(
                    info.fastapi_path,
                    adapted_handler,
                    name=info.route_name,
                    dependencies=route_def.dependencies_value or None,
                )
                continue

            # Create a bound LaravelAPIRoute subclass carrying this route's metadata
            def _make_route_class(
                _info: CompiledRouteInfo = info,
                _missing: Callable[..., Any] | None = route_def.missing_callback,
            ) -> type[LaravelAPIRoute]:
                class _BoundLaravelRoute(LaravelAPIRoute):
                    def __init__(self, *args: Any, **kwargs: Any) -> None:
                        super().__init__(
                            *args,
                            route_info=_info,
                            missing_callback=_missing,
                            **kwargs,
                        )

                return _BoundLaravelRoute

            add_kwargs: dict[str, Any] = {
                "methods": list(info.methods),
                "name": info.route_name,
                "tags": info.tags or None,
                "deprecated": info.deprecated or None,
                "include_in_schema": info.include_in_schema,
                "summary": route_def.summary_value,
                "description": route_def.description_value,
                "dependencies": route_def.dependencies_value or None,
                "responses": route_def.responses_value,
                "operation_id": route_def.operation_id_value,
                "openapi_extra": route_def.openapi_extra_value,
                "response_model_include": route_def.response_model_include_value,
                "response_model_exclude": route_def.response_model_exclude_value,
                "response_model_by_alias": route_def.response_model_by_alias_value,
                "response_model_exclude_unset": route_def.response_model_exclude_unset_value,
                "response_model_exclude_defaults": route_def.response_model_exclude_defaults_value,
                "response_model_exclude_none": route_def.response_model_exclude_none_value,
                "route_class_override": _make_route_class(),
            }
            if route_def.status_code_value is not None:
                add_kwargs["status_code"] = route_def.status_code_value
            if route_def.has_response_model:
                add_kwargs["response_model"] = route_def.response_model_value
            else:
                add_kwargs["response_model"] = Default(None)
            if route_def.response_class_value is not None:
                add_kwargs["response_class"] = route_def.response_class_value

            if isinstance(target, FastAPI):
                target.router.add_api_route(info.fastapi_path, adapted_handler, **add_kwargs)
            else:
                target.add_api_route(info.fastapi_path, adapted_handler, **add_kwargs)

        self.registry.register_compiled(compiled_infos)
        return compiled_infos


# ------------------------------------------------------------------
# Safe JSON Route Manifest & Cache (never pickles Python callables)
# ------------------------------------------------------------------
def export_route_manifest(compiled_routes: list[CompiledRouteInfo]) -> dict[str, Any]:
    """Export a JSON-serializable route manifest (used by Ziggy TS generator & route:cache)."""
    named: dict[str, dict[str, Any]] = {}
    entries: list[dict[str, Any]] = []
    for info in compiled_routes:
        entry = info.to_manifest_entry()
        entries.append(entry)
        if info.route_name:
            named[info.route_name] = {
                "uri": info.fastapi_path,
                "methods": list(info.methods),
                "domain": info.domain,
                "parameters": entry["parameters"],
                "defaults": entry["defaults"],
                "wheres": entry["wheres"],
            }
    return {
        "version": 1,
        "count": len(entries),
        "named": named,
        "routes": entries,
    }


def route_cache_path(storage_root: Path | None = None) -> Path:
    if storage_root is None:
        from app.core.Config import settings

        storage_root = settings().storage_path
    return (storage_root / "cache" / "routes.json").resolve()


def write_route_cache(compiled_routes: list[CompiledRouteInfo], path: Path | None = None) -> Path:
    target = path or route_cache_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    manifest = export_route_manifest(compiled_routes)
    target.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return target


def read_route_cache(path: Path | None = None) -> dict[str, Any] | None:
    target = path or route_cache_path()
    if not target.is_file():
        return None
    return json.loads(target.read_text(encoding="utf-8"))


def clear_route_cache(path: Path | None = None) -> bool:
    target = path or route_cache_path()
    if target.is_file():
        target.unlink()
        return True
    return False


__all__ = [
    "CompiledRouteInfo",
    "FALLBACK_RESERVED_PREFIXES",
    "LaravelAPIRoute",
    "RouteCompiler",
    "clear_route_cache",
    "export_route_manifest",
    "read_route_cache",
    "route_cache_path",
    "write_route_cache",
]
