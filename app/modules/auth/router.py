from fastapi import APIRouter, status

from app.modules.auth.dependencies import AuthServiceDep
from app.modules.auth.schemas import LoginIn, RefreshIn, TokenPair, VerifyIn
from app.modules.users.models import User
from app.modules.users.schemas import UserCreate, UserRead

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/signup",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user",
    description=(
        "Create a new account. The user is created unverified and receives a "
        "confirmation code. In development the code is written to the "
        "application log instead of being sent by email."
    ),
    responses={409: {"description": "A user with this email already exists"}},
)
async def signup(data: UserCreate, service: AuthServiceDep) -> User:
    return await service.register(data)


@router.post(
    "/verify",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Confirm an email address",
    description=(
        "Confirm registration with the code sent at signup. All failure modes "
        "return the same error so the endpoint cannot be used to probe which "
        "addresses are registered."
    ),
    responses={400: {"description": "Verification code is invalid or expired"}},
)
async def verify(data: VerifyIn, service: AuthServiceDep) -> None:
    await service.verify(data)


@router.post(
    "/login",
    response_model=TokenPair,
    summary="Log in and obtain a token pair",
    description=(
        "Exchange credentials for an access token and a refresh token. The "
        "account must be verified before logging in."
    ),
    responses={
        401: {"description": "Invalid email or password"},
        403: {"description": "Email is not verified"},
    },
)
async def login(data: LoginIn, service: AuthServiceDep) -> TokenPair:
    return await service.login(data)


@router.post(
    "/refresh",
    response_model=TokenPair,
    summary="Rotate a refresh token",
    description=(
        "Exchange a refresh token for a new pair. The presented token is "
        "revoked. Reusing an already revoked token revokes every active token "
        "of that user, since reuse indicates the token has leaked."
    ),
    responses={401: {"description": "Token is invalid or expired"}},
)
async def refresh(data: RefreshIn, service: AuthServiceDep) -> TokenPair:
    return await service.refresh(data)