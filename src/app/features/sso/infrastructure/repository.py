from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.features.auth.domain.tokens import generate_ticket
from app.features.sso.infrastructure.models import SsoTicketModel


class SsoTicketRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def create(
        self,
        *,
        user_id: UUID,
        issuing_client_id: UUID,
        ttl_seconds: int,
    ) -> SsoTicketModel:
        row = SsoTicketModel(
            ticket=generate_ticket(),
            user_id=user_id,
            issuing_client_id=issuing_client_id,
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds),
        )
        self._s.add(row)
        await self._s.flush()
        return row
