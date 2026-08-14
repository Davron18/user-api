from collections import UserList
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from app.core.enums import Role
from app.modules.auth.dependencies import CurrentUser, AdminUser, VerifiedUser
from app.modules.users.dependencies import UserServiceDep
from app.modules.users.models import User
from app.modules.users.schemas import UserList, UserRead, UserUpdateAdmin

router = APIRouter(tags=["users"])

@router.get(
    "/me",
    response_model=UserRead,
    summary="Get the current user",
    description="Return the profile of the authenticated user.",
)
async def get_me(user: CurrentUser) -> User:
    return user


@router.get(
    "/users",
    response_model=UserList,
    summary="List users",
    description=(
        "Return a paginated list of active users. Administrator access only. "
        "Offset pagination is used for simplicity; a keyset cursor would be "
        "preferable once the table grows large."
    ),
)
async def list_users(
    _: AdminUser,
    service: UserServiceDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    role: Role | None = None,
    is_verified: bool | None = None,
) -> UserList:
    items, total = await service.list_users(limit, offset, role, is_verified)
    return UserList(items=items, total=total, limit=limit, offset=offset)


@router.get(
    "/users/{user_id}",
    response_model=UserRead,
    summary="Get a user by ID",
    description="Return a single user by identifier. Administrator access only.",
    responses={404: {"description": "User not found"}},
)
async def get_user(user_id: UUID, _: AdminUser, service: UserServiceDep) -> User:
    return await service.get_by_id(user_id)


@router.patch(
    "/users/{user_id}",
    response_model=UserRead,
    summary="Update a user",
    description=(
        "Partially update a user. A regular user may update only their own "
        "profile; role and verification status can be changed by an "
        "administrator only."
    ),
    responses={403: {"description": "Not enough permissions"}},
)
async def update_user(
    user_id: UUID,
    data: UserUpdateAdmin,
    requester: VerifiedUser,
    service: UserServiceDep,
) -> User:
    return await service.update(user_id, data, requester)


@router.delete(
    "/users/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a user",
    description=(
        "Deactivate a user and revoke their refresh tokens. Administrator "
        "access only. The row is kept for auditability rather than removed."
    ),
    responses={400: {"description": "You cannot delete your own account"}},
)
async def delete_user(
    user_id: UUID,
    requester: AdminUser,
    service: UserServiceDep,
) -> None:
    await service.delete(user_id, requester)