from dataclasses import dataclass

from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession
from starlette.requests import Request

from app.core.errors.exceptions import (
    InvalidGrant,
    InvalidScope,
    MissingTenantContext,
    UnauthorizedClient,
)
from app.core.security.client_auth import authenticate_client
from app.core.security.password import verify_password
from app.core.tenancy.context import set_tenant_id, current_tenant_id
from app.features.auth.application.commands.issue_token import IssueTokenCommand
from app.features.users.infrastructure.repository import UserRepository


@dataclass
class PasswordGrant:
    sessionmaker: async_sessionmaker[AsyncSession]
    mediator: object  # avoid circular type; supports send(IssueTokenCommand)

    async def handle(self, request: Request, form: dict[str, str]):
        tenant = getattr(request.state, "tenant", None)
        if tenant is None:
            raise MissingTenantContext()
        token = set_tenant_id(tenant.id)
        try:
            return await self._handle(request, form, tenant)
        finally:
            from app.core.tenancy.context import reset_tenant_id
            reset_tenant_id(token)

    async def _handle(self, request, form, tenant):
        async with self.sessionmaker() as session:
            client = (await authenticate_client(request, form, session)).model
            if "password" not in client.grant_types:
                raise UnauthorizedClient("Client not allowed to use password grant")

            requested = form.get("scope", "").split()
            if not set(requested).issubset(set(client.allowed_scopes)):
                raise InvalidScope("Requested scope not allowed")

            username = form.get("username", "")
            password = form.get("password", "")
            if not username or not password:
                raise InvalidGrant("username and password required")

            user = await UserRepository(session).get_by_email(username)
            if user is None or not user.is_active or not verify_password(password, user.password_hash):
                raise InvalidGrant("Invalid user credentials")

            issue_refresh = "offline_access" in requested
            cmd = IssueTokenCommand(
                tenant_id=tenant.id,
                client_db_id=client.id,
                client_id=client.client_id,
                user_id=user.id,
                scopes=requested,
                issue_refresh=issue_refresh,
            )
        return await self.mediator.send(cmd)  # type: ignore[attr-defined]
