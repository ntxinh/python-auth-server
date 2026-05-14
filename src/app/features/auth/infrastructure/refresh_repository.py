from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.auth.infrastructure.models import RefreshTokenModel


class RefreshTokenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def create(
        self,
        *,
        client_id: UUID,
        user_id: UUID | None,
        token_hash: str,
        scopes: list[str],
        ttl_seconds: int,
        parent_id: UUID | None = None,
    ) -> RefreshTokenModel:
        row = RefreshTokenModel(
            client_id=client_id,
            user_id=user_id,
            token_hash=token_hash,
            scopes=scopes,
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds),
            parent_id=parent_id,
        )
        self._s.add(row)
        await self._s.flush()
        return row

    async def get_by_hash(self, token_hash: str) -> RefreshTokenModel | None:
        res = await self._s.execute(
            select(RefreshTokenModel).where(RefreshTokenModel.token_hash == token_hash)
        )
        return res.scalar_one_or_none()

    async def revoke(self, refresh_id: UUID) -> None:
        await self._s.execute(
            update(RefreshTokenModel)
            .where(RefreshTokenModel.id == refresh_id)
            .values(revoked_at=datetime.now(timezone.utc))
        )

    async def revoke_chain(self, root_id: UUID) -> None:
        # Walk up + down: simplest version revokes the entire chain by parent walk.
        # For scaffold: revoke this one + all descendants in a single recursive CTE.
        from sqlalchemy import text

        await self._s.execute(
            text(
                """
                WITH RECURSIVE chain AS (
                  SELECT id FROM refresh_tokens WHERE id = :rid
                  UNION ALL
                  SELECT rt.id FROM refresh_tokens rt JOIN chain c ON rt.parent_id = c.id
                )
                UPDATE refresh_tokens SET revoked_at = now()
                WHERE id IN (SELECT id FROM chain) AND revoked_at IS NULL
                """
            ),
            {"rid": root_id},
        )
