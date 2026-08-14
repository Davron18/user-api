from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select, func, Select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import Role
from app.modules.users.models import User


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, user_id: UUID) -> User | None:
        return await self.session.get(User, user_id)

    async def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(self, user: User) -> User:
        self.session.add(user)
        await self.session.flush()
        return user

    def _apply_filters(
            self,
            stmt: Select,
            role: Role | None,
            is_verified: bool | None,
    ) -> Select:
        stmt = stmt.where(User.is_active.is_(True))
        if role is not None:
            stmt = stmt.where(User.role == role)
        if is_verified is not None:
            stmt = stmt.where(User.is_verified.is_(is_verified))
        return stmt

    async def list_users(
            self,
            limit: int = 50,
            offset: int = 0,
            role: Role | None = None,
            is_verified: bool | None = None,
    ) -> Sequence[User]:
        stmt = self._apply_filters(select(User), role, is_verified)
        stmt = stmt.order_by(User.created_at.desc()).limit(limit).offset(offset)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def count_users(
            self,
            role: Role | None = None,
            is_verified: bool | None = None,
    ) -> int:
        stmt = self._apply_filters(select(func.count()).select_from(User), role, is_verified)
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def update(self, user: User, values: dict) -> User:
        for field, value in values.items():
            setattr(user, field, value)
        await self.session.flush()
        return user

    async def soft_delete(self, user: User) -> None:
        user.is_active = False
        await self.session.flush()