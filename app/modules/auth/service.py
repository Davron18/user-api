import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from jwt import PyJWTError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.enums import TokenType
from app.core.exceptions import (
    EmailAlreadyExists,
    EmailNotVerified,
    InvalidCredentials,
    InvalidToken,
    InvalidVerificationCode,
)
from app.core.security import create_token, decode_token, hash_password, verify_password
from app.modules.auth.models import RefreshToken, VerificationCode
from app.modules.auth.repository import AuthRepository
from app.modules.auth.schemas import LoginIn, RefreshIn, TokenPair, VerifyIn
from app.modules.users.models import User
from app.modules.users.repository import UserRepository
from app.modules.users.schemas import UserCreate
from app.notifications import NotificationSender

VERIFICATION_CODE_LENGTH = 6
MAX_VERIFICATION_ATTEMPTS = 5

_DUMMY_PASSWORD_HASH = hash_password("dummy-password-for-timing-equalisation")


def _generate_code() -> str:
    return f"{secrets.randbelow(10**VERIFICATION_CODE_LENGTH):0{VERIFICATION_CODE_LENGTH}d}"


def _hash_code(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


class AuthService:
    def __init__(self, session: AsyncSession, sender: NotificationSender) -> None:
        self.session = session
        self.repository = AuthRepository(session)
        self.users = UserRepository(session)
        self.sender = sender

    async def register(self, data: UserCreate) -> User:
        if await self.users.get_by_email(data.email) is not None:
            raise EmailAlreadyExists

        user = User(
            email=data.email,
            hashed_password=hash_password(data.password),
            first_name=data.first_name,
            last_name=data.last_name,
        )

        code = _generate_code()
        try:
            await self.users.create(user)
            await self.repository.add_code(
                VerificationCode(
                    user_id=user.id,
                    code_hash=_hash_code(code),
                    expires_at=datetime.now(UTC)
                    + timedelta(seconds=settings.verification_code_ttl),
                )
            )
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise EmailAlreadyExists from exc

        await self.sender.send(
            recipient=user.email,
            subject="Confirm your email",
            body=f"Your verification code is {code}",
        )
        return user

    async def verify(self, data: VerifyIn) -> None:
        user = await self.users.get_by_email(data.email)
        if user is None or user.is_verified:
            raise InvalidVerificationCode

        code = await self.repository.get_active_code(user.id)
        if code is None:
            raise InvalidVerificationCode

        now = datetime.now(UTC)
        if (
            code.expires_at <= now
            or code.attempts >= MAX_VERIFICATION_ATTEMPTS
            or not secrets.compare_digest(code.code_hash, _hash_code(data.code))
        ):
            code.attempts += 1
            await self.session.commit()
            raise InvalidVerificationCode

        user.is_verified = True
        code.used_at = now
        await self.session.commit()

    async def login(self, data: LoginIn) -> TokenPair:
        user = await self.users.get_by_email(data.email)

        hashed = user.hashed_password if user else _DUMMY_PASSWORD_HASH
        password_ok = verify_password(data.password, hashed)

        if user is None or not password_ok or not user.is_active:
            raise InvalidCredentials
        if not user.is_verified:
            raise EmailNotVerified

        return await self._issue_token_pair(user)

    async def _issue_token_pair(self, user: User) -> TokenPair:
        access = create_token(
            str(user.id),
            TokenType.ACCESS,
            settings.access_token_ttl,
            role=user.role.value,
        )
        refresh = create_token(
            str(user.id), TokenType.REFRESH, settings.refresh_token_ttl
        )

        payload = decode_token(refresh, TokenType.REFRESH)
        await self.repository.add_refresh_token(
            RefreshToken(
                user_id=user.id,
                jti=UUID(payload["jti"]),
                expires_at=datetime.fromtimestamp(payload["exp"], tz=UTC),
            )
        )
        await self.session.commit()
        return TokenPair(access_token=access, refresh_token=refresh)

    async def refresh(self, data: RefreshIn) -> TokenPair:
        try:
            payload = decode_token(data.refresh_token, TokenType.REFRESH)
        except PyJWTError as exc:
            raise InvalidToken from exc

        stored = await self.repository.get_refresh_token(UUID(payload["jti"]))
        if stored is None:
            raise InvalidToken

        if stored.revoked_at is not None:
            await self.repository.revoke_all_for_user(stored.user_id)
            await self.session.commit()
            raise InvalidToken

        user = await self.users.get_by_id(stored.user_id)
        if user is None or not user.is_active:
            raise InvalidToken

        stored.revoked_at = datetime.now(UTC)
        return await self._issue_token_pair(user)
