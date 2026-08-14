from fastapi import Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    status_code: int = 400
    code: str = "app_error"
    message: str = "Application error"

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.message
        super().__init__(self.message)


class EmailAlreadyExists(AppError):
    status_code = 409
    code = "email_already_exists"
    message = "A user with this email already exists"


class InvalidCredentials(AppError):
    status_code = 401
    code = "invalid_credentials"
    message = "Invalid email or password"


class EmailNotVerified(AppError):
    status_code = 403
    code = "email_not_verified"
    message = "Email is not verified"


class InvalidVerificationCode(AppError):
    status_code = 400
    code = "invalid_verification_code"
    message = "Verification code is invalid or expired"


class UserNotFound(AppError):
    status_code = 404
    code = "user_not_found"
    message = "User not found"


class PermissionDenied(AppError):
    status_code = 403
    code = "permission_denied"
    message = "Not enough permissions"


class InvalidToken(AppError):
    status_code = 401
    code = "invalid_token"
    message = "Token is invalid or expired"


class CannotDeleteSelf(AppError):
    status_code = 400
    code = "cannot_delete_self"
    message = "You cannot delete your own account"

async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message}},
    )

