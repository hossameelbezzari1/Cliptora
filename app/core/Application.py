"""Laravel-inspired typed Application Builder for FastAPI (`Application.configure()...create()`)."""

from __future__ import annotations

import inspect
from collections.abc import Callable, Sequence
from contextlib import asynccontextmanager
from typing import Any

from fastapi import APIRouter, FastAPI
from fastapi.staticfiles import StaticFiles

from app.core.AppLogging import install_app_logging
from app.core.Config import settings
from app.exceptions.Handler import ExceptionConfig, install_exception_handlers
from app.exceptions.HttpExceptions import RoutingConfigurationException
from app.http.middleware.BuiltinMiddleware import (
    ApiMiddlewareGroup,
    Authenticate,
    Authorize,
    EnsureEmailVerified,
    EnsurePermission,
    EnsureRole,
    HandleInertiaRequests,
    RedirectIfAuthenticated,
    RequestContext,
    SubstituteBindings,
    ThrottleRequests,
    VerifySignature,
    VerifyWebhookSignature,
    WebMiddlewareGroup,
    WebhookMiddlewareGroup,
)
from app.http.middleware.Pipeline import MiddlewareConfig
from app.http.routing.Compiler import RouteCompiler
from app.http.routing.RouteRegistry import (
    RouteRegistrar,
    RouteRegistry,
    get_default_registry,
)
from app.policies.Policies import register_default_policies

RouteRegisterFn = Callable[[RouteRegistrar], None]


def create_default_middleware_config() -> MiddlewareConfig:
    """Create baseline typed middleware groups and execution priority."""
    mw = MiddlewareConfig()
    mw.group(WebMiddlewareGroup, WebMiddlewareGroup.middlewares)
    mw.group(ApiMiddlewareGroup, ApiMiddlewareGroup.middlewares)
    mw.group(WebhookMiddlewareGroup, WebhookMiddlewareGroup.middlewares)
    mw.priority(
        [
            RequestContext,
            ThrottleRequests,
            VerifyWebhookSignature,
            Authenticate,
            RedirectIfAuthenticated,
            EnsureEmailVerified,
            VerifySignature,
            SubstituteBindings,
            Authorize,
            EnsureRole,
            EnsurePermission,
            HandleInertiaRequests,
        ]
    )
    return mw


def _validate_route_registrar(label: str, source: Any) -> RouteRegisterFn:
    if not callable(source):
        raise RoutingConfigurationException(
            f"with_routing({label}=...) requires a direct callable (e.g. web_routes.register), "
            f"not {type(source).__name__}: {source!r}"
        )
    return source


class ApplicationBuilder:
    """Fluent builder producing a fully configured native FastAPI application."""

    def __init__(self, *, use_default_registry: bool = True) -> None:
        self._web_source: RouteRegisterFn | None = None
        self._api_source: RouteRegisterFn | None = None
        self._webhooks_source: RouteRegisterFn | None = None
        self._health_path: str | None = "/api/v1/health"
        self._health_handler: Callable[..., Any] | None = None
        self._middleware_configurators: list[Callable[[MiddlewareConfig], None]] = []
        self._exception_configurators: list[Callable[[ExceptionConfig], None]] = []
        self._policy_configurators: list[Callable[[], None]] = [register_default_policies]
        self._startup_hooks: list[Callable[[], Any]] = []
        self._shutdown_hooks: list[Callable[[], Any]] = []
        self._public_storage_mount: str | None = None
        self._public_storage_dir_resolver: Callable[[], Any] | None = None
        self._extra_routers: list[APIRouter] = []
        self._settings_provider: Callable[[], Any] = settings
        self._use_default_registry = use_default_registry
        self._custom_registry: RouteRegistry | None = None
        self._enable_logging: bool = True

    def with_settings(self, provider: Callable[[], Any]) -> ApplicationBuilder:
        self._settings_provider = provider
        return self

    def with_registry(self, registry: RouteRegistry) -> ApplicationBuilder:
        self._custom_registry = registry
        self._use_default_registry = False
        return self

    def with_routing(
        self,
        *,
        web: RouteRegisterFn | None = None,
        api: RouteRegisterFn | None = None,
        webhooks: RouteRegisterFn | None = None,
        health: str | None = "/api/v1/health",
        health_handler: Callable[..., Any] | None = None,
        extra_routers: Sequence[APIRouter] = (),
    ) -> ApplicationBuilder:
        self._web_source = _validate_route_registrar("web", web) if web is not None else None
        self._api_source = _validate_route_registrar("api", api) if api is not None else None
        self._webhooks_source = _validate_route_registrar("webhooks", webhooks) if webhooks is not None else None
        self._health_path = health
        self._health_handler = health_handler
        self._extra_routers.extend(extra_routers)
        return self

    def with_middleware(self, configurator: Callable[[MiddlewareConfig], None]) -> ApplicationBuilder:
        self._middleware_configurators.append(configurator)
        return self

    def with_exceptions(self, configurator: Callable[[ExceptionConfig], None]) -> ApplicationBuilder:
        self._exception_configurators.append(configurator)
        return self

    def with_policies(self, configurator: Callable[[], None]) -> ApplicationBuilder:
        self._policy_configurators.append(configurator)
        return self

    def with_lifespan(
        self,
        *,
        startup: Sequence[Callable[[], Any]] = (),
        shutdown: Sequence[Callable[[], Any]] = (),
    ) -> ApplicationBuilder:
        self._startup_hooks.extend(startup)
        self._shutdown_hooks.extend(shutdown)
        return self

    def with_storage(
        self,
        *,
        public_mount: str = "/storage",
        directory_resolver: Callable[[], Any] | None = None,
    ) -> ApplicationBuilder:
        self._public_storage_mount = public_mount
        self._public_storage_dir_resolver = directory_resolver
        return self

    def with_logging(self, enabled: bool = True) -> ApplicationBuilder:
        self._enable_logging = enabled
        return self

    def create(self) -> FastAPI:
        cfg = self._settings_provider()

        @asynccontextmanager
        async def _lifespan(_app: FastAPI):
            for hook in self._startup_hooks:
                res = hook()
                if inspect.isawaitable(res):
                    await res
            try:
                yield
            finally:
                for hook in self._shutdown_hooks:
                    res = hook()
                    if inspect.isawaitable(res):
                        await res

        app = FastAPI(
            title=cfg.app_name,
            description=cfg.branding.description,
            version=cfg.app_version,
            debug=cfg.debug,
            lifespan=_lifespan,
        )

        # 1. Policies
        for policy_fn in self._policy_configurators:
            policy_fn()

        # 2. Middleware configuration
        mw_config = create_default_middleware_config()
        for configurator in self._middleware_configurators:
            configurator(mw_config)

        for entry in reversed(mw_config.global_middleware):
            app.add_middleware(entry.middleware_cls, **entry.options)

        # 3. Exception configuration
        exc_config = ExceptionConfig()
        for configurator in self._exception_configurators:
            configurator(exc_config)
        install_exception_handlers(app, exc_config)

        # 4. Route registry & deferred compilation
        if self._custom_registry is not None:
            registry = self._custom_registry
        elif self._use_default_registry:
            registry = get_default_registry()
            registry.reset()
        else:
            registry = RouteRegistry()

        registrar = RouteRegistrar(registry)

        # 4a. Health check route
        if self._health_path:
            if self._health_handler is not None:
                health_fn = self._health_handler
            else:
                provider = self._settings_provider

                def health() -> dict[str, Any]:
                    current = provider()
                    return {
                        "status": "ok",
                        "app": current.app_name,
                        "service": f"{current.app_id}-api",
                        "version": current.app_version,
                        "env": current.app_env,
                        "maintenance": current.app_maintenance_mode,
                    }

                health_fn = health

            registrar.get(self._health_path, health_fn).name("health").tags("Health")

        # 4b. API & Webhook routes (compiled BEFORE storage mount & web fallback)
        if self._api_source is not None:
            self._api_source(registrar)
        if self._webhooks_source is not None:
            self._webhooks_source(registrar)

        api_compiler = RouteCompiler(registry, mw_config)
        compiled_api = api_compiler.compile(app)

        for router in self._extra_routers:
            app.include_router(router)

        # 5. Mount explicit public storage disk (never private storage)
        if self._public_storage_mount:
            if self._public_storage_dir_resolver is not None:
                public_dir = self._public_storage_dir_resolver()
            else:
                public_dir = (self._settings_provider().storage_path / "app" / "public").resolve()
            public_dir.mkdir(parents=True, exist_ok=True)
            app.mount(
                self._public_storage_mount,
                StaticFiles(directory=str(public_dir)),
                name="public-storage",
            )

        # 6. Web routes (Inertia pages + public assets + fallback)
        compiled_web = []
        if self._web_source is not None:
            web_registry = RouteRegistry()
            web_registry.patterns.update(registry.patterns)
            web_registry.explicit_bindings.update(registry.explicit_bindings)
            web_registrar = RouteRegistrar(web_registry)
            self._web_source(web_registrar)
            web_compiler = RouteCompiler(web_registry, mw_config)
            compiled_web = web_compiler.compile(app)

        all_compiled = [*compiled_api, *compiled_web]
        registry.register_compiled(all_compiled)

        app.state.route_registry = registry
        app.state.middleware_config = mw_config
        app.state.exception_config = exc_config
        app.state.compiled_routes = all_compiled

        if self._enable_logging:
            install_app_logging(app)

        return app


class Application:
    """Laravel-inspired application entry point (`Application.configure()`)."""

    @staticmethod
    def configure(*, use_default_registry: bool = True) -> ApplicationBuilder:
        return ApplicationBuilder(use_default_registry=use_default_registry)


__all__ = [
    "Application",
    "ApplicationBuilder",
    "create_default_middleware_config",
]
