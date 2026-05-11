import base64
import json
from collections.abc import Awaitable, Callable
from uuid import UUID

import structlog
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


def _unverified_jwt_claim(token: str, name: str) -> str | None:
    """Read a claim without verifying the signature.

    Safe here only because callers do not trust the result for authorization
    — signature verification happens later in require_access_token.
    """
    try:
        parts = token.split(".")
        if len(parts) != 3:
            return None
        payload_b64 = parts[1]
        padding = "=" * (-len(payload_b64) % 4)
        decoded = base64.urlsafe_b64decode(payload_b64 + padding)
        claims = json.loads(decoded)
    except (ValueError, json.JSONDecodeError):
        return None
    value = claims.get(name)
    return str(value) if value is not None else None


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
        # Fallback: peek at JWT `tenant_id` claim without verifying signature.
        # Real signature verification happens in require_access_token before
        # any authorization decision is made.
        authz = request.headers.get("authorization", "")
        if authz.lower().startswith("bearer "):
            tid_str = _unverified_jwt_claim(authz[7:], "tenant_id")
            if tid_str:
                try:
                    return await self._resolver.by_id(UUID(tid_str))
                except ValueError:
                    return None
        return None
