"""Centralized API Resource serialization (thin Pydantic wrapper) and HTTP response helpers."""

from __future__ import annotations

import math
from collections.abc import AsyncIterable, Iterable, Sequence
from pathlib import Path
from typing import Any, Generic, TypeVar

from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import (
    FileResponse,
    JSONResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from pydantic import BaseModel

from app.core.Inertia import Inertia

TModel = TypeVar("TModel", bound=BaseModel)


class ApiResource(Generic[TModel]):
    """Thin Laravel-inspired resource wrapper delegating serialization to a Pydantic model."""

    schema: type[TModel]
    wrap: str | None = None

    def __init__(
        self,
        resource: Any,
        *,
        include_fields: set[str] | None = None,
        exclude_fields: set[str] | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        self.resource = resource
        self.include_fields = include_fields
        self.exclude_fields = exclude_fields
        self.extra = dict(extra or {})

    @staticmethod
    def when(condition: bool, value: Any, default: Any = None) -> Any:
        if condition:
            return value() if callable(value) else value
        return default() if callable(default) else default

    @staticmethod
    def when_loaded(obj: Any, relationship: str, serializer: Any = None) -> Any:
        """Include a SQLAlchemy relationship only if it is already loaded (avoids N+1 queries)."""
        state = getattr(obj, "__dict__", {})
        if relationship not in state:
            return None
        val = state[relationship]
        if val is None or serializer is None:
            return val
        if isinstance(val, list):
            return [serializer.model_validate(item).model_dump(mode="json") for item in val]
        return serializer.model_validate(val).model_dump(mode="json")

    def to_dict(self) -> dict[str, Any]:
        if isinstance(self.resource, BaseModel):
            model = self.resource
        elif hasattr(self, "schema"):
            model = self.schema.model_validate(self.resource, from_attributes=True)
        elif isinstance(self.resource, dict):
            data = dict(self.resource)
            data.update(self.extra)
            return jsonable_encoder(data)
        else:
            return jsonable_encoder(self.resource)

        data = model.model_dump(
            mode="json",
            include=self.include_fields,
            exclude=self.exclude_fields,
        )
        if self.extra:
            data.update(jsonable_encoder(self.extra))
        return data

    def to_response(self, *, status_code: int = 200, headers: dict[str, str] | None = None) -> JSONResponse:
        payload: Any = self.to_dict()
        if self.wrap:
            payload = {self.wrap: payload}
        return JSONResponse(content=payload, status_code=status_code, headers=headers)

    @classmethod
    def collection(
        cls,
        items: Sequence[Any],
        *,
        meta: dict[str, Any] | None = None,
        links: dict[str, Any] | None = None,
        wrap: str | None = "data",
    ) -> ResourceCollection:
        return ResourceCollection(cls, items, meta=meta, links=links, wrap=wrap)

    @classmethod
    def paginate(
        cls,
        items: Sequence[Any],
        *,
        total: int,
        page: int = 1,
        per_page: int = 20,
        base_url: str | None = None,
    ) -> PaginatedResource:
        return PaginatedResource(
            cls,
            items,
            total=total,
            page=page,
            per_page=per_page,
            base_url=base_url,
        )


class ResourceCollection:
    """Serialize a sequence of items using an `ApiResource` subclass or Pydantic model."""

    def __init__(
        self,
        resource_cls: type[ApiResource[Any]] | type[BaseModel],
        items: Sequence[Any],
        *,
        meta: dict[str, Any] | None = None,
        links: dict[str, Any] | None = None,
        wrap: str | None = "data",
    ) -> None:
        self.resource_cls = resource_cls
        self.items = list(items)
        self.meta = meta
        self.links = links
        self.wrap = wrap

    def _serialize_item(self, item: Any) -> Any:
        if isinstance(self.resource_cls, type) and issubclass(self.resource_cls, ApiResource):
            return self.resource_cls(item).to_dict()
        if isinstance(self.resource_cls, type) and issubclass(self.resource_cls, BaseModel):
            return self.resource_cls.model_validate(item, from_attributes=True).model_dump(mode="json")
        return jsonable_encoder(item)

    def to_dict(self) -> Any:
        serialized = [self._serialize_item(item) for item in self.items]
        if self.wrap is None and self.meta is None and self.links is None:
            return serialized
        envelope: dict[str, Any] = {self.wrap or "data": serialized}
        if self.meta is not None:
            envelope["meta"] = self.meta
        if self.links is not None:
            envelope["links"] = self.links
        return envelope

    def to_response(self, *, status_code: int = 200, headers: dict[str, str] | None = None) -> JSONResponse:
        return JSONResponse(content=self.to_dict(), status_code=status_code, headers=headers)


class PaginatedResource(ResourceCollection):
    """Standard Laravel-style paginated resource envelope (`data`, `meta`, `links`)."""

    def __init__(
        self,
        resource_cls: type[ApiResource[Any]] | type[BaseModel],
        items: Sequence[Any],
        *,
        total: int,
        page: int = 1,
        per_page: int = 20,
        base_url: str | None = None,
    ) -> None:
        safe_per_page = max(1, int(per_page))
        safe_page = max(1, int(page))
        last_page = max(1, math.ceil(total / safe_per_page)) if total > 0 else 1
        meta = {
            "current_page": safe_page,
            "per_page": safe_per_page,
            "total": total,
            "last_page": last_page,
            "has_more": safe_page < last_page,
        }
        links: dict[str, str | None] = {
            "first": f"{base_url}?page=1&per_page={safe_per_page}" if base_url else None,
            "last": f"{base_url}?page={last_page}&per_page={safe_per_page}" if base_url else None,
            "prev": (
                f"{base_url}?page={safe_page - 1}&per_page={safe_per_page}"
                if base_url and safe_page > 1
                else None
            ),
            "next": (
                f"{base_url}?page={safe_page + 1}&per_page={safe_per_page}"
                if base_url and safe_page < last_page
                else None
            ),
        }
        super().__init__(resource_cls, items, meta=meta, links=links, wrap="data")


# ------------------------------------------------------------------
# Standardized Response Helpers
# ------------------------------------------------------------------
def json_response(
    data: Any,
    *,
    status_code: int = 200,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(content=jsonable_encoder(data), status_code=status_code, headers=headers)


def no_content(headers: dict[str, str] | None = None) -> Response:
    return Response(status_code=204, headers=headers)


def redirect_response(url: str, *, status_code: int = 302, headers: dict[str, str] | None = None) -> RedirectResponse:
    return RedirectResponse(url=url, status_code=status_code, headers=headers)


def file_response(
    path: Path | str,
    *,
    media_type: str | None = None,
    headers: dict[str, str] | None = None,
) -> FileResponse:
    return FileResponse(path=str(path), media_type=media_type, headers=headers)


def download_response(
    path: Path | str,
    filename: str | None = None,
    *,
    media_type: str | None = None,
    headers: dict[str, str] | None = None,
) -> FileResponse:
    resolved = Path(path)
    return FileResponse(
        path=str(resolved),
        filename=filename or resolved.name,
        media_type=media_type,
        headers=headers,
    )


def stream_response(
    content: Iterable[bytes] | AsyncIterable[bytes],
    *,
    media_type: str = "application/octet-stream",
    status_code: int = 200,
    headers: dict[str, str] | None = None,
) -> StreamingResponse:
    return StreamingResponse(
        content=content,
        status_code=status_code,
        media_type=media_type,
        headers=headers,
    )


def inertia_response(
    request: Request,
    component: str,
    props: dict[str, Any] | None = None,
    *,
    status_code: int = 200,
    title: str | None = None,
) -> Response:
    return Inertia.render(request, component, props, status_code=status_code, title=title)


__all__ = [
    "ApiResource",
    "PaginatedResource",
    "ResourceCollection",
    "download_response",
    "file_response",
    "inertia_response",
    "json_response",
    "no_content",
    "redirect_response",
    "stream_response",
]
