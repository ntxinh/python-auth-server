from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.features.users.infrastructure.models import UserModel


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get_by_email(self, email: str) -> UserModel | None:
        res = await self._s.execute(select(UserModel).where(UserModel.email == email))
        return res.scalar_one_or_none()
