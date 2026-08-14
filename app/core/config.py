from functools import lru_cache
from urllib.parse import quote_plus

from pydantic import SecretStr, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

jwt_secret: SecretStr = Field(min_length=32)

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Users API"
    environment: str = "dev"
    debug: bool = True

    postgres_user: str
    postgres_password: str
    postgres_db: str
    postgres_host: str = "db"
    postgres_port: int = 5432

    database_url: str | None = None

    jwt_secret: SecretStr
    jwt_algorithm: str = "HS256"
    access_token_ttl: int = 900
    refresh_token_ttl: int = 604800
    verification_code_ttl: int = 900
    notification_backend: str = "console"
    redis_url: str = "redis://redis:6379/0"
    unverified_user_ttl_days: int = 2
    first_admin_email: str | None = None
    first_admin_password: SecretStr | None = None
    postgres_password: SecretStr

    @property
    def sqlalchemy_url(self) -> str:
        if self.database_url:
            return self.database_url
        return (
            f"postgresql+asyncpg://{self.postgres_user}:"
            f"{quote_plus(self.postgres_password.get_secret_value())}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
