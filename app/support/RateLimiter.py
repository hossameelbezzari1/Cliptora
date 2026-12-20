"""Centralized Laravel-inspired Rate Limiter with typed RateLimit definitions."""

from __future__ import annotations

import hashlib
import math
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Any

from fastapi import Request


class RateLimit(str, Enum):
    """Typed rate limiter identifiers (replaces string aliases like `'login'`)."""

    LOGIN = "login"
    API = "api"
    UPLOADS = "uploads"
    WEBHOOKS = "webhooks"
    CREDENTIALS = "credentials"
    PASSWORD_RESET = "password-reset"


@dataclass
class Limit:
    """Rate limit definition (max attempts per decay window + bucket key)."""

    max_attempts: int
    decay_seconds: int = 60
    key: str = ""

    @classmethod
    def per_second(cls, max_attempts: int, decay_seconds: int = 1) -> Limit:
        return cls(max_attempts=max_attempts, decay_seconds=max(1, decay_seconds))

    @classmethod
    def per_minute(cls, max_attempts: int, decay_minutes: int = 1) -> Limit:
        return cls(max_attempts=max_attempts, decay_seconds=max(1, decay_minutes * 60))

    @classmethod
    def per_hour(cls, max_attempts: int, decay_hours: int = 1) -> Limit:
        return cls(max_attempts=max_attempts, decay_seconds=max(1, decay_hours * 3600))

    def by(self, key: Any) -> Limit:
        self.key = str(key)
        return self


class MemoryRateLimitStore:
    """Thread-safe fixed-window in-memory rate limit store."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._buckets: dict[str, tuple[int, float]] = {}

    def hit(self, key: str, max_attempts: int, decay_seconds: int) -> tuple[bool, int, int]:
        now = time.monotonic()
        with self._lock:
            count, expires_at = self._buckets.get(key, (0, 0.0))
            if now >= expires_at:
                count = 0
                expires_at = now + decay_seconds
            count += 1
            self._buckets[key] = (count, expires_at)
            remaining = max(0, max_attempts - count)
            retry_after = max(1, int(math.ceil(expires_at - now)))
            return (count <= max_attempts), remaining, retry_after

    def clear(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._buckets.clear()
            else:
                self._buckets.pop(key, None)


class RedisRateLimitStore:
    """Shared Redis store for multi-worker rate limit enforcement with graceful fallback."""

    def __init__(self, redis_url: str, fallback: MemoryRateLimitStore) -> None:
        self._redis_url = redis_url
        self._fallback = fallback
        self._client: Any = None

    def _get_client(self) -> Any:
        if self._client is None:
            import redis

            self._client = redis.Redis.from_url(
                self._redis_url,
                socket_connect_timeout=0.5,
                socket_timeout=0.5,
                decode_responses=True,
            )
        return self._client

    def hit(self, key: str, max_attempts: int, decay_seconds: int) -> tuple[bool, int, int]:
        try:
            client = self._get_client()
            redis_key = f"ratelimit:{key}"
            pipe = client.pipeline()
            pipe.incr(redis_key)
            pipe.ttl(redis_key)
            count, ttl = pipe.execute()
            if ttl is None or ttl < 0:
                client.expire(redis_key, decay_seconds)
                ttl = decay_seconds
            remaining = max(0, max_attempts - int(count))
            retry_after = max(1, int(ttl))
            return (int(count) <= max_attempts), remaining, retry_after
        except Exception:
            return self._fallback.hit(key, max_attempts, decay_seconds)

    def clear(self, key: str | None = None) -> None:
        self._fallback.clear(key)


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    if forwarded and getattr(request.state, "trusted_proxy", False):
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "127.0.0.1"


def default_identity_key(request: Request) -> str:
    user = getattr(request.state, "user", None)
    if user is not None and getattr(user, "id", None) is not None:
        return f"user:{user.id}"
    auth_header = request.headers.get("authorization", "").strip()
    if auth_header:
        digest = hashlib.sha256(auth_header.encode("utf-8")).hexdigest()[:16]
        return f"token:{digest}"
    return f"ip:{client_ip(request)}"


class RateLimiterRegistry:
    """Typed rate limiter registry inspired by Laravel's `RateLimiter::for()`."""

    def __init__(self) -> None:
        self._limiters: dict[RateLimit, Callable[[Request], Limit | list[Limit]]] = {}
        self._memory = MemoryRateLimitStore()
        self._store: Any = self._memory
        self._configure_store()
        self._register_defaults()

    def _configure_store(self) -> None:
        driver = os.environ.get("RATE_LIMIT_STORE", "memory").strip().lower()
        if driver == "redis":
            from app.core.Config import settings

            self._store = RedisRateLimitStore(settings().redis_url, self._memory)
        else:
            self._store = self._memory

    def _register_defaults(self) -> None:
        self.for_(RateLimit.LOGIN, lambda req: Limit.per_minute(10).by(f"login:{client_ip(req)}"))
        self.for_(RateLimit.API, lambda req: Limit.per_minute(120).by(f"api:{default_identity_key(req)}"))
        self.for_(RateLimit.UPLOADS, lambda req: Limit.per_minute(30).by(f"uploads:{default_identity_key(req)}"))
        self.for_(
            RateLimit.WEBHOOKS,
            lambda req: Limit.per_minute(120).by(
                f"webhooks:{req.path_params.get('provider', 'default')}:{client_ip(req)}"
            ),
        )
        self.for_(
            RateLimit.CREDENTIALS,
            lambda req: Limit.per_minute(30).by(f"credentials:{default_identity_key(req)}"),
        )
        self.for_(
            RateLimit.PASSWORD_RESET,
            lambda req: Limit.per_minute(5).by(f"password-reset:{client_ip(req)}"),
        )

    def for_(self, limiter: RateLimit, callback: Callable[[Request], Limit | list[Limit]]) -> None:
        if not isinstance(limiter, RateLimit):
            raise TypeError(f"Expected RateLimit enum, got {type(limiter).__name__}")
        self._limiters[limiter] = callback

    def limiter(self, name: RateLimit) -> Callable[[Request], Limit | list[Limit]] | None:
        return self._limiters.get(name)

    def check(
        self,
        request: Request,
        *,
        limiter: RateLimit | None = None,
        limit: int | None = None,
        minutes: int = 1,
        prefix: str | None = None,
    ) -> tuple[bool, int, int, int]:
        """Evaluate typed rate limits for a request.
        Returns `(allowed, max_attempts, remaining, retry_after)`.
        """
        if limiter is not None:
            factory = self._limiters.get(limiter)
            if factory is None:
                raise ValueError(f"Unregistered rate limiter: {limiter}")
            raw = factory(request)
            limits = raw if isinstance(raw, list) else [raw]
            for lim in limits:
                if not lim.key:
                    lim.key = f"{limiter.value}:{default_identity_key(request)}"
        else:
            max_attempts = int(limit if limit is not None else 60)
            bucket_prefix = prefix or request.url.path
            limits = [
                Limit.per_minute(max_attempts, max(1, int(minutes))).by(
                    f"throttle:{bucket_prefix}:{default_identity_key(request)}"
                )
            ]

        min_remaining = 10**9
        applied_limit = 60
        max_retry = 0
        for lim in limits:
            allowed, remaining, retry_after = self._store.hit(
                lim.key,
                lim.max_attempts,
                lim.decay_seconds,
            )
            applied_limit = lim.max_attempts
            min_remaining = min(min_remaining, remaining)
            if not allowed:
                max_retry = max(max_retry, retry_after)
                return False, lim.max_attempts, 0, max_retry
        return True, applied_limit, (0 if min_remaining == 10**9 else min_remaining), max_retry

    def clear(self, key: str | None = None) -> None:
        self._store.clear(key)


RateLimiter = RateLimiterRegistry()

__all__ = [
    "Limit",
    "MemoryRateLimitStore",
    "RateLimit",
    "RateLimiter",
    "RateLimiterRegistry",
    "RedisRateLimitStore",
    "client_ip",
    "default_identity_key",
]
