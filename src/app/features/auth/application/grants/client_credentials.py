from dataclasses import dataclass

from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession
from starlette.requests import Request

from app.core.errors.exceptions import (
    InvalidScope,
    MissingTenantContext,
    UnauthorizedClient,
)
from app.core.security.client_auth import authenticate_client
from app.core.tenancy.context import set_tenant_id, reset_tenant_id
from app.features.auth.application.commands.issue_token import IssueTokenCommand


@dataclass
class ClientCredentialsGrant:
    sessionmaker: async_sessionmaker[AsyncSession]
    mediator: object

    async def handle(self, request: Request, form: dict[str, str]):
        tenant = getattr(request.state, "tenant", None)
        if tenant is None:
            raise MissingTenantContext()
        token = set_tenant_id(tenant.id)
        try:
            return await self._handle(request, form, tenant)
        finally:
            reset_tenant_id(token)

    async def _handle(self, request, form, tenant):
        async with self.sessionmaker() as session:
            client = (await authenticate_client(request, form, session)).model
            if "client_credentials" not in client.grant_types:
                raise UnauthorizedClient("Client not allowed to use client_credentials")
            requested = form.get("scope", "").split() or list(client.allowed_scopes)
            if not set(requested).issubset(set(client.allowed_scopes)):
                raise InvalidScope("Requested scope not allowed")
            issue_refresh = "offline_access" in requested
            cmd = IssueTokenCommand(
                tenant_id=tenant.id,
                client_db_id=client.id,
                client_id=client.client_id,
                user_id=None,
                scopes=requested,
                issue_refresh=issue_refresh,
            )
        return await self.mediator.send(cmd)  # type: ignore[attr-defined]
