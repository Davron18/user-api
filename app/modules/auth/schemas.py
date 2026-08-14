from pydantic import BaseModel, Field

from app.core.types import NormalizedEmail


class LoginIn(BaseModel):
    email: NormalizedEmail
    password: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshIn(BaseModel):
    refresh_token: str


class VerifyIn(BaseModel):
    email: NormalizedEmail
    code: str = Field(min_length=6, max_length=6)
