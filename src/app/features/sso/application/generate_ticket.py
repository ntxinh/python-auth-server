from dataclasses import dataclass

from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

from app.core.errors.exceptions import AuthorizationError
from app.core.security.jwt_auth_dep import Principal
from app.features.clients.infrastructure.repository import OAuthClientRepository
from app.features.sso.infrastructure.repository import SsoTicketRepository
from app.settings import Settings


_ALLOWED_SCOPES = {"protected-api", "cms:manage", "isq:manage"}


@dataclass
class GenerateTicketService:
    settings: Settings
    sessionmaker: async_sessionmaker[AsyncSession]

    async def execute(self, principal: Principal) -> str:
        if principal.scopes.isdisjoint(_ALLOWED_SCOPES):
            raise AuthorizationError("Insufficient scope")
        if principal.user_id is None:
            raise AuthorizationError("User context required")
        async with self.sessionmaker() as s, s.begin():
            client = await OAuthClientRepository(s).get_by_client_id(principal.client_id)
            if client is None:
                raise AuthorizationError("Unknown client")
            row = await SsoTicketRepository(s).create(
                user_id=principal.user_id,
                issuing_client_id=client.id,
                ttl_seconds=self.settings.ticket_ttl_seconds,
            )
            return row.ticket
