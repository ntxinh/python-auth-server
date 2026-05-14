from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

from app.core.security.keys import SigningKey
from app.features.auth.infrastructure.models import SigningKeyModel


async def ensure_signing_key_row(
    sm: async_sessionmaker[AsyncSession], key: SigningKey
) -> None:
    async with sm() as s, s.begin():
        res = await s.execute(select(SigningKeyModel).where(SigningKeyModel.kid == key.kid))
        existing = res.scalar_one_or_none()
        if existing is None:
            s.add(
                SigningKeyModel(
                    kid=key.kid,
                    algorithm="RS256",
                    public_jwk=key.public_jwk,
                    is_active=True,
                )
            )
