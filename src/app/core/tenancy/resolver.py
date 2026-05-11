import time
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

from app.core.errors.exceptions import TenantInactive
from app.core.tenancy.context import TenantContext

_CACHE: dict[str, tuple[float, TenantContext]] = {}
_TTL = 60.0


@dataclass
class TenantResolver:
    sessionmaker: async_sessionmaker[AsyncSession]

    async def by_slug(self, slug: str) -> TenantContext | None:
        now = time.monotonic()
        cached = _CACHE.get(slug)
        if cached and cached[0] > now:
            return cached[1]
        from app.features.tenants.infrastructure.models import TenantModel

        async with self.sessionmaker() as s:
            res = await s.execute(select(TenantModel).where(TenantModel.slug == slug))
            row = res.scalar_one_or_none()
        if row is None:
            return None
        if not row.is_active:
            raise TenantInactive()
        ctx = TenantContext(id=row.id, slug=row.slug)
        _CACHE[slug] = (now + _TTL, ctx)
        return ctx

    async def by_id(self, tenant_id: UUID) -> TenantContext | None:
        from app.features.tenants.infrastructure.models import TenantModel

        async with self.sessionmaker() as s:
            row = await s.get(TenantModel, tenant_id)
        if row is None:
            return None
        if not row.is_active:
            raise TenantInactive()
        return TenantContext(id=row.id, slug=row.slug)


def clear_cache() -> None:
    _CACHE.clear()
