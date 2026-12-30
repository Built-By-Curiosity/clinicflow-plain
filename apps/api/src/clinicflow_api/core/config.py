from functools import lru_cache
from typing import Any, Literal

from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """App settings from environment variables (or a .env file at repo root / apps/api)."""

    model_config = SettingsConfigDict(
        env_file=("../../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: Literal["development", "test", "production"] = Field(
        default="development", validation_alias="APP_ENV"
    )
    database_url: str = Field(min_length=1, validation_alias="DATABASE_URL")
    jwt_secret: str = Field(min_length=16, validation_alias="JWT_SECRET", repr=False)
    jwt_expire_minutes: int = Field(
        default=60, ge=1, le=24 * 60, validation_alias="JWT_EXPIRE_MINUTES"
    )
    cors_origins: list[str] = Field(
        default=["http://localhost:5173"], validation_alias="CORS_ORIGINS"
    )


class SettingsError(RuntimeError):
    """Invalid configuration. Names the bad keys only - never their values (secrets, URLs)."""


def load_settings(**overrides: Any) -> Settings:
    try:
        return Settings(**overrides)
    except ValidationError as exc:
        keys = sorted({str(err["loc"][0]) for err in exc.errors() if err["loc"]})
        raise SettingsError(f"Invalid configuration for: {', '.join(keys)}") from None


@lru_cache
def get_settings() -> Settings:
    return load_settings()
