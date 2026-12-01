
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "Docs Copilot"
    DATABASE_URL: str
    CORS_ORIGINS: str = "http://localhost:5173"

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

    HF_API_TOKEN: str = ""
    GEMINI_API_KEY: str = ""
    USE_LOCAL_MODELS: bool | None = None
    HF_EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    HF_RERANKER_MODEL: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"

    JWT_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(
        default=30,
        gt=0,
    )

    @field_validator("DATABASE_URL")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        """Convert legacy postgres:// URIs to postgresql:// for SQLAlchemy."""
        if value.startswith("postgres://"):
            return "postgresql://" + value[len("postgres://") :]
        return value

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins, ignoring blank entries."""
        origins = [
            origin.strip().rstrip("/")
            for origin in self.CORS_ORIGINS.split(",")
            if origin.strip()
        ]
        return origins or ["http://localhost:5173"]

    @property
    def use_remote_gemini_embeddings(self) -> bool:
        """Use Google Gemini free-tier embeddings when GEMINI_API_KEY is configured."""
        if self.USE_LOCAL_MODELS is True:
            return False
        if self.USE_LOCAL_MODELS is False:
            return bool(self.GEMINI_API_KEY.strip())
        return bool(self.GEMINI_API_KEY.strip())

    @property
    def use_remote_hf_inference(self) -> bool:
        """Use Hugging Face Inference API when enabled or when HF_API_TOKEN is set."""
        if self.USE_LOCAL_MODELS is True:
            return False
        if self.use_remote_gemini_embeddings:
            return False
        if self.USE_LOCAL_MODELS is False:
            return True
        return bool(self.HF_API_TOKEN.strip())

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
