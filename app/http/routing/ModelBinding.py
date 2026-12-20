"""SQLAlchemy Route Model Binding (implicit, explicit, custom keys, Enum, scoped, soft-delete)."""

from __future__ import annotations

import inspect
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Any, get_args, get_origin, get_type_hints

from fastapi import Depends, Request
from sqlalchemy import inspect as sa_inspect, select
from sqlalchemy.orm import DeclarativeBase, Session

from app.core.Database import get_db
from app.exceptions.HttpExceptions import ModelNotFoundException


@dataclass(frozen=True)
class ModelBindingSpec:
    """Compiled binding metadata for a single route parameter."""

    param_name: str
    model_cls: type[DeclarativeBase] | None = None
    enum_cls: type[Enum] | None = None
    resolver: Callable[..., Any] | None = None
    binding_key: str | None = None
    missing_callback: Callable[..., Any] | None = None
    optional: bool = False
    with_trashed: bool = False


def is_sqlalchemy_model(annotation: Any) -> bool:
    return isinstance(annotation, type) and issubclass(annotation, DeclarativeBase)


def is_enum_type(annotation: Any) -> bool:
    return isinstance(annotation, type) and issubclass(annotation, Enum)


def unwrap_optional_type(annotation: Any) -> tuple[Any, bool]:
    """Unwrap `T | None` or `Optional[T]` into `(T, True)`."""
    origin = get_origin(annotation)
    if origin is None:
        return annotation, False
    args = [arg for arg in get_args(annotation) if arg is not type(None)]
    has_none = len(args) < len(get_args(annotation))
    if has_none and len(args) == 1:
        return args[0], True
    return annotation, False


def _default_binding_key(model_cls: type[DeclarativeBase]) -> str:
    if hasattr(model_cls, "get_route_key_name") and callable(model_cls.get_route_key_name):
        return str(model_cls.get_route_key_name())
    mapper = sa_inspect(model_cls)
    if mapper.primary_key:
        return mapper.primary_key[0].name
    return "id"


def _coerce_column_value(column: Any, raw_value: Any) -> Any:
    if raw_value is None:
        return None
    try:
        py_type = column.type.python_type
    except (AttributeError, NotImplementedError):
        return raw_value
    if isinstance(raw_value, py_type):
        return raw_value
    if py_type is int:
        try:
            return int(raw_value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid integer identifier: {raw_value!r}") from exc
    return raw_value


def _find_parent_fk_column(
    child_cls: type[DeclarativeBase],
    parent_instance: DeclarativeBase,
) -> tuple[Any, Any] | None:
    """Locate the foreign key column on `child_cls` referencing `parent_instance`'s table."""
    parent_mapper = sa_inspect(type(parent_instance))
    parent_table = parent_mapper.local_table.name
    child_mapper = sa_inspect(child_cls)

    for column in child_mapper.columns:
        for fk in column.foreign_keys:
            if fk.column.table.name == parent_table:
                parent_val = getattr(parent_instance, fk.column.name, None)
                return column, parent_val
    return None


def resolve_enum_binding(enum_cls: type[Enum], raw_value: Any) -> Enum:
    for member in enum_cls:
        if member.value == raw_value or str(member.value) == str(raw_value):
            return member
    if isinstance(raw_value, str) and raw_value in enum_cls.__members__:
        return enum_cls[raw_value]
    raise ModelNotFoundException(enum_cls.__name__, raw_value)


def resolve_model_instance(
    db: Session,
    spec: ModelBindingSpec,
    raw_value: Any,
    *,
    parent_model: DeclarativeBase | None = None,
    scoped: bool = False,
    request: Request | None = None,
) -> Any:
    """Resolve a single route parameter into its SQLAlchemy model, Enum, or custom bound object."""
    if raw_value is None and spec.optional:
        return None

    if spec.resolver is not None:
        sig = inspect.signature(spec.resolver)
        kwargs: dict[str, Any] = {}
        params = list(sig.parameters.values())
        if len(params) == 1:
            result = spec.resolver(raw_value)
        else:
            for p in params[1:]:
                if p.name in {"db", "session"}:
                    kwargs[p.name] = db
                elif p.name == "request":
                    kwargs[p.name] = request
            result = spec.resolver(raw_value, **kwargs)
        if result is None:
            raise ModelNotFoundException(spec.param_name, raw_value)
        return result

    if spec.enum_cls is not None:
        return resolve_enum_binding(spec.enum_cls, raw_value)

    if spec.model_cls is None:
        return raw_value

    model_cls = spec.model_cls
    key_name = spec.binding_key or _default_binding_key(model_cls)
    mapper = sa_inspect(model_cls)
    if key_name not in mapper.columns:
        raise ModelNotFoundException(model_cls.__name__, raw_value)

    column = mapper.columns[key_name]
    try:
        coerced = _coerce_column_value(column, raw_value)
    except ValueError:
        raise ModelNotFoundException(model_cls.__name__, raw_value)

    stmt = select(model_cls).where(column == coerced)

    # Soft-delete filtering if model defines `deleted_at`
    if not spec.with_trashed and "deleted_at" in mapper.columns:
        stmt = stmt.where(mapper.columns["deleted_at"].is_(None))

    # Scoped nested model binding (parent -> child relationship/FK check)
    if scoped and parent_model is not None and isinstance(parent_model, DeclarativeBase):
        fk_info = _find_parent_fk_column(model_cls, parent_model)
        if fk_info is not None:
            fk_col, parent_val = fk_info
            stmt = stmt.where(fk_col == parent_val)

    instance = db.scalar(stmt)
    if instance is None:
        raise ModelNotFoundException(model_cls.__name__, raw_value)
    return instance


def extract_binding_specs(
    endpoint: Callable[..., Any],
    path_params: list[str],
    binding_keys: dict[str, str],
    explicit_bindings: dict[str, Any],
    *,
    with_trashed: bool = False,
    missing_callback: Callable[..., Any] | None = None,
) -> dict[str, ModelBindingSpec]:
    """Inspect endpoint annotations & explicit registry bindings to build `ModelBindingSpec`s."""
    try:
        hints = get_type_hints(endpoint)
    except Exception:
        hints = getattr(endpoint, "__annotations__", {}) or {}

    sig = inspect.signature(endpoint)
    specs: dict[str, ModelBindingSpec] = {}

    for param_name in path_params:
        explicit = explicit_bindings.get(param_name)
        custom_key = binding_keys.get(param_name)

        if explicit is not None:
            if isinstance(explicit, dict):
                specs[param_name] = ModelBindingSpec(
                    param_name=param_name,
                    model_cls=explicit.get("model"),
                    resolver=explicit.get("resolver"),
                    binding_key=custom_key or explicit.get("key"),
                    missing_callback=explicit.get("missing") or missing_callback,
                    with_trashed=with_trashed,
                )
            elif callable(explicit):
                specs[param_name] = ModelBindingSpec(
                    param_name=param_name,
                    resolver=explicit,
                    binding_key=custom_key,
                    missing_callback=missing_callback,
                    with_trashed=with_trashed,
                )
            continue

        if param_name not in sig.parameters:
            continue

        param = sig.parameters[param_name]
        # Respect explicit FastAPI Depends() already declared on the endpoint
        if hasattr(param.default, "dependency"):
            continue

        raw_annotation = hints.get(param_name, param.annotation)
        if raw_annotation is inspect.Parameter.empty:
            continue

        unwrapped, is_opt = unwrap_optional_type(raw_annotation)
        if is_sqlalchemy_model(unwrapped):
            specs[param_name] = ModelBindingSpec(
                param_name=param_name,
                model_cls=unwrapped,
                binding_key=custom_key,
                missing_callback=missing_callback,
                optional=is_opt,
                with_trashed=with_trashed,
            )
        elif is_enum_type(unwrapped):
            specs[param_name] = ModelBindingSpec(
                param_name=param_name,
                enum_cls=unwrapped,
                binding_key=custom_key,
                missing_callback=missing_callback,
                optional=is_opt,
                with_trashed=with_trashed,
            )

    return specs


def make_bound_dependency(spec: ModelBindingSpec) -> Any:
    """Create a FastAPI dependency that reads the pre-resolved binding from `request.state`,
    or resolves it on demand if SubstituteBindings did not run.
    """
    def _resolve_bound(request: Request, db: Session = Depends(get_db)) -> Any:
        bindings: dict[str, Any] = getattr(request.state, "route_bindings", None) or {}
        if spec.param_name in bindings:
            return bindings[spec.param_name]
        raw_value = request.path_params.get(spec.param_name)
        return resolve_model_instance(db, spec, raw_value, request=request)

    return Depends(_resolve_bound)


def adapt_endpoint_for_bindings(
    endpoint: Callable[..., Any],
    specs: dict[str, ModelBindingSpec],
    default_params: dict[str, Any],
    omitted_params: tuple[str, ...] = (),
    domain_params: tuple[str, ...] = (),
) -> Callable[..., Any]:
    """Adapt endpoint signature for FastAPI so SQLAlchemy model parameters, domain
    parameters, and omitted optional route parameters work cleanly with FastAPI DI & OpenAPI.
    """
    if not specs and not default_params and not omitted_params and not domain_params:
        return endpoint

    sig = inspect.signature(endpoint)
    new_params: list[inspect.Parameter] = []
    bound_names: set[str] = set()
    injected_defaults: dict[str, Any] = {}

    for name, param in sig.parameters.items():
        if name in omitted_params:
            if name in default_params:
                injected_defaults[name] = default_params[name]
            elif param.default is not inspect.Parameter.empty:
                injected_defaults[name] = param.default
            else:
                injected_defaults[name] = None
            continue

        if name in specs:
            spec = specs[name]
            bound_names.add(name)
            new_params.append(
                param.replace(
                    annotation=Any,
                    default=make_bound_dependency(spec),
                )
            )
            continue

        if name in domain_params and not hasattr(param.default, "dependency"):
            bound_names.add(name)

            def _resolve_domain_param(request: Request, _param_name: str = name) -> Any:
                return request.path_params.get(_param_name)

            new_params.append(
                param.replace(
                    annotation=Any,
                    default=Depends(_resolve_domain_param),
                )
            )
            continue

        new_params.append(param)

    if not bound_names and not injected_defaults:
        return endpoint

    is_coro = inspect.iscoroutinefunction(endpoint)

    if is_coro:
        async def _async_wrapper(*args: Any, **kwargs: Any) -> Any:
            merged = {**injected_defaults, **kwargs}
            return await endpoint(*args, **merged)

        wrapper: Callable[..., Any] = _async_wrapper
    else:
        def _sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            merged = {**injected_defaults, **kwargs}
            return endpoint(*args, **merged)

        wrapper = _sync_wrapper

    wrapper.__name__ = getattr(endpoint, "__name__", "wrapped_endpoint")
    wrapper.__qualname__ = getattr(endpoint, "__qualname__", wrapper.__name__)
    wrapper.__doc__ = getattr(endpoint, "__doc__", None)
    wrapper.__module__ = getattr(endpoint, "__module__", __name__)
    wrapper.__signature__ = sig.replace(parameters=new_params)  # type: ignore[attr-defined]
    return wrapper


__all__ = [
    "ModelBindingSpec",
    "adapt_endpoint_for_bindings",
    "extract_binding_specs",
    "is_enum_type",
    "is_sqlalchemy_model",
    "make_bound_dependency",
    "resolve_enum_binding",
    "resolve_model_instance",
]
