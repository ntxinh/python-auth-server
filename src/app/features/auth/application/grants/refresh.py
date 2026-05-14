from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession
from starlette.requests import Request

from app.core.errors.exceptions import InvalidGrant, MissingTenantContext, UnauthorizedClient
from app.core.security.client_auth import authenticate_client
from app.core.tenancy.context import reset_tenant_id, set_tenant_id
from app.features.auth.application.commands.issue_token import IssueTokenCommand
from app.features.auth.domain.tokens import hash_refresh_token
from app.features.auth.infrastructure.refresh_repository import RefreshTokenRepository


@dataclass
class RefreshGrant:
    sessionmaker: async_sessionmaker[AsyncSession]
    mediator: object

    async def handle(self, request: Request, form: dict[str, str]):
        tenant = getattr(request.state, "tenant", None)
        if tenant is None:
            raise MissingTenantContext()
        ctx = set_tenant_id(tenant.id)
        try:
            return await self._handle(request, form, tenant)
        finally:
            reset_tenant_id(ctx)

    async def _handle(self, request, form, tenant):
        rt = form.get("refresh_token")
        if not rt:
            raise InvalidGrant("refresh_token required")
        token_hash = hash_refresh_token(rt)

        async with self.sessionmaker() as session, session.begin():
            client = (await authenticate_client(request, form, session)).model
            if "refresh_token" not in client.grant_types:
                raise UnauthorizedClient("Client not allowed to refresh")
            repo = RefreshTokenRepository(session)
            row = await repo.get_by_hash(token_hash)
            if row is None:
                raise InvalidGrant("Unknown refresh token")
            if row.revoked_at is not None:
                # replay detection — revoke the whole chain
                await repo.revoke_chain(row.id)
                raise InvalidGrant("Refresh token reuse detected")
            if row.expires_at < datetime.now(timezone.utc):
                raise InvalidGrant("Refresh token expired")
            if row.client_id != client.id:
                raise InvalidGrant("Refresh token does not match client")

            await repo.revoke(row.id)
            cmd = IssueTokenCommand(
                tenant_id=tenant.id,
                client_db_id=client.id,
                client_id=client.client_id,
                user_id=row.user_id,
                scopes=list(row.scopes),
                issue_refresh=True,
                parent_refresh_id=row.id,
            )
        return await self.mediator.send(cmd)  # type: ignore[attr-defined]
