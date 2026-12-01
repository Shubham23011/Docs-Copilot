
from pydantic_settings import BaseSettings, SettingsConfigDict

from pydantic import Field


class Settings(BaseSettings):
    APP_NAME: str = "Docs Copilot"
    DATABASE_URL: str

    GROQ_API_KEY: str
    GROQ_PRIMARY_MODEL: str = "openai/gpt-oss-120b"
    GROQ_FALLBACK_MODEL: str = "openai/gpt-oss-20b"

    GROQ_TIMEOUT_SECONDS: int = Field(
        default=30,
        gt=0,
        le=120,
    )

    GROQ_PRIMARY_MAX_RETRIES: int = Field(
        default=2,
        ge=0,
        le=5,
    )

    GROQ_FALLBACK_MAX_RETRIES: int = Field(
        default=2,
        ge=0,
        le=5,
    )

    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(
        default=30,
        gt=0,
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
