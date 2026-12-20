"""Laravel-inspired FormRequest validation built directly on Pydantic v2."""

from __future__ import annotations

import inspect
from collections.abc import Callable
from typing import Any, ClassVar, TypeVar

from fastapi import Depends, Request
from pydantic import BaseModel, ValidationError, model_validator

from app.exceptions.HttpExceptions import AuthorizationException, ValidationException

TRequest = TypeVar("TRequest", bound="FormRequest")


def format_pydantic_errors(
    exc: ValidationError,
    custom_messages: dict[str, str] | None = None,
) -> dict[str, list[str]]:
    """Convert Pydantic validation errors into Laravel-style `{field: [messages]}` dict."""
    errors: dict[str, list[str]] = {}
    messages = custom_messages or {}
    for err in exc.errors():
        loc_parts = [str(part) for part in err.get("loc", ()) if part not in {"body", "query", "path"}]
        field_key = ".".join(loc_parts) if loc_parts else "_root"
        err_type = str(err.get("type", ""))
        custom = (
            messages.get(f"{field_key}.{err_type}")
            or messages.get(field_key)
            or messages.get(err_type)
        )
        msg = custom or str(err.get("msg", "Invalid value."))
        errors.setdefault(field_key, []).append(msg)
    return errors


class FormRequest(BaseModel):
    """Base Laravel-style FormRequest combining authorization, normalization, and Pydantic validation.

    Subclasses can override:
    - `authorize(cls, request: Request, user: Any) -> bool`
    - `prepare_for_validation(cls, data: dict[str, Any]) -> dict[str, Any]`
    - `messages(cls) -> dict[str, str]`
    """

    source: ClassVar[str] = "body"  # "body" | "query" | "path" | "auto"

    @model_validator(mode="before")
    @classmethod
    def _run_prepare_for_validation(cls, data: Any) -> Any:
        if isinstance(data, dict):
            return cls.prepare_for_validation(dict(data))
        return data

    @classmethod
    def prepare_for_validation(cls, data: dict[str, Any]) -> dict[str, Any]:
        """Normalize incoming fields before Pydantic validation runs."""
        return data

    @classmethod
    def messages(cls) -> dict[str, str]:
        """Return custom error messages keyed by `'field'`, `'field.type'`, or `'type'`."""
        return {}

    @classmethod
    def authorize(cls, request: Request, user: Any = None) -> bool:
        """Return False to reject the request with 403 Forbidden before validation."""
        return True

    def validated(self, *, exclude_unset: bool = False, exclude_none: bool = False) -> dict[str, Any]:
        return self.model_dump(exclude_unset=exclude_unset, exclude_none=exclude_none)

    @classmethod
    def as_dependency(cls: type[TRequest]) -> Any:
        """Return a FastAPI `Depends(...)` that runs `authorize()` + validation cleanly."""
        async def _resolve(request: Request) -> TRequest:
            user = getattr(request.state, "user", None)
            auth_result = cls.authorize(request, user)
            if inspect.isawaitable(auth_result):
                auth_result = await auth_result
            if not auth_result:
                raise AuthorizationException("This action is unauthorized.")

            raw_data: dict[str, Any] = {}
            if cls.source == "query":
                raw_data = dict(request.query_params)
            elif cls.source == "path":
                raw_data = dict(request.path_params)
            elif cls.source == "auto":
                raw_data.update(request.path_params)
                raw_data.update(request.query_params)
                if request.method.upper() in {"POST", "PUT", "PATCH", "DELETE"}:
                    try:
                        body = await request.json()
                        if isinstance(body, dict):
                            raw_data.update(body)
                    except Exception:
                        pass
            else:
                content_type = request.headers.get("content-type", "").lower()
                if "multipart/form-data" in content_type or "application/x-www-form-urlencoded" in content_type:
                    form = await request.form()
                    raw_data = dict(form)
                else:
                    try:
                        body = await request.json()
                        raw_data = body if isinstance(body, dict) else {}
                    except Exception:
                        raw_data = {}

            try:
                return cls.model_validate(raw_data)
            except ValidationError as exc:
                raise ValidationException(format_pydantic_errors(exc, cls.messages())) from exc

        return Depends(_resolve)


def validate_uploaded_file(
    filename: str | None,
    size_bytes: int,
    *,
    allowed_extensions: set[str] | None = None,
    max_bytes: int | None = None,
) -> None:
    """Reusable file validation helper for FormRequests and upload controllers."""
    errors: dict[str, list[str]] = {}
    if not filename or not filename.strip():
        errors.setdefault("file", []).append("A file name is required.")
    elif allowed_extensions is not None:
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if ext not in {e.lstrip(".").lower() for e in allowed_extensions}:
            errors.setdefault("file", []).append(
                f"Unsupported file extension '.{ext}'."
            )
    if max_bytes is not None and size_bytes > max_bytes:
        errors.setdefault("file", []).append(
            f"File exceeds maximum allowed size of {max_bytes} bytes."
        )
    if errors:
        raise ValidationException(errors)


__all__ = [
    "FormRequest",
    "format_pydantic_errors",
    "validate_uploaded_file",
]
