from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.clients.infrastructure.models import OAuthClientModel


class OAuthClientRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get_by_client_id(self, client_id: str) -> OAuthClientModel | None:
        res = await self._s.execute(
            select(OAuthClientModel).where(OAuthClientModel.client_id == client_id)
        )
        return res.scalar_one_or_none()
