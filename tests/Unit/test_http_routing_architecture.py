"""Comprehensive unit tests for the strict OOP, typed Laravel-inspired HTTP architecture."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, Request, Response
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field

from app.console.Commands import main as console_main
from app.core.Application import Application, create_default_middleware_config
from app.exceptions.HttpExceptions import (
    AuthorizationException,
    DuplicateRouteException,
    DuplicateRouteNameException,
    RoutingConfigurationException,
)
from app.http import controllers as controllers_pkg
from app.http.ResponseNegotiation import (
    ResponseFormat,
    accepts,
    expects_json,
    is_inertia,
    is_json,
    wants_json,
)
from app.http.Route import Action, ResourceAction
from app.http.controllers.Controller import Controller
from app.http.middleware import (
    ApiMiddlewareGroup,
    Authenticate,
    Middleware,
    MiddlewareConfig,
    NextHandler,
    ThrottleRequests,
)
from app.http.requests.FormRequest import FormRequest
from app.http.resources.ApiResource import ApiResource
from app.http.routing.Compiler import (
    RouteCompiler,
    clear_route_cache,
    read_route_cache,
    write_route_cache,
)
from app.http.routing.RouteRegistry import RouteRegistrar, RouteRegistry
from app.policies.Gate import GateRegistry, OwnedResourcePolicy
from app.support.Urls import (
    current_route,
    current_route_name,
    has_route,
    redirect_to_route,
    route,
    route_is,
    signed_route,
    temporary_signed_route,
    url,
)


def _fresh_app(register_fn, *, mw_configurator=None):
    registry = RouteRegistry()
    builder = (
        Application.configure(use_default_registry=False)
        .with_registry(registry)
        .with_routing(api=register_fn, health=None)
        .with_logging(False)
    )
    if mw_configurator is not None:
        builder.with_middleware(mw_configurator)
    app = builder.create()
    return app, registry


def test_all_http_methods_any_and_match():
    def echo_method(request: Request):
        return {"m": request.method}

    def register(r: RouteRegistrar):
        r.get("/g", lambda: {"m": "get"}).name("g")
        r.post("/p", lambda: {"m": "post"}).name("p")
        r.put("/u", lambda: {"m": "put"}).name("u")
        r.patch("/pa", lambda: {"m": "patch"}).name("pa")
        r.delete("/d", lambda: {"m": "delete"}).name("d")
        r.head("/h", lambda: Response(status_code=200)).name("h")
        r.options("/o", lambda: {"m": "options"}).name("o")
        r.match(["GET", "POST"], "/m", echo_method).name("m")
        r.any("/a", echo_method).name("a")

    app, _ = _fresh_app(register)
    client = TestClient(app)

    assert client.get("/g").json() == {"m": "get"}
    assert client.post("/p").json() == {"m": "post"}
    assert client.put("/u").json() == {"m": "put"}
    assert client.patch("/pa").json() == {"m": "patch"}
    assert client.delete("/d").json() == {"m": "delete"}
    assert client.head("/h").status_code == 200
    assert client.options("/o").json() == {"m": "options"}
    assert client.get("/m").json() == {"m": "GET"}
    assert client.post("/m").json() == {"m": "POST"}
    assert client.delete("/m").status_code == 405
    assert client.patch("/a").json() == {"m": "PATCH"}


def test_typed_action_controller_groups_namespaces_and_isolation():
    class ItemsController(Controller):
        def __init__(self) -> None:
            self.counter = 0

        def index(self):
            self.counter += 1
            return {"action": "index", "counter": self.counter}

        def show(self, item_id: int):
            return {"action": "show", "id": item_id}

    def register(r: RouteRegistrar):
        with (
            r.namespace(controllers_pkg)
            .prefix("/api/v1")
            .name_prefix("api.")
            .middleware(ApiMiddlewareGroup)
            .response_format(ResponseFormat.JSON)
            .tags("V1")
            .group()
        ) as api:
            with api.prefix("/admin").name_prefix("admin.").controller(ItemsController).group() as admin:
                admin.get("/items", ItemsController.index).name("items.index")
                admin.get("/items/{item_id}", Action(ItemsController, ItemsController.show)).where_number(
                    "item_id"
                ).name("items.show")

        # Must NOT inherit /api/v1, /admin, api.admin., or ItemsController
        r.get("/public", lambda: {"ok": True}).name("public")

    app, registry = _fresh_app(register)
    client = TestClient(app)

    # Fresh controller instance per request (counter never leaks across requests)
    assert client.get("/api/v1/admin/items").json() == {"action": "index", "counter": 1}
    assert client.get("/api/v1/admin/items").json() == {"action": "index", "counter": 1}
    assert client.get("/api/v1/admin/items/42").json() == {"action": "show", "id": 42}
    assert client.get("/public").json() == {"ok": True}
    assert has_route("api.admin.items.index", registry=registry)
    assert has_route("api.admin.items.show", registry=registry)
    assert route("api.admin.items.show", item_id=9, registry=registry) == "/api/v1/admin/items/9"


def test_string_based_executable_dispatch_and_invalid_controllers_are_rejected():
    class NotAController:
        def index(self):
            return {}

    class AlphaController(Controller):
        def index(self):
            return {}

    class BetaController(Controller):
        def show(self):
            return {}

    # Non-Controller subclass rejected
    with pytest.raises(RoutingConfigurationException):
        Action(NotAController, NotAController.index)  # type: ignore[arg-type]

    # Method ownership mismatch rejected
    with pytest.raises(RoutingConfigurationException):
        Action(AlphaController, BetaController.show)

    # String-based middleware rejected
    reg = RouteRegistry()
    r = RouteRegistrar(reg)
    r.get("/bad-mw", lambda: {}).middleware("auth")
    with pytest.raises(RoutingConfigurationException):
        RouteCompiler(reg, create_default_middleware_config()).compile(FastAPI())

    # String-based controller action rejected
    reg2 = RouteRegistry()
    r2 = RouteRegistrar(reg2)
    r2.get("/bad-action", "AlphaController@index")
    with pytest.raises(RoutingConfigurationException):
        RouteCompiler(reg2, create_default_middleware_config()).compile(FastAPI())

    # String-based namespace rejected
    with pytest.raises(RoutingConfigurationException):
        r2.namespace("app.http.controllers")  # type: ignore[arg-type]

    # String-based routing module path in Application.with_routing rejected
    with pytest.raises(RoutingConfigurationException):
        Application.configure(use_default_registry=False).with_routing(web="routes.web")  # type: ignore[arg-type]


def test_route_constraints_participate_in_matching_not_422():
    def register(r: RouteRegistrar):
        r.pattern("year", r"[0-9]{4}")
        r.get("/archive/{year}", lambda year: {"year": year}).name("archive")
        r.get("/items/{id}", lambda id: {"kind": "number", "id": id}).where_number("id").name("items.num")
        r.get("/items/{slug}", lambda slug: {"kind": "alpha", "slug": slug}).where_alpha("slug").name("items.alpha")
        r.get("/codes/{code}", lambda code: {"code": code}).where_alpha_numeric("code")
        r.get("/uuids/{u}", lambda u: {"u": u}).where_uuid("u")
        r.get("/ulids/{u}", lambda u: {"u": u}).where_ulid("u")
        r.get("/status/{state}", lambda state: {"state": state}).where_in("state", ["open", "closed"])

    app, _ = _fresh_app(register)
    client = TestClient(app)

    assert client.get("/items/123").json() == {"kind": "number", "id": "123"}
    assert client.get("/items/hello").json() == {"kind": "alpha", "slug": "hello"}
    assert client.get("/items/hello-123").status_code == 404
    assert client.get("/archive/2026").json() == {"year": "2026"}
    assert client.get("/archive/26").status_code == 404
    assert client.get("/uuids/550e8400-e29b-41d4-a716-446655440000").status_code == 200
    assert client.get("/uuids/not-a-uuid").status_code == 404
    assert client.get("/ulids/01ARZ3NDEKTSV4RRFFQ69G5FAV").status_code == 200
    assert client.get("/ulids/short").status_code == 404
    assert client.get("/status/open").json() == {"state": "open"}
    assert client.get("/status/pending").status_code == 404


def test_optional_and_default_parameters_and_domain_routing():
    def register(r: RouteRegistrar):
        r.get("/posts/{page?}", lambda page=1: {"page": int(page)}).defaults(page=1).name("posts")
        with r.domain("{tenant}.example.test").group() as d:
            d.get("/info", lambda tenant: {"tenant": tenant}).name("tenant.info")

    app, registry = _fresh_app(register)
    client = TestClient(app)

    assert client.get("/posts").json() == {"page": 1}
    assert client.get("/posts/5").json() == {"page": 5}
    assert client.get("/info", headers={"host": "acme.example.test"}).json() == {"tenant": "acme"}
    assert client.get("/info", headers={"host": "other.domain.org"}).status_code == 404
    assert route("tenant.info", tenant="acme", registry=registry) == "http://acme.example.test/info"


def test_typed_resource_api_resource_nested_shallow_and_singleton_routes():
    class PostController(Controller):
        def index(self): return {"a": "index"}
        def create(self): return {"a": "create"}
        def store(self): return {"a": "store"}
        def show(self, post: int): return {"a": "show", "id": post}
        def edit(self, post: int): return {"a": "edit", "id": post}
        def update(self, post: int): return {"a": "update", "id": post}
        def destroy(self, post: int): return {"a": "destroy", "id": post}

    class CommentController(Controller):
        def index(self, post: int): return {"a": "c.index", "post": post}
        def store(self, post: int): return {"a": "c.store", "post": post}
        def show(self, comment: int): return {"a": "c.show", "comment": comment}
        def update(self, comment: int): return {"a": "c.update", "comment": comment}
        def destroy(self, comment: int): return {"a": "c.destroy", "comment": comment}

    class ProfileController(Controller):
        def show(self): return {"a": "profile.show"}
        def update(self): return {"a": "profile.update"}
        def store(self): return {"a": "profile.store"}
        def destroy(self): return {"a": "profile.destroy"}

    def register(r: RouteRegistrar):
        r.resource("posts", PostController).except_(ResourceAction.CREATE, ResourceAction.EDIT)
        r.api_resource("posts.comments", CommentController).shallow()
        r.api_singleton("profile", ProfileController).creatable().destroyable()

    app, registry = _fresh_app(register)
    client = TestClient(app)

    assert client.get("/posts").json() == {"a": "index"}
    assert client.post("/posts").status_code == 201
    assert client.get("/posts/7").json() == {"a": "show", "id": 7}
    assert client.patch("/posts/7").json() == {"a": "update", "id": 7}
    assert client.delete("/posts/7").json() == {"a": "destroy", "id": 7}
    assert client.get("/posts/7/comments").json() == {"a": "c.index", "post": 7}
    assert client.get("/comments/99").json() == {"a": "c.show", "comment": 99}
    assert route("posts.comments.show", comment=99, registry=registry) == "/comments/99"
    assert client.get("/profile").json() == {"a": "profile.show"}
    assert client.post("/profile").status_code == 201
    assert client.patch("/profile").json() == {"a": "profile.update"}
    assert client.delete("/profile").json() == {"a": "profile.destroy"}


def test_duplicate_route_and_duplicate_name_detection():
    reg1 = RouteRegistry()
    r1 = RouteRegistrar(reg1)
    r1.get("/dup", lambda: {"a": 1})
    r1.get("/dup", lambda: {"a": 2})
    with pytest.raises(DuplicateRouteException):
        RouteCompiler(reg1, create_default_middleware_config()).compile(FastAPI())

    reg2 = RouteRegistry()
    r2 = RouteRegistrar(reg2)
    r2.get("/one", lambda: {"a": 1}).name("same.name")
    r2.get("/two", lambda: {"a": 2}).name("same.name")
    with pytest.raises(DuplicateRouteNameException):
        RouteCompiler(reg2, create_default_middleware_config()).compile(FastAPI())


def test_typed_middleware_priority_exclusions_mandatory_and_before_after_order():
    events: list[str] = []

    class FirstMiddleware(Middleware):
        async def handle(self, request: Request, call_next: NextHandler, **options) -> Response:
            events.append("first:before")
            resp = await call_next(request)
            events.append("first:after")
            resp.headers["X-First"] = "1"
            return resp

    class SecondMiddleware(Middleware):
        async def handle(self, request: Request, call_next: NextHandler, *, tag: str = "", **options) -> Response:
            events.append(f"second:before:{tag}")
            resp = await call_next(request)
            events.append("second:after")
            resp.headers["X-Second"] = tag
            return resp

    class MandatoryMiddleware(Middleware):
        async def handle(self, request: Request, call_next: NextHandler, **options) -> Response:
            resp = await call_next(request)
            resp.headers["X-Mandatory"] = "kept"
            return resp

    def configure_mw(mw: MiddlewareConfig):
        mw.mark_mandatory(MandatoryMiddleware)
        mw.priority([FirstMiddleware, SecondMiddleware])

    def register(r: RouteRegistrar):
        r.get("/order", lambda: {"ok": True}).middleware(
            [SecondMiddleware.with_options(tag="arg1"), FirstMiddleware, MandatoryMiddleware]
        ).without_middleware(MandatoryMiddleware)

    app, _ = _fresh_app(register, mw_configurator=configure_mw)
    client = TestClient(app)

    res = client.get("/order")
    assert res.status_code == 200
    assert events == ["first:before", "second:before:arg1", "second:after", "first:after"]
    assert res.headers["X-First"] == "1"
    assert res.headers["X-Second"] == "arg1"
    assert res.headers["X-Mandatory"] == "kept"


def test_content_negotiation_and_unified_controller_respond():
    class CatalogController(Controller):
        def index(self, request: Request):
            items = [{"id": 1, "name": "Demo"}]
            return self.respond(
                request,
                data=items,
                component="HomePage",
                props={"items": items},
                title="Catalog",
            )

    def register(r: RouteRegistrar):
        r.get("/web-catalog", Action(CatalogController, CatalogController.index)).response_format(
            ResponseFormat.INERTIA
        )
        r.get("/api-catalog", Action(CatalogController, CatalogController.index)).response_format(
            ResponseFormat.JSON
        )

    app, _ = _fresh_app(register)
    client = TestClient(app)

    # API route preserves JSON contract even when client sends text/html Accept header
    api_res = client.get("/api-catalog", headers={"Accept": "text/html"})
    assert api_res.status_code == 200
    assert api_res.json() == [{"id": 1, "name": "Demo"}]

    # Web route serves Inertia protocol JSON when X-Inertia: true, HTML on initial browser visit
    inertia_res = client.get("/web-catalog", headers={"X-Inertia": "true"})
    assert inertia_res.status_code == 200
    assert inertia_res.headers["x-inertia"] == "true"
    assert inertia_res.json()["component"] == "HomePage"

    html_res = client.get("/web-catalog", headers={"Accept": "text/html"})
    assert html_res.status_code == 200
    assert "text/html" in html_res.headers["content-type"]


def test_redirects_named_route_helpers_and_signed_urls():
    def register(r: RouteRegistrar):
        r.redirect("/old", "/new")
        r.permanent_redirect("/very-old", "/new")
        r.get(
            "/new",
            lambda: {
                "name": current_route_name(),
                "is_new": route_is("new.*"),
                "uri": current_route()["uri"],
            },
        ).name("new.page")
        r.get("/go", lambda: redirect_to_route("new.page", registry=r.registry)).name("go")

    app, registry = _fresh_app(register)
    client = TestClient(app)

    assert client.get("/old", follow_redirects=False).status_code == 302
    assert client.get("/very-old", follow_redirects=False).status_code == 301
    assert client.get("/go", follow_redirects=False).headers["location"] == "/new"

    data = client.get("/new").json()
    assert data == {"name": "new.page", "is_new": True, "uri": "/new"}
    assert url("projects/1", tab="media") == "/projects/1?tab=media"

    signed = signed_route("new.page", registry=registry)
    assert "signature=" in signed
    temp_signed = temporary_signed_route("new.page", 120, registry=registry)
    assert "expires=" in temp_signed and "signature=" in temp_signed


def test_gate_policies_form_request_and_api_resources():
    gate = GateRegistry()

    class Doc:
        def __init__(self, id: int, owner_id: int, title: str):
            self.id = id
            self.owner_id = owner_id
            self.title = title

    gate.policy(Doc, OwnedResourcePolicy)
    gate.define("export", lambda user: getattr(user, "role", "") == "editor")

    alice = SimpleNamespace(id=1, role="editor", permissions=["docs.read"])
    bob = SimpleNamespace(id=2, role="viewer", permissions=[])
    admin = SimpleNamespace(id=99, role="admin", permissions=[])
    doc = Doc(10, owner_id=1, title="Spec")

    assert gate.allows(alice, "update", doc)
    assert gate.denies(bob, "update", doc)
    assert gate.allows(admin, "update", doc)
    assert gate.allows(alice, "export")
    assert gate.denies(bob, "export")
    with pytest.raises(AuthorizationException):
        gate.authorize(bob, "update", doc)

    class CreateDocRequest(FormRequest):
        title: str = Field(min_length=3)

        @classmethod
        def prepare_for_validation(cls, data: dict):
            if "title" in data and isinstance(data["title"], str):
                data["title"] = data["title"].strip()
            return data

        @classmethod
        def messages(cls):
            return {"title.string_too_short": "Title must be at least 3 characters."}

    valid = CreateDocRequest.model_validate({"title": "  Roadmap  "})
    assert valid.validated() == {"title": "Roadmap"}

    class DocSchema(BaseModel):
        model_config = ConfigDict(from_attributes=True)
        id: int
        title: str

    class DocResource(ApiResource[DocSchema]):
        schema = DocSchema

    assert DocResource(doc).to_dict() == {"id": 10, "title": "Spec"}
    page = DocResource.paginate([doc], total=25, page=2, per_page=10, base_url="/api/v1/docs").to_dict()
    assert page["meta"]["total"] == 25
    assert page["links"]["next"] == "/api/v1/docs?page=3&per_page=10"


def test_route_cache_and_cli_commands(tmp_path: Path, capsys):
    app, _ = _fresh_app(lambda r: r.get("/ping", lambda: {"ok": True}).name("ping"))
    cache_file = tmp_path / "routes.json"
    write_route_cache(app.state.compiled_routes, path=cache_file)
    cached = read_route_cache(path=cache_file)
    assert cached is not None
    assert "ping" in cached["named"]
    assert clear_route_cache(path=cache_file) is True
    assert read_route_cache(path=cache_file) is None

    assert console_main(["route:list", "--path=health", "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert any(row["uri"] == "/api/v1/health" for row in out)

    assert console_main(["middleware:list", "--json"]) == 0
    mw_out = json.loads(capsys.readouterr().out)
    assert "WebMiddlewareGroup" in mw_out["groups"]
    assert "ApiMiddlewareGroup" in mw_out["groups"]

    assert console_main(["config:show", "app"]) == 0
    cfg_out = json.loads(capsys.readouterr().out)
    assert cfg_out["key"] == "********"
