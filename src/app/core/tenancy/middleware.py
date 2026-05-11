from collections.abc import Awaitable, Callable
from uuid import UUID

import structlog
from authlib.jose import jwt
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.logging.context import tenant_id_var, tenant_slug_var
from app.core.tenancy.context import TenantContext, set_tenant_id, reset_tenant_id
from app.core.tenancy.resolver import TenantResolver

EXEMPT_PATHS = {
    "/health",
    "/ready",
    "/.well-known/openid-configuration",
    "/.well-known/jwks",
    "/connect/token",
}


class TenantMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, resolver: TenantResolver) -> None:
        super().__init__(app)
        self._resolver = resolver
        self._log = structlog.get_logger()

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        ctx = await self._resolve(request)
        token_ctx = set_tenant_id(ctx.id if ctx else None)
        rid_token = tenant_id_var.set(str(ctx.id) if ctx else None)
        slug_token = tenant_slug_var.set(ctx.slug if ctx else None)
        request.state.tenant = ctx
        try:
            return await call_next(request)
        finally:
            reset_tenant_id(token_ctx)
            tenant_id_var.reset(rid_token)
            tenant_slug_var.reset(slug_token)

    async def _resolve(self, request: Request) -> TenantContext | None:
        slug = request.headers.get("x-tenant-id")
        if slug:
            return await self._resolver.by_slug(slug)
        # Fallback: JWT tenant_id claim (unverified — just used to look up tenant;
        # signature is enforced later by require_access_token).
        authz = request.headers.get("authorization", "")
        if authz.lower().startswith("bearer "):
            token = authz[7:]
            try:
                claims = jwt.decode(
                    token, key=b"", claims_options={"alg": {"values": ["RS256"]}}
                )
            except Exception:
                return None
            tid = claims.get("tenant_id")
            if tid:
                try:
                    return await self._resolver.by_id(UUID(tid))
                except ValueError:
                    return None
        return None
