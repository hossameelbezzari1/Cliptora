"""Built-in OOP Global ASGI Middleware, Route-Level Middleware, and Typed Middleware Groups.

Global ASGI middleware:
- RequestId
- SecurityHeaders
- TrustedProxy
- RequestSizeLimit
- MaintenanceMode
- RequestLogging

Route-level Middleware subclasses (all support `.with_options(...)`):
- RequestContext
- Authenticate (with `AuthGuard.SESSION`, `AuthGuard.TOKEN`, `AuthGuard.OPTIONAL`)
- RedirectIfAuthenticated
- EnsureEmailVerified
- SubstituteBindings
- Authorize (accepts direct policy method e.g. `ProjectPolicy.update` or gate callable)
- EnsureRole
- EnsurePermission
- ThrottleRequests (accepts `RateLimit` enum or `limit=..., minutes=...`)
- VerifySignature (supports `temporary=True`)
- HandleInertiaRequests
- VerifyWebhookSignature

Typed Middleware Groups:
- WebMiddlewareGroup
- ApiMiddlewareGroup
- WebhookMiddlewareGroup
"""

from __future__ import annotations

import hashlib
import hmac
import html
import inspect
import secrets
import time
from collections.abc import Callable
from enum import Enum
from typing import Any
from urllib.parse import quote

from fastapi import Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from sqlalchemy.orm import DeclarativeBase, Session

from app.core.AppLogging import Log
from app.core.Config import settings
from app.core.Database import SessionLocal, get_db
from app.core.Inertia import always
from app.core.Security import SESSION_COOKIE, current_user, optional_user, user_from_session
from app.exceptions.HttpExceptions import (
    AuthenticationException,
    AuthorizationException,
    HttpException,
    ModelNotFoundException,
    ThrottleRequestsException,
)
from app.http.ResponseNegotiation import expects_json
from app.http.middleware.Pipeline import (
    ConfiguredMiddleware,
    Middleware,
    MiddlewareGroup,
    NextHandler,
)
from app.http.resources.UserResource import UserResource
from app.policies.Gate import Gate, Policy, user_has_permission, user_has_role
from app.support.RateLimiter import RateLimit, RateLimiter


class AuthGuard(str, Enum):
    """Typed authentication guards."""

    SESSION = "session"
    TOKEN = "token"
    OPTIONAL = "optional"


# ==================================================================
# Shared Helpers (DI-override-aware user & DB resolution + safe redirects)
# ==================================================================

def safe_login_redirect(request: Request, login_path: str = "/login") -> RedirectResponse:
    """Build a safe, open-redirect-proof login redirect preserving the intended internal URL."""
    path = request.url.path or "/dashboard"
    if not path.startswith("/") or path.startswith("//"):
        path = "/dashboard"
    query = request.url.query
    target = f"{path}?{query}" if query else path
    if target in {"/", "/dashboard", login_path}:
        return RedirectResponse(url=login_path, status_code=302)
    return RedirectResponse(url=f"{login_path}?from={quote(target, safe='/?=&')}", status_code=302)


def _resolve_db_session(request: Request):
    """Open a DB session honoring `app.dependency_overrides[get_db]` in tests."""
    overrides = getattr(request.app, "dependency_overrides", {}) or {}
    override = overrides.get(get_db)
    if override is not None:
        gen = override()
        if inspect.isgenerator(gen):
            db = next(gen)
            return db, gen
        return gen, None
    db = SessionLocal()
    return db, None


def _close_db_session(db: Session, gen: Any) -> None:
    if gen is not None:
        try:
            next(gen)
        except StopIteration:
            pass
    else:
        db.close()


def resolve_request_user(request: Request, *, guard: AuthGuard = AuthGuard.SESSION) -> Any:
    """Resolve the authenticated user for the current request, reusing existing Security."""
    cached = getattr(request.state, "_auth_resolved", False)
    if cached:
        return getattr(request.state, "user", None)

    overrides = getattr(request.app, "dependency_overrides", {}) or {}
    if optional_user in overrides:
        user = overrides[optional_user]()
        request.state.user = user
        request.state._auth_resolved = True
        return user
    if current_user in overrides:
        try:
            user = overrides[current_user]()
            request.state.user = user
            request.state._auth_resolved = True
            return user
        except Exception:
            pass

    token: str | None = None
    if guard in {AuthGuard.SESSION, AuthGuard.OPTIONAL}:
        token = request.cookies.get(SESSION_COOKIE)
    elif guard is AuthGuard.TOKEN:
        auth = request.headers.get("authorization", "").strip()
        if auth.lower().startswith("bearer "):
            token = auth[7:].strip()

    if not token:
        request.state.user = None
        request.state._auth_resolved = True
        return None

    db, gen = _resolve_db_session(request)
    try:
        user = user_from_session(db, token)
        if user is not None and gen is None:
            db.expunge(user)
        request.state.user = user
        request.state._auth_resolved = True
        return user
    finally:
        _close_db_session(db, gen)


# ==================================================================
# Global ASGI Middleware
# ==================================================================

class RequestId:
    """Assign a unique `X-Request-ID` to every HTTP request and echo it on responses."""

    def __init__(self, app: Any, header_name: str = "X-Request-ID") -> None:
        self.app = app
        self.header_name = header_name
        self._header_bytes = header_name.lower().encode("latin1")

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            return await self.app(scope, receive, send)

        incoming_id = ""
        for k, v in scope.get("headers") or ():
            if k.lower() == self._header_bytes:
                candidate = v.decode("latin1").strip()
                if candidate and len(candidate) <= 128:
                    incoming_id = candidate
                break

        request_id = incoming_id or secrets.token_hex(12)
        state = scope.setdefault("state", {})
        state["request_id"] = request_id

        async def _send_with_id(message: dict[str, Any]) -> None:
            if message.get("type") == "http.response.start":
                headers = list(message.get("headers") or [])
                if not any(k.lower() == self._header_bytes for k, _ in headers):
                    headers.append((self._header_bytes, request_id.encode("latin1")))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, _send_with_id)


class SecurityHeaders:
    """Attach baseline HTTP security headers without breaking existing app/Vite behavior."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            return await self.app(scope, receive, send)

        async def _send_with_headers(message: dict[str, Any]) -> None:
            if message.get("type") == "http.response.start":
                headers = list(message.get("headers") or [])
                existing = {k.lower() for k, _ in headers}
                defaults = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"SAMEORIGIN"),
                    (b"referrer-policy", b"strict-origin-when-cross-origin"),
                ]
                if settings().production:
                    defaults.append(
                        (b"strict-transport-security", b"max-age=31536000; includeSubDomains")
                    )
                for key, val in defaults:
                    if key not in existing:
                        headers.append((key, val))
                message["headers"] = headers
            await send(message)

        await self.app(scope, receive, _send_with_headers)


class TrustedProxy:
    """Honor `X-Forwarded-Proto` / `X-Forwarded-For` ONLY from explicitly trusted proxies."""

    def __init__(self, app: Any, trusted_proxies: tuple[str, ...] = ("127.0.0.1", "::1")) -> None:
        self.app = app
        self.trusted_proxies = set(trusted_proxies)

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") in {"http", "websocket"}:
            client = scope.get("client")
            client_host = client[0] if client else ""
            is_trusted = "*" in self.trusted_proxies or client_host in self.trusted_proxies
            state = scope.setdefault("state", {})
            state["trusted_proxy"] = is_trusted
            if is_trusted:
                headers = {k.lower(): v.decode("latin1") for k, v in (scope.get("headers") or ())}
                proto = headers.get(b"x-forwarded-proto", "").split(",")[0].strip().lower()
                if proto in {"http", "https"}:
                    scope["scheme"] = proto
        await self.app(scope, receive, send)


class RequestSizeLimit:
    """Enforce a global maximum Content-Length guard (returns 413 Payload Too Large)."""

    def __init__(self, app: Any, max_bytes: int | None = None) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") == "http":
            limit = self.max_bytes
            if limit is None:
                limit = max(settings().max_upload_mb, settings().workflow_max_upload_mb) * 1024 * 1024
            for k, v in scope.get("headers") or ():
                if k.lower() == b"content-length":
                    try:
                        if int(v.decode("latin1")) > limit:
                            resp = JSONResponse(
                                {"detail": "Request payload is too large."},
                                status_code=413,
                            )
                            return await resp(scope, receive, send)
                    except ValueError:
                        pass
                    break
        await self.app(scope, receive, send)


class MaintenanceMode:
    """Laravel-style APP_MAINTENANCE_MODE gate returning 503 except /api/v1/health."""

    def __init__(self, app: Any, settings_provider: Callable[[], Any] | None = None) -> None:
        self.app = app
        self._settings_provider = settings_provider

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") == "http":
            cfg = self._settings_provider() if self._settings_provider else settings()
            path = scope.get("path", "")
            if cfg.app_maintenance_mode and path != "/api/v1/health":
                headers = {
                    k.decode("latin1").lower(): v.decode("latin1")
                    for k, v in (scope.get("headers") or [])
                }
                wants_json = path.startswith("/api/") or "application/json" in headers.get("accept", "")
                if wants_json:
                    response: Response = JSONResponse(
                        {
                            "detail": f"{cfg.app_name} is currently under maintenance.",
                            "maintenance": True,
                        },
                        status_code=503,
                        headers={"Retry-After": "60"},
                    )
                else:
                    safe_name = html.escape(cfg.app_name, quote=False)
                    response = HTMLResponse(
                        f"<!doctype html><html lang='{html.escape(cfg.app_locale)}'><head><meta charset='UTF-8'/>"
                        f"<title>{safe_name} — Maintenance</title></head>"
                        f"<body style='font-family:system-ui,sans-serif;display:grid;place-items:center;"
                        f"min-height:100vh;margin:0;background:#101214;color:#f3f4f6'>"
                        f"<main style='text-align:center;max-width:420px;padding:24px'>"
                        f"<h1 style='margin:0 0 8px'>{safe_name} is under maintenance</h1>"
                        f"<p style='margin:0;color:#9ca3af'>We will be back shortly.</p></main></body></html>",
                        status_code=503,
                        headers={"Retry-After": "60"},
                    )
                return await response(scope, receive, send)
        await self.app(scope, receive, send)


class RequestLogging:
    """Optional request timing & status logger."""

    def __init__(self, app: Any, enabled: bool = False) -> None:
        self.app = app
        self.enabled = enabled

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if not self.enabled or scope.get("type") != "http":
            return await self.app(scope, receive, send)
        start = time.perf_counter()
        status_code = 500

        async def _capture(message: dict[str, Any]) -> None:
            nonlocal status_code
            if message.get("type") == "http.response.start":
                status_code = int(message.get("status", 500))
            await send(message)

        try:
            await self.app(scope, receive, _capture)
        finally:
            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            req_id = (scope.get("state") or {}).get("request_id", "-")
            Log.info(
                f"{scope.get('method', 'GET')} {scope.get('path', '/')} -> {status_code} ({elapsed_ms}ms)",
                {"request_id": req_id},
            )


# ==================================================================
# Route-Level OOP Middleware (Before + After Processing)
# ==================================================================

class RequestContext(Middleware):
    """Initialize request-scoped timing and metadata."""

    async def handle(self, request: Request, call_next: NextHandler, **options: Any) -> Response:
        request.state.started_at = time.perf_counter()
        return await call_next(request)


class Authenticate(Middleware):
    """Typed authentication middleware (`Authenticate` or `Authenticate.with_options(guard=AuthGuard.TOKEN)`)."""

    @classmethod
    def optional(cls) -> ConfiguredMiddleware:
        return cls.with_options(guard=AuthGuard.OPTIONAL)

    async def handle(
        self,
        request: Request,
        call_next: NextHandler,
        *,
        guard: AuthGuard = AuthGuard.SESSION,
        redirect_to: str = "/login",
        **options: Any,
    ) -> Response:
        user = resolve_request_user(request, guard=guard)
        if user is None and guard is not AuthGuard.OPTIONAL:
            if not expects_json(request):
                return safe_login_redirect(request, redirect_to)
            raise AuthenticationException(
                "Please sign in.",
                redirect_to=redirect_to,
                guards=[guard.value],
            )
        return await call_next(request)


class RedirectIfAuthenticated(Middleware):
    """Guest-only middleware redirecting authenticated web users to `/dashboard`."""

    async def handle(
        self,
        request: Request,
        call_next: NextHandler,
        *,
        redirect_to: str = "/dashboard",
        **options: Any,
    ) -> Response:
        user = resolve_request_user(request)
        if user is not None:
            if expects_json(request):
                raise AuthorizationException("Already authenticated.")
            return RedirectResponse(url=redirect_to, status_code=302)
        return await call_next(request)


class EnsureEmailVerified(Middleware):
    """Ensure the authenticated user has a verified email address."""

    async def handle(self, request: Request, call_next: NextHandler, **options: Any) -> Response:
        user = resolve_request_user(request)
        if user is None:
            raise AuthenticationException("Please sign in.")
        if hasattr(user, "email_verified_at") and getattr(user, "email_verified_at") is None:
            raise AuthorizationException("Your email address is not verified.")
        if hasattr(user, "is_verified") and getattr(user, "is_verified") is False:
            raise AuthorizationException("Your email address is not verified.")
        return await call_next(request)


class SubstituteBindings(Middleware):
    """Resolve SQLAlchemy/Enum/explicit route model bindings before authorization & controller."""

    async def handle(self, request: Request, call_next: NextHandler, **options: Any) -> Response:
        specs = getattr(request.state, "route_binding_specs", None) or {}
        if not specs:
            return await call_next(request)

        scoped = bool(getattr(request.state, "route_scoped_bindings", False))
        route_missing_cb = getattr(request.state, "route_missing_callback", None)
        resolved: dict[str, Any] = {}
        parent_model: DeclarativeBase | None = None

        from app.http.routing.ModelBinding import resolve_model_instance

        db, gen = _resolve_db_session(request)
        try:
            for param_name, spec in specs.items():
                raw_val = request.path_params.get(param_name)
                try:
                    instance = resolve_model_instance(
                        db,
                        spec,
                        raw_val,
                        parent_model=parent_model,
                        scoped=scoped,
                        request=request,
                    )
                except ModelNotFoundException:
                    cb = spec.missing_callback or route_missing_cb
                    if cb is not None:
                        result = cb(request)
                        if inspect.isawaitable(result):
                            result = await result
                        if isinstance(result, Response):
                            return result
                    raise
                if isinstance(instance, DeclarativeBase):
                    if gen is None:
                        db.expunge(instance)
                    parent_model = instance
                resolved[param_name] = instance

            request.state.route_bindings = resolved
        finally:
            _close_db_session(db, gen)

        return await call_next(request)


def _resolve_policy_owner_class(policy_method: Callable[..., Any]) -> type[Policy] | None:
    """Resolve the owning `Policy` subclass for an unbound policy method like `ProjectPolicy.update`."""
    qual = getattr(policy_method, "__qualname__", "")
    module = inspect.getmodule(policy_method)
    if module and "." in qual:
        cls_name = qual.rsplit(".", 1)[0]
        candidate = getattr(module, cls_name, None)
        if isinstance(candidate, type) and issubclass(candidate, Policy):
            return candidate
    return None


class Authorize(Middleware):
    """Typed policy/gate authorization middleware (`Route.can(ProjectPolicy.update)`)."""

    async def handle(
        self,
        request: Request,
        call_next: NextHandler,
        *,
        policy_method: Callable[..., Any] | None = None,
        param: str | None = None,
        **options: Any,
    ) -> Response:
        if policy_method is None:
            return await call_next(request)

        user = resolve_request_user(request)
        if user is None:
            raise AuthenticationException("Please sign in.")

        bindings: dict[str, Any] = getattr(request.state, "route_bindings", None) or {}
        policy_cls = _resolve_policy_owner_class(policy_method)

        if policy_cls is not None:
            ability = policy_method.__name__
            policy_instance = policy_cls()
            before = policy_instance.before(user, ability)
            if before is True:
                return await call_next(request)
            if before is False:
                raise AuthorizationException("This action is unauthorized.", ability=ability)

            sig = inspect.signature(policy_method)
            # Signature for unbound method on Policy: (self, user, resource?)
            params_list = list(sig.parameters.values())
            needs_resource = len(params_list) >= 3
            if needs_resource:
                target = None
                if param and param in bindings:
                    target = bindings[param]
                elif len(bindings) == 1:
                    target = next(iter(bindings.values()))
                else:
                    # Try matching a bound model whose registered policy is policy_cls
                    for bound in bindings.values():
                        registered = Gate.get_policy_for(bound)
                        if registered is not None and type(registered) is policy_cls:
                            target = bound
                            break
                allowed = bool(policy_method(policy_instance, user, target))
            else:
                allowed = bool(policy_method(policy_instance, user))

            if not allowed:
                raise AuthorizationException("This action is unauthorized.", ability=ability)
            return await call_next(request)

        # Direct gate callable `(user, *args) -> bool`
        target = bindings.get(param) if param else None
        allowed = bool(policy_method(user, target) if target is not None else policy_method(user))
        if not allowed:
            raise AuthorizationException(
                "This action is unauthorized.",
                ability=getattr(policy_method, "__name__", None),
            )
        return await call_next(request)


class EnsureRole(Middleware):
    """Typed role check middleware (`EnsureRole.with_options(roles=('admin',))`)."""

    async def handle(
        self,
        request: Request,
        call_next: NextHandler,
        *,
        roles: tuple[str, ...] = (),
        **options: Any,
    ) -> Response:
        user = resolve_request_user(request)
        if user is None:
            raise AuthenticationException("Please sign in.")
        if roles and not user_has_role(user, *roles):
            raise AuthorizationException("Insufficient role for this action.")
        return await call_next(request)


class EnsurePermission(Middleware):
    """Typed permission check middleware (`EnsurePermission.with_options(permissions=('projects.edit',))`)."""

    async def handle(
        self,
        request: Request,
        call_next: NextHandler,
        *,
        permissions: tuple[str, ...] = (),
        **options: Any,
    ) -> Response:
        user = resolve_request_user(request)
        if user is None:
            raise AuthenticationException("Please sign in.")
        for perm in permissions:
            if not user_has_permission(user, perm):
                raise AuthorizationException(f"Missing required permission: {perm}.")
        return await call_next(request)


class ThrottleRequests(Middleware):
    """Typed rate-limiting middleware (`ThrottleRequests.with_options(limit=60, minutes=1)`
    or `ThrottleRequests.with_options(limiter=RateLimit.LOGIN)`).
    """

    async def handle(
        self,
        request: Request,
        call_next: NextHandler,
        *,
        limiter: RateLimit | None = None,
        limit: int | None = None,
        minutes: int = 1,
        prefix: str | None = None,
        **options: Any,
    ) -> Response:
        allowed, max_attempts, remaining, retry_after = RateLimiter.check(
            request,
            limiter=limiter,
            limit=limit,
            minutes=minutes,
            prefix=prefix,
        )
        if not allowed:
            raise ThrottleRequestsException(
                "Too Many Attempts.",
                retry_after=retry_after,
                limit=max_attempts,
                remaining=0,
            )
        response = await call_next(request)
        response.headers.setdefault("X-RateLimit-Limit", str(max_attempts))
        response.headers.setdefault("X-RateLimit-Remaining", str(remaining))
        return response


class VerifySignature(Middleware):
    """Verify HMAC-SHA256 signed URLs (`VerifySignature` or `VerifySignature.with_options(temporary=True)`)."""

    async def handle(
        self,
        request: Request,
        call_next: NextHandler,
        *,
        temporary: bool = False,
        **options: Any,
    ) -> Response:
        from app.support.Urls import verify_signed_url

        verify_signed_url(request, require_expiry=temporary)
        return await call_next(request)


class HandleInertiaRequests(Middleware):
    """Centralized per-request Inertia shared props (`auth`, `app`, `flash`, `errors`).

    Computes auth state strictly per request so one user's data can never leak to another.
    """

    async def handle(self, request: Request, call_next: NextHandler, **options: Any) -> Response:
        user = resolve_request_user(request)
        request.state.inertia_shared = {
            "auth": always({"user": UserResource.make(user)}),
            "app": always(settings().public_app_config()),
            "flash": always(getattr(request.state, "flash", {})),
            "errors": always(getattr(request.state, "validation_errors", {})),
        }
        return await call_next(request)


class VerifyWebhookSignature(Middleware):
    """Provider-aware HMAC webhook signature + optional timestamp replay protection."""

    _REPLAY_WINDOW_SECONDS = 300

    async def handle(
        self,
        request: Request,
        call_next: NextHandler,
        *,
        provider: str = "default",
        **options: Any,
    ) -> Response:
        secret_header = request.headers.get("x-webhook-signature", "").strip()
        timestamp_raw = request.headers.get("x-webhook-timestamp", "").strip()

        if timestamp_raw:
            try:
                ts = int(timestamp_raw)
            except ValueError as exc:
                raise HttpException(400, "Invalid webhook timestamp.", code="invalid_webhook_timestamp") from exc
            if abs(time.time() - ts) > self._REPLAY_WINDOW_SECONDS:
                raise HttpException(403, "Webhook timestamp outside replay window.", code="webhook_replay")

        body = await request.body()
        secret = settings().secret_key
        signing_payload = (
            f"{timestamp_raw}.{body.decode('utf-8', errors='replace')}"
            if timestamp_raw
            else body.decode("utf-8", errors="replace")
        )
        expected = hmac.new(
            secret.encode("utf-8"),
            signing_payload.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

        if not secret_header or not hmac.compare_digest(secret_header, expected):
            raise HttpException(
                403,
                f"Invalid webhook signature for provider '{provider}'.",
                code="invalid_webhook_signature",
            )
        return await call_next(request)


# ==================================================================
# Typed Default Middleware Groups
# ==================================================================

class WebMiddlewareGroup(MiddlewareGroup):
    middlewares = (RequestContext, SubstituteBindings, HandleInertiaRequests)


class ApiMiddlewareGroup(MiddlewareGroup):
    middlewares = (RequestContext, SubstituteBindings)


class WebhookMiddlewareGroup(MiddlewareGroup):
    middlewares = (
        RequestContext,
        ThrottleRequests.with_options(limiter=RateLimit.WEBHOOKS),
    )


# Clean aliases preserving internal continuity
RequestIdMiddleware = RequestId
SecurityHeadersMiddleware = SecurityHeaders
TrustedProxyMiddleware = TrustedProxy
RequestSizeLimitMiddleware = RequestSizeLimit
MaintenanceModeMiddleware = MaintenanceMode
RequestLoggingMiddleware = RequestLogging
RequestContextMiddleware = RequestContext
AuthenticateMiddleware = Authenticate
GuestMiddleware = RedirectIfAuthenticated
VerifiedMiddleware = EnsureEmailVerified
SubstituteBindingsMiddleware = SubstituteBindings
AuthorizeMiddleware = Authorize
RoleMiddleware = EnsureRole
PermissionMiddleware = EnsurePermission
ThrottleRequestsMiddleware = ThrottleRequests
ValidateSignatureMiddleware = VerifySignature
HandleInertiaRequestsMiddleware = HandleInertiaRequests
VerifyWebhookSignatureMiddleware = VerifyWebhookSignature


__all__ = [
    "ApiMiddlewareGroup",
    "AuthGuard",
    "Authenticate",
    "AuthenticateMiddleware",
    "Authorize",
    "AuthorizeMiddleware",
    "EnsureEmailVerified",
    "EnsurePermission",
    "EnsureRole",
    "GuestMiddleware",
    "HandleInertiaRequests",
    "HandleInertiaRequestsMiddleware",
    "MaintenanceMode",
    "MaintenanceModeMiddleware",
    "PermissionMiddleware",
    "RedirectIfAuthenticated",
    "RequestContext",
    "RequestContextMiddleware",
    "RequestId",
    "RequestIdMiddleware",
    "RequestLogging",
    "RequestLoggingMiddleware",
    "RequestSizeLimit",
    "RequestSizeLimitMiddleware",
    "RoleMiddleware",
    "SecurityHeaders",
    "SecurityHeadersMiddleware",
    "SubstituteBindings",
    "SubstituteBindingsMiddleware",
    "ThrottleRequests",
    "ThrottleRequestsMiddleware",
    "TrustedProxy",
    "TrustedProxyMiddleware",
    "ValidateSignatureMiddleware",
    "VerifiedMiddleware",
    "VerifySignature",
    "VerifyWebhookSignature",
    "VerifyWebhookSignatureMiddleware",
    "WebMiddlewareGroup",
    "WebhookMiddlewareGroup",
    "resolve_request_user",
    "safe_login_redirect",
]
