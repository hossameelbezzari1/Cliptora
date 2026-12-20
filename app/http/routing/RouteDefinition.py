"""Deferred typed route definitions, OOP Action resolver, constraints, groups, and resources."""

from __future__ import annotations

import inspect
import re
import typing
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from enum import Enum
from types import ModuleType
from typing import Any

from app.exceptions.HttpExceptions import RoutingConfigurationException
from app.http.ResponseNegotiation import ResponseFormat
from app.http.controllers.Controller import Controller
from app.http.middleware.BuiltinMiddleware import (
    Authorize,
    ThrottleRequests,
    VerifySignature,
)
from app.support.RateLimiter import RateLimit

ALL_HTTP_METHODS = ("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS")

CONSTRAINT_NUMBER = r"[0-9]+"
CONSTRAINT_ALPHA = r"[A-Za-z]+"
CONSTRAINT_ALPHA_NUMERIC = r"[A-Za-z0-9]+"
CONSTRAINT_UUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
CONSTRAINT_ULID = r"[0-9A-HJKMNP-TV-Za-hjkmnp-tv-z]{26}"

_SEGMENT_PARAM_RE = re.compile(
    r"\{(?P<name>[A-Za-z_][A-Za-z0-9_]*)(?::(?P<modifier>[A-Za-z0-9_]+))?(?P<optional>\?)?\}"
)
_STARLETTE_CONVERTERS = {"str", "int", "float", "uuid", "path"}


class ResourceAction(str, Enum):
    """Typed CRUD resource actions."""

    INDEX = "index"
    CREATE = "create"
    STORE = "store"
    SHOW = "show"
    EDIT = "edit"
    UPDATE = "update"
    DESTROY = "destroy"


@dataclass(frozen=True)
class Action:
    """Type-safe OOP controller action reference (`Action(ProjectsController, ProjectsController.index)`).

    Validates controller inheritance (`issubclass(..., Controller)`) and method ownership,
    and compiles into a request-scoped FastAPI endpoint preserving signatures, DI, async,
    and OpenAPI metadata.
    """

    controller: type[Controller]
    method: Callable[..., Any]

    def __post_init__(self) -> None:
        if not (isinstance(self.controller, type) and issubclass(self.controller, Controller)):
            raise RoutingConfigurationException(
                f"Action controller must be a subclass of Controller, got {self.controller!r}."
            )
        if not callable(self.method):
            raise RoutingConfigurationException(
                f"Action method must be callable, got {self.method!r}."
            )
        raw_fn = getattr(self.method, "__func__", self.method)
        method_name = getattr(raw_fn, "__name__", None)
        if not method_name:
            raise RoutingConfigurationException(
                f"Action method on {self.controller.__name__} must be a named method."
            )
        owner_attr = inspect.getattr_static(self.controller, method_name, None)
        if owner_attr is None:
            raise RoutingConfigurationException(
                f"Method '{method_name}' does not belong to controller '{self.controller.__name__}'."
            )
        owner_fn = getattr(owner_attr, "__func__", owner_attr)
        if owner_fn is not raw_fn:
            raise RoutingConfigurationException(
                f"Method '{raw_fn.__qualname__}' does not belong to controller '{self.controller.__name__}'."
            )

    @property
    def action_name(self) -> str:
        raw_fn = getattr(self.method, "__func__", self.method)
        return raw_fn.__name__

    def build_endpoint(self) -> Callable[..., Any]:
        """Create a request-scoped endpoint wrapper instantiating `self.controller()` per call."""
        controller_cls = self.controller
        method_name = self.action_name
        raw_attr = inspect.getattr_static(controller_cls, method_name)

        if isinstance(raw_attr, (staticmethod, classmethod)):
            return getattr(controller_cls, method_name)

        unbound_fn = raw_attr
        sig = inspect.signature(unbound_fn)
        try:
            resolved_hints = typing.get_type_hints(unbound_fn, include_extras=True)
        except Exception:
            resolved_hints = getattr(unbound_fn, "__annotations__", {}) or {}

        params = list(sig.parameters.values())
        if params and params[0].name == "self":
            params = params[1:]
        resolved_params = [
            p.replace(annotation=resolved_hints[p.name]) if p.name in resolved_hints else p
            for p in params
        ]
        return_ann = resolved_hints.get("return", sig.return_annotation)
        endpoint_sig = sig.replace(parameters=resolved_params, return_annotation=return_ann)

        is_coro = inspect.iscoroutinefunction(unbound_fn)

        if is_coro:
            async def _async_endpoint(*args: Any, **kwargs: Any) -> Any:
                instance = controller_cls()
                return await getattr(instance, method_name)(*args, **kwargs)

            wrapper: Callable[..., Any] = _async_endpoint
        else:
            def _sync_endpoint(*args: Any, **kwargs: Any) -> Any:
                instance = controller_cls()
                return getattr(instance, method_name)(*args, **kwargs)

            wrapper = _sync_endpoint

        wrapper.__name__ = method_name
        wrapper.__qualname__ = f"{controller_cls.__name__}.{method_name}"
        wrapper.__doc__ = unbound_fn.__doc__
        wrapper.__module__ = controller_cls.__module__
        wrapper.__signature__ = endpoint_sig  # type: ignore[attr-defined]
        wrapper.__annotations__ = {k: v for k, v in resolved_hints.items() if k != "self"}
        return wrapper


def normalize_uri(prefix: str, uri: str) -> str:
    """Join prefix and URI into a canonical leading-slash path without duplicate slashes."""
    parts = []
    for raw in (prefix, uri):
        cleaned = (raw or "").strip().strip("/")
        if cleaned:
            parts.append(cleaned)
    return "/" + "/".join(parts) if parts else "/"


def _flatten_specs(items: Any) -> list[Any]:
    out: list[Any] = []
    for item in items:
        if item is None:
            continue
        if isinstance(item, (list, tuple, set)):
            out.extend(_flatten_specs(item))
        else:
            out.append(item)
    return out


def parse_route_parameters(uri: str) -> tuple[str, dict[str, str], list[str]]:
    """Parse `{param:key?}` tokens into FastAPI path, binding keys, and optional params."""
    binding_keys: dict[str, str] = {}
    optional_params: list[str] = []

    def _replace(match: re.Match[str]) -> str:
        name = match.group("name")
        modifier = match.group("modifier")
        optional = bool(match.group("optional"))
        if optional:
            optional_params.append(name)
        if modifier:
            if modifier in _STARLETTE_CONVERTERS:
                return f"{{{name}:{modifier}}}"
            binding_keys[name] = modifier
            return f"{{{name}}}"
        return f"{{{name}}}"

    fastapi_path = _SEGMENT_PARAM_RE.sub(_replace, uri)
    return fastapi_path, binding_keys, optional_params


def expand_optional_paths(uri: str) -> list[tuple[str, tuple[str, ...]]]:
    """Expand optional segment parameters like `/posts/{id?}` into concrete paths."""
    segments = [seg for seg in uri.strip("/").split("/") if seg]
    if not segments:
        return [("/", ())]

    variants: list[tuple[list[str], list[str]]] = [([], [])]
    for seg in segments:
        match = _SEGMENT_PARAM_RE.fullmatch(seg)
        if match and match.group("optional"):
            param_name = match.group("name")
            modifier = match.group("modifier")
            required_seg = f"{{{param_name}:{modifier}}}" if modifier else f"{{{param_name}}}"
            new_variants: list[tuple[list[str], list[str]]] = []
            for path_segs, omitted in variants:
                new_variants.append((path_segs + [required_seg], omitted))
                new_variants.append((path_segs, omitted + [param_name]))
            variants = new_variants
        else:
            variants = [(path_segs + [seg], omitted) for path_segs, omitted in variants]

    result: list[tuple[str, tuple[str, ...]]] = []
    seen: set[str] = set()
    for path_segs, omitted in variants:
        concrete = "/" + "/".join(path_segs) if path_segs else "/"
        if concrete not in seen:
            seen.add(concrete)
            result.append((concrete, tuple(omitted)))
    return result


@dataclass
class RouteGroupAttributes:
    """Inheritable attributes for nested route groups."""

    prefix: str = ""
    name_prefix: str = ""
    namespace: ModuleType | None = None
    middleware: list[Any] = field(default_factory=list)
    without_middleware: list[Any] = field(default_factory=list)
    controller: type[Controller] | None = None
    domain: str | None = None
    where: dict[str, str] = field(default_factory=dict)
    defaults: dict[str, Any] = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)
    include_in_schema: bool = True
    scope_bindings: bool | None = None
    with_trashed: bool = False
    response_format: ResponseFormat | None = None

    def merge(self, child: RouteGroupAttributes) -> RouteGroupAttributes:
        merged_prefix = normalize_uri(self.prefix, child.prefix) if (self.prefix or child.prefix) else ""
        if merged_prefix == "/":
            merged_prefix = ""
        return RouteGroupAttributes(
            prefix=merged_prefix,
            name_prefix=f"{self.name_prefix}{child.name_prefix}",
            namespace=child.namespace if child.namespace is not None else self.namespace,
            middleware=[*self.middleware, *child.middleware],
            without_middleware=[*self.without_middleware, *child.without_middleware],
            controller=child.controller if child.controller is not None else self.controller,
            domain=child.domain if child.domain is not None else self.domain,
            where={**self.where, **child.where},
            defaults={**self.defaults, **child.defaults},
            tags=[*self.tags, *[t for t in child.tags if t not in self.tags]],
            include_in_schema=self.include_in_schema and child.include_in_schema,
            scope_bindings=child.scope_bindings if child.scope_bindings is not None else self.scope_bindings,
            with_trashed=self.with_trashed or child.with_trashed,
            response_format=child.response_format if child.response_format is not None else self.response_format,
        )


@dataclass
class RouteDefinition:
    """Deferred typed route definition finalized before FastAPI compilation."""

    methods: tuple[str, ...]
    uri: str
    action: Any
    kind: str = "http"  # "http" | "websocket" | "fallback"
    route_name: str | None = None
    prefix_value: str = ""
    name_prefix_value: str = ""
    namespace_module: ModuleType | None = None
    controller_cls: type[Controller] | None = None
    middlewares: list[Any] = field(default_factory=list)
    excluded_middlewares: list[Any] = field(default_factory=list)
    domain_pattern: str | None = None
    default_params: dict[str, Any] = field(default_factory=dict)
    wheres: dict[str, str] = field(default_factory=dict)
    route_tags: list[str] = field(default_factory=list)
    is_deprecated: bool = False
    missing_callback: Callable[..., Any] | None = None
    status_code_value: int | None = None
    response_model_value: Any = None
    has_response_model: bool = False
    response_model_include_value: Any = None
    response_model_exclude_value: Any = None
    response_model_by_alias_value: bool = True
    response_model_exclude_unset_value: bool = False
    response_model_exclude_defaults_value: bool = False
    response_model_exclude_none_value: bool = False
    response_class_value: Any = None
    responses_value: dict[int | str, dict[str, Any]] | None = None
    operation_id_value: str | None = None
    openapi_extra_value: dict[str, Any] | None = None
    include_in_schema_value: bool = True
    summary_value: str | None = None
    description_value: str | None = None
    scope_bindings_value: bool | None = None
    with_trashed_value: bool = False
    response_format_value: ResponseFormat | None = None
    dependencies_value: list[Any] = field(default_factory=list)
    extra_meta: dict[str, Any] = field(default_factory=dict)

    # ------------------------------------------------------------------
    # Fluent Laravel-style typed route configuration methods
    # ------------------------------------------------------------------
    def name(self, value: str) -> RouteDefinition:
        self.route_name = value
        return self

    def prefix(self, value: str) -> RouteDefinition:
        self.prefix_value = normalize_uri(self.prefix_value, value) if self.prefix_value else value
        return self

    def name_prefix(self, value: str) -> RouteDefinition:
        self.name_prefix_value = f"{self.name_prefix_value}{value}"
        return self

    def controller(self, controller_cls: type[Controller]) -> RouteDefinition:
        if not (isinstance(controller_cls, type) and issubclass(controller_cls, Controller)):
            raise RoutingConfigurationException(
                f"controller() requires a Controller subclass, got {controller_cls!r}."
            )
        self.controller_cls = controller_cls
        return self

    def middleware(self, *items: Any) -> RouteDefinition:
        self.middlewares.extend(_flatten_specs(items))
        return self

    def without_middleware(self, *items: Any) -> RouteDefinition:
        self.excluded_middlewares.extend(_flatten_specs(items))
        return self

    def domain(self, value: str) -> RouteDefinition:
        self.domain_pattern = value.strip().lower()
        return self

    def defaults(self, **kwargs: Any) -> RouteDefinition:
        self.default_params.update(kwargs)
        return self

    def where(self, param: str | dict[str, str], pattern: str | None = None) -> RouteDefinition:
        if isinstance(param, dict):
            self.wheres.update(param)
        elif pattern is not None:
            self.wheres[param] = pattern
        else:
            raise ValueError("where() requires either a dict or (param, pattern)")
        return self

    def where_number(self, *params: str) -> RouteDefinition:
        for param in _flatten_specs(params):
            self.wheres[str(param)] = CONSTRAINT_NUMBER
        return self

    def where_alpha(self, *params: str) -> RouteDefinition:
        for param in _flatten_specs(params):
            self.wheres[str(param)] = CONSTRAINT_ALPHA
        return self

    def where_alpha_numeric(self, *params: str) -> RouteDefinition:
        for param in _flatten_specs(params):
            self.wheres[str(param)] = CONSTRAINT_ALPHA_NUMERIC
        return self

    def where_uuid(self, *params: str) -> RouteDefinition:
        for param in _flatten_specs(params):
            self.wheres[str(param)] = CONSTRAINT_UUID
        return self

    def where_ulid(self, *params: str) -> RouteDefinition:
        for param in _flatten_specs(params):
            self.wheres[str(param)] = CONSTRAINT_ULID
        return self

    def where_in(self, param: str, values: Iterable[str]) -> RouteDefinition:
        escaped = [re.escape(str(v)) for v in values]
        if not escaped:
            raise ValueError("where_in() requires at least one allowed value")
        self.wheres[param] = "(?:" + "|".join(escaped) + ")"
        return self

    def can(self, policy_method: Callable[..., Any], *, param: str | None = None) -> RouteDefinition:
        if not callable(policy_method):
            raise RoutingConfigurationException(
                f"can() requires a direct policy method or gate callable (e.g. ProjectPolicy.update), got {policy_method!r}."
            )
        self.middlewares.append(Authorize.with_options(policy_method=policy_method, param=param))
        return self

    def throttle(
        self,
        limiter: RateLimit | None = None,
        *,
        limit: int | None = None,
        minutes: int = 1,
    ) -> RouteDefinition:
        if limiter is not None and not isinstance(limiter, RateLimit):
            raise RoutingConfigurationException(
                f"throttle() requires a RateLimit enum (e.g. RateLimit.LOGIN) or keyword limit=/minutes=, got {limiter!r}."
            )
        self.middlewares.append(
            ThrottleRequests.with_options(limiter=limiter, limit=limit, minutes=minutes)
        )
        return self

    def signed(self) -> RouteDefinition:
        self.middlewares.append(VerifySignature)
        return self

    def temporary_signed(self) -> RouteDefinition:
        self.middlewares.append(VerifySignature.with_options(temporary=True))
        return self

    def tags(self, *tags: str) -> RouteDefinition:
        for tag in _flatten_specs(tags):
            if tag not in self.route_tags:
                self.route_tags.append(str(tag))
        return self

    def deprecated(self, value: bool = True) -> RouteDefinition:
        self.is_deprecated = value
        return self

    def missing(self, callback: Callable[..., Any]) -> RouteDefinition:
        self.missing_callback = callback
        return self

    def status_code(self, code: int) -> RouteDefinition:
        self.status_code_value = code
        return self

    def response_model(
        self,
        model: Any,
        *,
        include: Any = None,
        exclude: Any = None,
        by_alias: bool = True,
        exclude_unset: bool = False,
        exclude_defaults: bool = False,
        exclude_none: bool = False,
    ) -> RouteDefinition:
        self.response_model_value = model
        self.has_response_model = True
        self.response_model_include_value = include
        self.response_model_exclude_value = exclude
        self.response_model_by_alias_value = by_alias
        self.response_model_exclude_unset_value = exclude_unset
        self.response_model_exclude_defaults_value = exclude_defaults
        self.response_model_exclude_none_value = exclude_none
        return self

    def response_class(self, cls: Any) -> RouteDefinition:
        self.response_class_value = cls
        return self

    def responses(self, mapping: dict[int | str, dict[str, Any]]) -> RouteDefinition:
        self.responses_value = dict(mapping)
        return self

    def operation_id(self, value: str) -> RouteDefinition:
        self.operation_id_value = value
        return self

    def openapi_extra(self, extra: dict[str, Any]) -> RouteDefinition:
        self.openapi_extra_value = dict(extra)
        return self

    def include_in_schema(self, flag: bool) -> RouteDefinition:
        self.include_in_schema_value = flag
        return self

    def summary(self, text: str) -> RouteDefinition:
        self.summary_value = text
        return self

    def description(self, text: str) -> RouteDefinition:
        self.description_value = text
        return self

    def scope_bindings(self, flag: bool = True) -> RouteDefinition:
        self.scope_bindings_value = flag
        return self

    def without_scoped_bindings(self) -> RouteDefinition:
        self.scope_bindings_value = False
        return self

    def with_trashed(self, flag: bool = True) -> RouteDefinition:
        self.with_trashed_value = flag
        return self

    def response_format(self, fmt: ResponseFormat) -> RouteDefinition:
        if not isinstance(fmt, ResponseFormat):
            raise RoutingConfigurationException(f"Expected ResponseFormat enum, got {fmt!r}")
        self.response_format_value = fmt
        return self

    def dependencies(self, *deps: Any) -> RouteDefinition:
        self.dependencies_value.extend(_flatten_specs(deps))
        return self

    @property
    def full_uri(self) -> str:
        return normalize_uri(self.prefix_value, self.uri)

    @property
    def full_name(self) -> str | None:
        if not self.route_name:
            return None
        return f"{self.name_prefix_value}{self.route_name}"

    def resolve_handler(self) -> tuple[Callable[..., Any], type[Controller] | None, str | None]:
        """Resolve an `Action`, controller-group method, or direct callable into `(endpoint, controller_cls, action_name)`.

        Rejects string-based controller dispatch (`"Ctrl@method"`, `"index"`, `(Ctrl, "index")`).
        """
        action = self.action
        if isinstance(action, str):
            raise RoutingConfigurationException(
                f"String-based controller action '{action}' on '{self.full_uri}' is disallowed. "
                "Use Action(ControllerClass, ControllerClass.method) or a direct method reference."
            )
        if isinstance(action, (tuple, list)):
            raise RoutingConfigurationException(
                f"Sequence-based controller action {action!r} on '{self.full_uri}' is disallowed. "
                "Use Action(ControllerClass, ControllerClass.method)."
            )

        if isinstance(action, Action):
            return action.build_endpoint(), action.controller, action.action_name

        if callable(action):
            if self.controller_cls is not None:
                # Inside `with Route.controller(ProjectsController).group(): projects.get("", ProjectsController.index)`
                typed_action = Action(self.controller_cls, action)
                return typed_action.build_endpoint(), typed_action.controller, typed_action.action_name

            # Direct unbound method on a Controller subclass: verify ownership and wrap cleanly
            owner = _infer_controller_owner(action)
            if owner is not None:
                typed_action = Action(owner, action)
                return typed_action.build_endpoint(), typed_action.controller, typed_action.action_name

            return action, None, getattr(action, "__name__", None)

        raise RoutingConfigurationException(
            f"Route '{self.full_uri}' has invalid non-callable action: {action!r}"
        )


def _infer_controller_owner(fn: Callable[..., Any]) -> type[Controller] | None:
    """If `fn` is an unbound method of a `Controller` subclass, resolve its owning class."""
    if inspect.ismethod(fn):
        return None
    qual = getattr(fn, "__qualname__", "")
    module = inspect.getmodule(fn)
    if module and "." in qual:
        cls_name = qual.rsplit(".", 1)[0]
        candidate = getattr(module, cls_name, None)
        if isinstance(candidate, type) and issubclass(candidate, Controller):
            return candidate
    return None


def _singularize(segment: str) -> str:
    word = segment.strip().lower().replace("-", "_")
    if word.endswith("ies") and len(word) > 3:
        return word[:-3] + "y"
    if word.endswith(("ses", "xes", "zes", "ches", "shes")) and len(word) > 3:
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss") and len(word) > 1:
        return word[:-1]
    return word


def extract_controller_middleware(
    controller: type[Controller] | None,
    action_name: str | None = None,
) -> tuple[list[Any], list[Any]]:
    """Read optional controller-level typed middleware conventions."""
    if controller is None:
        return [], []
    cls = controller if isinstance(controller, type) else type(controller)
    raw = None
    if hasattr(cls, "get_middleware") and callable(getattr(cls, "get_middleware")):
        raw = cls.get_middleware()
    elif hasattr(cls, "middleware"):
        raw = getattr(cls, "middleware")

    if not raw:
        return [], []

    include: list[Any] = []
    exclude: list[Any] = []
    entries = raw if isinstance(raw, (list, tuple)) else [raw]
    for entry in entries:
        if isinstance(entry, dict):
            mw = entry.get("middleware")
            only = entry.get("only")
            except_ = entry.get("except") or entry.get("except_")
            if action_name:
                only_names = {a.value if isinstance(a, ResourceAction) else str(a) for a in (only or ())}
                except_names = {a.value if isinstance(a, ResourceAction) else str(a) for a in (except_ or ())}
                if only_names and action_name not in only_names:
                    continue
                if except_names and action_name in except_names:
                    continue
            if mw:
                include.extend(_flatten_specs([mw]))
        else:
            include.append(entry)
    return include, exclude


def _normalize_resource_action(action: ResourceAction) -> ResourceAction:
    if isinstance(action, ResourceAction):
        return action
    raise RoutingConfigurationException(
        f"Resource action must be a ResourceAction enum (e.g. ResourceAction.INDEX), got {action!r}."
    )


class PendingResourceRegistration:
    """Typed fluent builder for `Route.resource()`, `api_resource()`, `singleton()`, `api_singleton()`."""

    _WEB_ACTIONS = (
        ResourceAction.INDEX,
        ResourceAction.CREATE,
        ResourceAction.STORE,
        ResourceAction.SHOW,
        ResourceAction.EDIT,
        ResourceAction.UPDATE,
        ResourceAction.DESTROY,
    )
    _API_ACTIONS = (
        ResourceAction.INDEX,
        ResourceAction.STORE,
        ResourceAction.SHOW,
        ResourceAction.UPDATE,
        ResourceAction.DESTROY,
    )
    _SINGLETON_WEB_ACTIONS = (
        ResourceAction.SHOW,
        ResourceAction.EDIT,
        ResourceAction.UPDATE,
    )
    _SINGLETON_API_ACTIONS = (
        ResourceAction.SHOW,
        ResourceAction.UPDATE,
    )

    def __init__(
        self,
        name: str,
        controller: type[Controller],
        group_attrs: RouteGroupAttributes,
        *,
        api_only: bool = False,
        singleton: bool = False,
    ) -> None:
        if not (isinstance(controller, type) and issubclass(controller, Controller)):
            raise RoutingConfigurationException(
                f"Resource controller must subclass Controller, got {controller!r}."
            )
        self.resource_name = name.strip("/")
        self.controller_cls = controller
        self.group_attrs = group_attrs
        self.api_only = api_only
        self.is_singleton = singleton

        self._only: set[ResourceAction] | None = None
        self._except: set[ResourceAction] = set()
        self._names: dict[ResourceAction | str, str] = {}
        self._parameters: dict[str, str] = {}
        self._scoped_map: dict[str, str] | None = None
        self._is_scoped: bool = False
        self._is_shallow: bool = False
        self._creatable: bool = False
        self._destroyable: bool = False
        self._missing_cb: Callable[..., Any] | None = None
        self._with_trashed: bool = False
        self._with_trashed_actions: set[ResourceAction] | None = None
        self._middlewares: list[Any] = []
        self._middleware_for: dict[ResourceAction, list[Any]] = {}
        self._without_middleware_for: dict[ResourceAction, list[Any]] = {}
        self._tags: list[str] = []

    def only(self, *actions: ResourceAction | Iterable[ResourceAction]) -> PendingResourceRegistration:
        self._only = {_normalize_resource_action(a) for a in _flatten_specs(actions)}
        return self

    def except_(self, *actions: ResourceAction | Iterable[ResourceAction]) -> PendingResourceRegistration:
        self._except.update(_normalize_resource_action(a) for a in _flatten_specs(actions))
        return self

    def names(self, mapping: str | dict[ResourceAction, str]) -> PendingResourceRegistration:
        if isinstance(mapping, str):
            self._names["*"] = mapping
        else:
            for k, v in mapping.items():
                self._names[_normalize_resource_action(k)] = v
        return self

    def parameters(self, mapping: dict[str, str]) -> PendingResourceRegistration:
        self._parameters.update(mapping)
        return self

    def scoped(self, mapping: dict[str, str] | None = None) -> PendingResourceRegistration:
        self._is_scoped = True
        if mapping:
            self._scoped_map = dict(mapping)
        return self

    def shallow(self, flag: bool = True) -> PendingResourceRegistration:
        self._is_shallow = flag
        return self

    def creatable(self, flag: bool = True) -> PendingResourceRegistration:
        self._creatable = flag
        return self

    def destroyable(self, flag: bool = True) -> PendingResourceRegistration:
        self._destroyable = flag
        return self

    def missing(self, callback: Callable[..., Any]) -> PendingResourceRegistration:
        self._missing_cb = callback
        return self

    def with_trashed(
        self,
        actions: Iterable[ResourceAction] | None = None,
    ) -> PendingResourceRegistration:
        self._with_trashed = True
        if actions is not None:
            self._with_trashed_actions = {_normalize_resource_action(a) for a in actions}
        return self

    def middleware(self, *items: Any) -> PendingResourceRegistration:
        self._middlewares.extend(_flatten_specs(items))
        return self

    def middleware_for(
        self,
        actions: ResourceAction | Iterable[ResourceAction],
        middleware: Any,
    ) -> PendingResourceRegistration:
        action_list = [actions] if isinstance(actions, ResourceAction) else list(actions)
        specs = _flatten_specs([middleware])
        for action in action_list:
            norm = _normalize_resource_action(action)
            self._middleware_for.setdefault(norm, []).extend(specs)
        return self

    def without_middleware_for(
        self,
        actions: ResourceAction | Iterable[ResourceAction],
        middleware: Any,
    ) -> PendingResourceRegistration:
        action_list = [actions] if isinstance(actions, ResourceAction) else list(actions)
        specs = _flatten_specs([middleware])
        for action in action_list:
            norm = _normalize_resource_action(action)
            self._without_middleware_for.setdefault(norm, []).extend(specs)
        return self

    def tags(self, *tags: str) -> PendingResourceRegistration:
        for tag in _flatten_specs(tags):
            if tag not in self._tags:
                self._tags.append(str(tag))
        return self

    def expand(self) -> list[RouteDefinition]:
        segments = [s for s in self.resource_name.split(".") if s]
        if not segments:
            raise RoutingConfigurationException("Resource name cannot be empty.")

        if self.is_singleton:
            actions = list(self._SINGLETON_API_ACTIONS if self.api_only else self._SINGLETON_WEB_ACTIONS)
            if self._creatable:
                if not self.api_only:
                    actions.insert(0, ResourceAction.CREATE)
                actions.insert(1 if not self.api_only else 0, ResourceAction.STORE)
            if self._destroyable:
                actions.append(ResourceAction.DESTROY)
        else:
            actions = list(self._API_ACTIONS if self.api_only else self._WEB_ACTIONS)

        if self._only is not None:
            actions = [a for a in actions if a in self._only]
        actions = [a for a in actions if a not in self._except]

        parent_parts: list[str] = []
        for parent_seg in segments[:-1]:
            param = self._parameters.get(parent_seg, _singularize(parent_seg))
            if self._scoped_map and parent_seg in self._scoped_map:
                token = f"{{{param}:{self._scoped_map[parent_seg]}}}"
            else:
                token = f"{{{param}}}"
            parent_parts.extend([parent_seg, token])

        leaf = segments[-1]
        leaf_param = self._parameters.get(leaf, _singularize(leaf))
        if self._scoped_map and leaf in self._scoped_map:
            leaf_token = f"{{{leaf_param}:{self._scoped_map[leaf]}}}"
        else:
            leaf_token = f"{{{leaf_param}}}"

        nested_base = "/" + "/".join([*parent_parts, leaf])
        shallow_base = f"/{leaf}"
        base_route_name = self._names.get("*", self.resource_name)
        results: list[RouteDefinition] = []

        for action in actions:
            method_attr = getattr(self.controller_cls, action.value, None)
            if method_attr is None or not callable(method_attr):
                raise RoutingConfigurationException(
                    f"Resource controller '{self.controller_cls.__name__}' is missing action '{action.value}'."
                )
            typed_action = Action(self.controller_cls, method_attr)

            use_shallow = (
                self._is_shallow
                and len(segments) > 1
                and action in {ResourceAction.SHOW, ResourceAction.EDIT, ResourceAction.UPDATE, ResourceAction.DESTROY}
            )
            base_uri = shallow_base if use_shallow else nested_base

            if self.is_singleton:
                methods, uri, default_status = self._singleton_action_spec(action, base_uri)
            else:
                methods, uri, default_status = self._resource_action_spec(action, base_uri, leaf_token)

            route_name = self._names.get(action, f"{base_route_name}.{action.value}")
            route = RouteDefinition(
                methods=methods,
                uri=uri,
                action=typed_action,
                route_name=route_name,
                prefix_value=self.group_attrs.prefix,
                name_prefix_value=self.group_attrs.name_prefix,
                namespace_module=self.group_attrs.namespace,
                controller_cls=self.controller_cls,
                middlewares=[
                    *self.group_attrs.middleware,
                    *self._middlewares,
                    *self._middleware_for.get(action, []),
                ],
                excluded_middlewares=[
                    *self.group_attrs.without_middleware,
                    *self._without_middleware_for.get(action, []),
                ],
                domain_pattern=self.group_attrs.domain,
                default_params=dict(self.group_attrs.defaults),
                wheres=dict(self.group_attrs.where),
                route_tags=[*self.group_attrs.tags, *self._tags],
                missing_callback=self._missing_cb,
                status_code_value=default_status,
                include_in_schema_value=self.group_attrs.include_in_schema,
                scope_bindings_value=(
                    True
                    if (self._is_scoped or (self._scoped_map is not None))
                    else self.group_attrs.scope_bindings
                ),
                with_trashed_value=(
                    self.group_attrs.with_trashed
                    or (
                        self._with_trashed
                        and (self._with_trashed_actions is None or action in self._with_trashed_actions)
                    )
                ),
                response_format_value=self.group_attrs.response_format,
            )
            results.append(route)
        return results

    @staticmethod
    def _resource_action_spec(
        action: ResourceAction,
        base_uri: str,
        param_token: str,
    ) -> tuple[tuple[str, ...], str, int | None]:
        if action is ResourceAction.INDEX:
            return ("GET",), base_uri, 200
        if action is ResourceAction.CREATE:
            return ("GET",), f"{base_uri}/create", 200
        if action is ResourceAction.STORE:
            return ("POST",), base_uri, 201
        if action is ResourceAction.SHOW:
            return ("GET",), f"{base_uri}/{param_token}", 200
        if action is ResourceAction.EDIT:
            return ("GET",), f"{base_uri}/{param_token}/edit", 200
        if action is ResourceAction.UPDATE:
            return ("PUT", "PATCH"), f"{base_uri}/{param_token}", 200
        if action is ResourceAction.DESTROY:
            return ("DELETE",), f"{base_uri}/{param_token}", 200
        raise RoutingConfigurationException(f"Unsupported resource action: {action!r}")

    @staticmethod
    def _singleton_action_spec(
        action: ResourceAction,
        base_uri: str,
    ) -> tuple[tuple[str, ...], str, int | None]:
        if action is ResourceAction.CREATE:
            return ("GET",), f"{base_uri}/create", 200
        if action is ResourceAction.STORE:
            return ("POST",), base_uri, 201
        if action is ResourceAction.SHOW:
            return ("GET",), base_uri, 200
        if action is ResourceAction.EDIT:
            return ("GET",), f"{base_uri}/edit", 200
        if action is ResourceAction.UPDATE:
            return ("PUT", "PATCH"), base_uri, 200
        if action is ResourceAction.DESTROY:
            return ("DELETE",), base_uri, 200
        raise RoutingConfigurationException(f"Unsupported singleton resource action: {action!r}")


__all__ = [
    "ALL_HTTP_METHODS",
    "Action",
    "CONSTRAINT_ALPHA",
    "CONSTRAINT_ALPHA_NUMERIC",
    "CONSTRAINT_NUMBER",
    "CONSTRAINT_ULID",
    "CONSTRAINT_UUID",
    "PendingResourceRegistration",
    "ResourceAction",
    "RouteDefinition",
    "RouteGroupAttributes",
    "expand_optional_paths",
    "extract_controller_middleware",
    "normalize_uri",
    "parse_route_parameters",
]
