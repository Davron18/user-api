from typing import Sequence
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import Role
from app.core.exceptions import UserNotFound, PermissionDenied, CannotDeleteSelf
from app.modules.auth.repository import AuthRepository
from app.modules.users.models import User
from app.modules.users.repository import UserRepository
from app.modules.users.schemas import UserUpdate


class UserService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = UserRepository(session)
        self.auth_repository = AuthRepository(session)

    async def get_by_id(self, user_id: UUID) -> User:
        user = await self.repository.get_by_id(user_id)
        if user is None or not user.is_active:
            raise UserNotFound
        return user

    async def list_users(
            self,
            limit: int = 50,
            offset: int = 0,
            role: Role | None = None,
            is_verified: bool | None = None,
    ) -> tuple[Sequence[User], int]:
        items = await self.repository.list_users(limit, offset, role, is_verified)
        total = await self.repository.count_users(role, is_verified)
        return items, total

    async def update(self, user_id: UUID, data: UserUpdate, requester: User) -> User:
        target = await self.get_by_id(user_id)

        is_admin = requester.role == Role.ADMIN
        if target.id != requester.id and not is_admin:
            raise PermissionDenied

        values = data.model_dump(exclude_unset=True)

        privileged = {"role", "is_verified"}
        if privileged & values.keys() and not is_admin:
            raise PermissionDenied

        await self.repository.update(target, values)
        await self.session.commit()
        return target

    async def delete(self, user_id: UUID, requester: User) -> None:
        target = await self.get_by_id(user_id)

        if target.id == requester.id:
            raise CannotDeleteSelf

        await self.repository.soft_delete(target)
        await self.auth_repository.revoke_all_for_user(target.id)
        await self.session.commit()