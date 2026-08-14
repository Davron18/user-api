from typing import Annotated
from uuid import UUID

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWTError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import Role, TokenType
from app.core.exceptions import EmailNotVerified, InvalidToken, PermissionDenied
from app.core.security import decode_token
from app.db.session import get_session
from app.modules.auth.service import AuthService
from app.modules.users.models import User
from app.modules.users.repository import UserRepository
from app.notifications import NotificationSender, get_sender

bearer_scheme = HTTPBearer(auto_error=False)


def get_auth_service(
    session: Annotated[AsyncSession, Depends(get_session)],
    sender: Annotated[NotificationSender, Depends(get_sender)],
) -> AuthService:
    return AuthService(session, sender)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> User:
    if credentials is None:
        raise InvalidToken

    try:
        payload = decode_token(credentials.credentials, TokenType.ACCESS)
    except PyJWTError as exc:
        raise InvalidToken from exc

    user = await UserRepository(session).get_by_id(UUID(payload["sub"]))
    if user is None or not user.is_active:
        raise InvalidToken

    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_verified_user(user: CurrentUser) -> User:
    if not user.is_verified:
        raise EmailNotVerified
    return user


VerifiedUser = Annotated[User, Depends(get_verified_user)]


def require_role(*roles: Role):
    async def dependency(user: VerifiedUser) -> User:
        if user.role not in roles:
            raise PermissionDenied
        return user

    return dependency


AdminUser = Annotated[User, Depends(require_role(Role.ADMIN))]
