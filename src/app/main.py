from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.errors.handlers import register_error_handlers
from app.core.middleware.access_log import AccessLogMiddleware
from app.core.middleware.request_id import RequestIDMiddleware
from app.core.openapi.schema import apply_openapi
from app.core.tenancy.middleware import TenantMiddleware
from app.core.tenancy.resolver import TenantResolver
from app.core.versioning.router import build_v1_router
from app.features.auth.api.discovery import router as discovery_router
from app.features.auth.api.jwks import router as jwks_router
from app.features.auth.api.token import router as token_router
from app.features.health.router import router as health_router
from app.lifespan import lifespan
from app.settings import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Auth Server",
        version="0.1.0",
        lifespan=lifespan,
        default_response_class=__import__("fastapi.responses", fromlist=["ORJSONResponse"]).ORJSONResponse,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_allow_origins),
        allow_credentials=settings.cors_allow_credentials,
        allow_methods=["*"],
        allow_headers=["*"],
        max_age=600,
    )

    # Tenant middleware is wired AFTER state is populated in lifespan, but Starlette
    # only allows middleware registration before app start. We resolve sessionmaker
    # lazily via a thin shim:
    class LazyResolver:
        def __init__(self, app_ref: FastAPI) -> None:
            self._app = app_ref

        async def by_slug(self, slug):
            return await TenantResolver(self._app.state.sessionmaker).by_slug(slug)

        async def by_id(self, tid):
            return await TenantResolver(self._app.state.sessionmaker).by_id(tid)

    app.add_middleware(TenantMiddleware, resolver=LazyResolver(app))  # type: ignore[arg-type]
    app.add_middleware(AccessLogMiddleware)
    app.add_middleware(RequestIDMiddleware)

    register_error_handlers(app)

    app.include_router(health_router)
    app.include_router(discovery_router)
    app.include_router(jwks_router)
    app.include_router(token_router)
    app.include_router(build_v1_router())

    apply_openapi(app, settings)
    return app


app = create_app()
