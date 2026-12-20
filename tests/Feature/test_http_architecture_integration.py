"""End-to-end feature tests for the strict OOP & typed HTTP architecture on FastAPI."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import time
from datetime import datetime, timezone
from enum import Enum
from types import SimpleNamespace

import pytest
from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from pydantic import Field
from sqlalchemy import DateTime, Integer, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.pool import StaticPool

from app.core.Application import Application
from app.core.Config import settings
from app.core.Database import Base, get_db
from app.core.Security import optional_user
from app.http.ResponseNegotiation import ResponseFormat
from app.http.middleware import (
    ApiMiddlewareGroup,
    Authenticate,
    EnsureEmailVerified,
    EnsurePermission,
    EnsureRole,
    RedirectIfAuthenticated,
    RequestId,
    SecurityHeaders,
    ThrottleRequests,
    VerifyWebhookSignature,
    WebMiddlewareGroup,
    WebhookMiddlewareGroup,
)
from app.http.requests.FormRequest import FormRequest
from app.http.routing.RouteRegistry import RouteRegistrar, RouteRegistry
from app.models import MediaAsset, Project, User
from app.policies.Policies import ProjectPolicy
from app.support.RateLimiter import RateLimiter
from app.support.Urls import signed_route, temporary_signed_route


class StatusEnum(str, Enum):
    DRAFT = "draft"
    PUBLISHED = "published"


class SoftDeleteBase(DeclarativeBase):
    pass


class SoftNote(SoftDeleteBase):
    __tablename__ = "soft_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=None)


@pytest.fixture
def sqlite_db():
    engine = create_engine(
        "sqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(
        engine,
        tables=[User.__table__, Project.__table__, MediaAsset.__table__],
    )
    SoftDeleteBase.metadata.create_all(engine)

    with Session(engine) as db:
        u1 = User(id=1, email="alice@example.test", display_name="Alice", password_hash="x")
        u2 = User(id=2, email="bob@example.test", display_name="Bob", password_hash="x")
        p1 = Project(id=10, owner_id=1, name="alpha")
        p2 = Project(id=20, owner_id=2, name="beta")
        m1 = MediaAsset(
            id=100,
            project_id=10,
            name="clip.mp4",
            kind="video",
            mime="video/mp4",
            disk_path="projects:10/clip.mp4",
            size_bytes=1024,
        )
        m2 = MediaAsset(
            id=200,
            project_id=20,
            name="other.mp4",
            kind="video",
            mime="video/mp4",
            disk_path="projects:20/other.mp4",
            size_bytes=2048,
        )
        n1 = SoftNote(id=1, slug="live-note", deleted_at=None)
        n2 = SoftNote(id=2, slug="archived-note", deleted_at=datetime.now(timezone.utc))
        db.add_all([u1, u2, p1, p2, m1, m2, n1, n2])
        db.commit()

    def override_get_db():
        with Session(engine) as db:
            yield db

    yield override_get_db
    engine.dispose()


def test_sqlalchemy_model_binding_scoping_typed_policy_enum_soft_delete_and_missing(sqlite_db):
    registry = RouteRegistry()

    def register(r: RouteRegistrar):
        with (
            r.prefix("/api/v1")
            .middleware(ApiMiddlewareGroup)
            .response_format(ResponseFormat.JSON)
            .group()
        ) as api:
            api.get(
                "/projects/{project}",
                lambda project: {"id": project.id, "name": project.name},
            ).middleware(Authenticate).can(ProjectPolicy.view).name("test.projects.show")

            api.get(
                "/by-name/{project:name}",
                lambda project: {"id": project.id, "name": project.name},
            ).middleware(Authenticate).can(ProjectPolicy.view)

            api.get(
                "/projects/{project}/media/{media}",
                lambda project, media: {"project": project.id, "media": media.id},
            ).scope_bindings(True).middleware(Authenticate).can(ProjectPolicy.view, param="project")

            api.get("/status/{state}", lambda state: {"state": state.value})
            api.get("/notes/{note:slug}", lambda note: {"slug": note.slug})
            api.get("/notes-all/{note:slug}", lambda note: {"slug": note.slug}).with_trashed(True)
            api.get(
                "/custom-missing/{project}",
                lambda project: {"id": project.id},
            ).missing(lambda req: JSONResponse({"custom": "gone"}, status_code=410))

        r.model("project", Project)
        r.model("media", MediaAsset)
        r.model("note", SoftNote)
        r.bind("state", lambda raw: StatusEnum(raw) if raw in ("draft", "published") else None)

    app = (
        Application.configure(use_default_registry=False)
        .with_registry(registry)
        .with_routing(api=register, health=None)
        .with_logging(False)
        .create()
    )
    app.dependency_overrides[get_db] = sqlite_db

    alice = SimpleNamespace(id=1, email="alice@example.test", display_name="Alice", role="user")
    bob = SimpleNamespace(id=2, email="bob@example.test", display_name="Bob", role="user")

    client = TestClient(app)

    assert client.get("/api/v1/projects/10").status_code == 401

    app.dependency_overrides[optional_user] = lambda: alice
    assert client.get("/api/v1/projects/10").json() == {"id": 10, "name": "alpha"}
    assert client.get("/api/v1/projects/20").status_code == 403
    assert client.get("/api/v1/by-name/alpha").json() == {"id": 10, "name": "alpha"}
    assert client.get("/api/v1/by-name/beta").status_code == 403
    assert client.get("/api/v1/projects/10/media/100").json() == {"project": 10, "media": 100}
    assert client.get("/api/v1/projects/10/media/200").status_code == 404
    assert client.get("/api/v1/status/draft").json() == {"state": "draft"}
    assert client.get("/api/v1/status/invalid").status_code == 404
    assert client.get("/api/v1/notes/live-note").json() == {"slug": "live-note"}
    assert client.get("/api/v1/notes/archived-note").status_code == 404
    assert client.get("/api/v1/notes-all/archived-note").json() == {"slug": "archived-note"}

    missing_res = client.get("/api/v1/custom-missing/9999")
    assert missing_res.status_code == 410
    assert missing_res.json() == {"custom": "gone"}

    app.dependency_overrides[optional_user] = lambda: bob
    assert client.get("/api/v1/projects/20").json() == {"id": 20, "name": "beta"}


def test_typed_auth_guest_verified_role_permission_throttle_signed_webhooks_and_user_isolation():
    RateLimiter.clear()
    registry = RouteRegistry()

    class AdminForm(FormRequest):
        title: str = Field(min_length=3)

        @classmethod
        def authorize(cls, request: Request, user=None) -> bool:
            return getattr(user, "role", "") == "admin"

        @classmethod
        def messages(cls) -> dict[str, str]:
            return {"title.string_too_short": "Title is too short."}

    async def async_endpoint():
        await asyncio.sleep(0)
        return {"async": True}

    def register_api(r: RouteRegistrar):
        with (
            r.prefix("/api/v1")
            .middleware(ApiMiddlewareGroup)
            .response_format(ResponseFormat.JSON)
            .group()
        ) as api:
            api.get("/async", async_endpoint).name("api.async")
            api.get("/limited", lambda: {"ok": True}).middleware(
                ThrottleRequests.with_options(limit=2, minutes=1)
            ).name("api.limited")
            api.get("/admin-only", lambda: {"ok": True}).middleware(
                [Authenticate, EnsureRole.with_options(roles=("admin",))]
            )
            api.get("/edit-proj", lambda: {"ok": True}).middleware(
                [Authenticate, EnsurePermission.with_options(permissions=("projects.edit",))]
            )
            api.get("/verified-only", lambda: {"ok": True}).middleware([Authenticate, EnsureEmailVerified])
            api.get("/download/{item}", lambda item: {"item": item}).signed().name("api.signed")
            api.get("/temp/{item}", lambda item: {"item": item}).temporary_signed().name("api.temp")
            api.post("/forms", lambda form=AdminForm.as_dependency(): form.validated()).middleware(Authenticate)

        with (
            r.prefix("/api/v1/webhooks")
            .middleware(WebhookMiddlewareGroup)
            .response_format(ResponseFormat.JSON)
            .group()
        ) as wh:
            wh.post("/stripe", lambda: {"received": True}).middleware(
                VerifyWebhookSignature.with_options(provider="stripe")
            )

    def register_web(r: RouteRegistrar):
        with (
            r.middleware(WebMiddlewareGroup)
            .response_format(ResponseFormat.INERTIA)
            .include_in_schema(False)
            .group()
        ) as web:
            web.inertia("/welcome", "HomePage", {"hello": "world"}).middleware(Authenticate).name("web.welcome")
            web.get("/guest-only", lambda: {"guest": True}).middleware(RedirectIfAuthenticated).name("web.guest")
            web.fallback(lambda fallback_path: {"fallback": fallback_path}).name("web.fallback")

    def configure_mw(mw):
        mw.append(RequestId, mandatory=True)
        mw.append(SecurityHeaders, mandatory=True)

    app = (
        Application.configure(use_default_registry=False)
        .with_registry(registry)
        .with_routing(api=register_api, web=register_web, health="/api/v1/health")
        .with_middleware(configure_mw)
        .with_logging(False)
        .create()
    )

    client = TestClient(app)

    res = client.get("/api/v1/async")
    assert res.status_code == 200
    assert res.json() == {"async": True}
    assert "x-request-id" in res.headers
    assert res.headers["x-content-type-options"] == "nosniff"

    # Rate limiting (2/min -> 3rd returns 429 with Retry-After)
    assert client.get("/api/v1/limited").status_code == 200
    assert client.get("/api/v1/limited").status_code == 200
    throttled = client.get("/api/v1/limited")
    assert throttled.status_code == 429
    assert int(throttled.headers["retry-after"]) >= 1

    # Role, Permission, Verified, Guest, FormRequest
    regular = SimpleNamespace(
        id=5,
        email="u@example.test",
        display_name="User",
        role="operator",
        permissions=["projects.edit"],
        is_verified=False,
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    app.dependency_overrides[optional_user] = lambda: regular
    assert client.get("/api/v1/admin-only").status_code == 403
    assert client.get("/api/v1/edit-proj").status_code == 200
    assert client.get("/api/v1/verified-only").status_code == 403
    assert client.post("/api/v1/forms", json={"title": "Valid"}).status_code == 403
    assert client.get("/guest-only", follow_redirects=False).status_code == 302

    # User A's Inertia auth prop is isolated from User B's subsequent request
    res_a = client.get("/welcome", headers={"X-Inertia": "true"})
    assert res_a.json()["props"]["auth"]["user"]["email"] == "u@example.test"

    admin = SimpleNamespace(
        id=1,
        email="admin@example.test",
        display_name="Admin",
        role="admin",
        permissions=[],
        is_verified=True,
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    app.dependency_overrides[optional_user] = lambda: admin
    res_b = client.get("/welcome", headers={"X-Inertia": "true"})
    assert res_b.json()["props"]["auth"]["user"]["email"] == "admin@example.test"

    assert client.get("/api/v1/admin-only").status_code == 200
    assert client.get("/api/v1/verified-only").status_code == 200
    assert client.post("/api/v1/forms", json={"title": "Valid"}).json() == {"title": "Valid"}
    bad_form = client.post("/api/v1/forms", json={"title": "No"})
    assert bad_form.status_code == 422
    assert bad_form.json()["errors"]["title"] == ["Title is too short."]

    # Signed & temporary signed URLs
    good_signed = signed_route("api.signed", item="report", registry=registry)
    assert client.get(good_signed).json() == {"item": "report"}
    assert client.get(good_signed + "&tamper=1").status_code == 403

    good_temp = temporary_signed_route("api.temp", 60, item="video", registry=registry)
    assert client.get(good_temp).json() == {"item": "video"}
    expired_temp = temporary_signed_route("api.temp", -10, item="video", registry=registry)
    assert client.get(expired_temp).status_code == 403

    # Webhooks HMAC signature + replay protection
    body = b'{"event":"invoice.paid"}'
    ts = str(int(time.time()))
    sig = hmac.new(
        settings().secret_key.encode("utf-8"),
        f"{ts}.{body.decode()}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    assert (
        client.post(
            "/api/v1/webhooks/stripe",
            content=body,
            headers={"X-Webhook-Timestamp": ts, "X-Webhook-Signature": sig},
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/webhooks/stripe",
            content=body,
            headers={"X-Webhook-Timestamp": ts, "X-Webhook-Signature": "bad"},
        ).status_code
        == 403
    )
    old_ts = str(int(time.time()) - 900)
    assert (
        client.post(
            "/api/v1/webhooks/stripe",
            content=body,
            headers={"X-Webhook-Timestamp": old_ts, "X-Webhook-Signature": sig},
        ).status_code
        == 403
    )

    # Fallback route must NEVER intercept /api/*, /webhooks/*, /openapi.json, /docs
    assert client.get("/unknown-web-page").json() == {"fallback": "unknown-web-page"}
    assert client.get("/api/v1/does-not-exist").status_code == 404
    assert "fallback" not in client.get("/api/v1/does-not-exist").json()
    assert client.get("/openapi.json").status_code == 200
    assert "/api/v1/async" in client.get("/openapi.json").json()["paths"]
