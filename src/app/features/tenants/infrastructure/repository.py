from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.tenants.infrastructure.models import TenantModel


class TenantRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get_by_slug(self, slug: str) -> TenantModel | None:
        res = await self._s.execute(select(TenantModel).where(TenantModel.slug == slug))
        return res.scalar_one_or_none()

    async def get_by_id(self, tenant_id: UUID) -> TenantModel | None:
        return await self._s.get(TenantModel, tenant_id)
