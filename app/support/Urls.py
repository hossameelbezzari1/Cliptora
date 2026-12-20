"""Named route URL generation, signed URLs, and current route inspection helpers."""

from __future__ import annotations

import fnmatch
import hashlib
import hmac
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

from fastapi import Request
from fastapi.responses import RedirectResponse

from app.core.Config import settings
from app.exceptions.HttpExceptions import InvalidSignatureException, RouteNotFoundException
from app.http.routing.RouteRegistry import (
    RouteRegistry,
    get_current_route_meta,
    get_default_registry,
)

_PARAM_TOKEN_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)(?::[^}]+)?\}")


def _extract_param_value(val: Any) -> str:
    if hasattr(val, "get_route_key") and callable(val.get_route_key):
        return str(val.get_route_key())
    if hasattr(val, "id") and not isinstance(val, (int, str, float, bool)):
        return str(val.id)
    return str(val)


def route(
    name: str,
    *,
    absolute: bool = False,
    registry: RouteRegistry | None = None,
    **params: Any,
) -> str:
    """Generate a URL for a named route (e.g. `route('projects.show', project=15)`)."""
    reg = registry or get_default_registry()
    info = reg.named_routes.get(name)
    if info is None:
        raise RouteNotFoundException(f"Route [{name}] not defined.")

    remaining = dict(params)
    defaults = dict(getattr(info, "defaults", {}) or {})
    missing: list[str] = []

    def _substitute(match: re.Match[str]) -> str:
        param_name = match.group(1)
        if param_name in remaining and remaining[param_name] is not None:
            raw = remaining.pop(param_name)
            return quote(_extract_param_value(raw), safe="")
        if param_name in defaults and defaults[param_name] is not None:
            return quote(_extract_param_value(defaults[param_name]), safe="")
        missing.append(param_name)
        return match.group(0)

    path = _PARAM_TOKEN_RE.sub(_substitute, info.fastapi_path)

    domain = getattr(info, "domain", None)
    resolved_domain = _PARAM_TOKEN_RE.sub(_substitute, domain) if domain else None

    if missing:
        raise ValueError(
            f"Missing required parameter(s) {missing} for route [{name}]."
        )

    # Optional query string from extra kwargs
    query_pairs: list[tuple[str, str]] = []
    for k, v in remaining.items():
        if v is None:
            continue
        if isinstance(v, (list, tuple)):
            for item in v:
                query_pairs.append((k, str(item)))
        else:
            query_pairs.append((k, str(v)))

    qs = urlencode(query_pairs)
    relative = f"{path}?{qs}" if qs else path

    if resolved_domain:
        scheme = "https" if settings().production else "http"
        return f"{scheme}://{resolved_domain}{relative}"

    if absolute:
        base = settings().frontend_origin.rstrip("/")
        return f"{base}{relative}"
    return relative


def url(path: str = "/", *, absolute: bool = False, **query: Any) -> str:
    """Generate an application URL for a relative path with optional query parameters."""
    clean = "/" + path.lstrip("/") if path else "/"
    filtered = {k: v for k, v in query.items() if v is not None}
    qs = urlencode(filtered, doseq=True)
    relative = f"{clean}?{qs}" if qs else clean
    if absolute:
        return f"{settings().frontend_origin.rstrip('/')}{relative}"
    return relative


def _compute_signature(target_url: str, secret: str | None = None) -> str:
    key = (secret if secret is not None else settings().secret_key).encode("utf-8")
    return hmac.new(key, target_url.encode("utf-8"), hashlib.sha256).hexdigest()


def _canonical_url_for_signing(raw_url: str) -> str:
    parts = urlsplit(raw_url)
    query_items = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k != "signature"]
    query_items.sort(key=lambda pair: (pair[0], pair[1]))
    normalized_query = urlencode(query_items)
    # Sign path + sorted query (host-agnostic so reverse proxies / TestClient match reliably)
    return urlunsplit(("", "", parts.path or "/", normalized_query, ""))


def signed_route(
    name: str,
    *,
    expiration: int | timedelta | datetime | None = None,
    absolute: bool = False,
    registry: RouteRegistry | None = None,
    **params: Any,
) -> str:
    """Generate an HMAC-SHA256 signed URL for a named route."""
    query_params = dict(params)
    if expiration is not None:
        if isinstance(expiration, timedelta):
            expires_ts = int(time.time() + expiration.total_seconds())
        elif isinstance(expiration, datetime):
            dt = expiration if expiration.tzinfo else expiration.replace(tzinfo=timezone.utc)
            expires_ts = int(dt.timestamp())
        else:
            expires_ts = int(time.time() + int(expiration))
        query_params["expires"] = expires_ts

    unsigned = route(name, absolute=absolute, registry=registry, **query_params)
    canonical = _canonical_url_for_signing(unsigned)
    signature = _compute_signature(canonical)
    sep = "&" if "?" in unsigned else "?"
    return f"{unsigned}{sep}signature={signature}"


def temporary_signed_route(
    name: str,
    expiration: int | timedelta | datetime,
    *,
    absolute: bool = False,
    registry: RouteRegistry | None = None,
    **params: Any,
) -> str:
    """Generate a time-limited HMAC-SHA256 signed URL."""
    return signed_route(
        name,
        expiration=expiration,
        absolute=absolute,
        registry=registry,
        **params,
    )


def has_valid_signature(request: Request, *, require_expiry: bool = False) -> bool:
    """Verify the HMAC signature (and optional expiration) on an incoming request."""
    signature = request.query_params.get("signature")
    if not signature:
        return False

    expires_raw = request.query_params.get("expires")
    if require_expiry and not expires_raw:
        return False
    if expires_raw is not None:
        try:
            expires_ts = int(expires_raw)
        except ValueError:
            return False
        if time.time() > expires_ts:
            return False

    canonical = _canonical_url_for_signing(str(request.url))
    expected = _compute_signature(canonical)
    return hmac.compare_digest(signature, expected)


def verify_signed_url(request: Request, *, require_expiry: bool = False) -> None:
    if not has_valid_signature(request, require_expiry=require_expiry):
        raise InvalidSignatureException("Invalid or expired signature.")


def redirect_to_route(
    name: str,
    *,
    status_code: int = 302,
    registry: RouteRegistry | None = None,
    **params: Any,
) -> RedirectResponse:
    return RedirectResponse(url=route(name, registry=registry, **params), status_code=status_code)


def current_route() -> dict[str, Any] | None:
    return get_current_route_meta()


def current_route_name() -> str | None:
    meta = get_current_route_meta()
    return meta.get("name") if meta else None


def route_is(*patterns: str) -> bool:
    name = current_route_name()
    if not name:
        return False
    return any(fnmatch.fnmatch(name, pat) for pat in patterns)


def has_route(name: str, *, registry: RouteRegistry | None = None) -> bool:
    reg = registry or get_default_registry()
    return name in reg.named_routes


__all__ = [
    "current_route",
    "current_route_name",
    "has_route",
    "has_valid_signature",
    "redirect_to_route",
    "route",
    "route_is",
    "signed_route",
    "temporary_signed_route",
    "url",
    "verify_signed_url",
]
