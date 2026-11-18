from functools import lru_cache
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven application configuration (zero hardcoded secrets)."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # Application
    APP_NAME: str = "TravelMate AI — Trip War Room"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Database (PostgreSQL + PostGIS + pgvector)
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = ""
    POSTGRES_DB: str = "travelmate_ai"
    DATABASE_URL: str = "postgresql+pg8000://postgres@localhost:5432/travelmate_ai"

    # Redis Cache & Pub/Sub
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_URL: str = "redis://localhost:6379/0"

    # Security & JWT RBAC
    JWT_SECRET_KEY: str = "dev-placeholder-change-via-env-minimum-32-bytes-key"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # AI Concierge & RAG Constraints
    LLM_PROVIDER: str = "openai_compatible"
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.openai.com/v1"
    LLM_MODEL_NAME: str = "gpt-4o-mini"
    LLM_TIMEOUT_SECONDS: float = 12.0
    AI_CONCIERGE_MAX_CANDIDATES: int = 5
    AI_CONCIERGE_DEFAULT_CURRENCY: str = "EUR"
    EMBEDDING_DIMENSION: int = 384
    DEFAULT_PROXIMITY_RADIUS_KM: float = 2.0
    DEFAULT_TRANSIT_BUFFER_MINUTES: int = 30

    @field_validator("ACCESS_TOKEN_EXPIRE_MINUTES")
    @classmethod
    def enforce_max_token_lifetime(cls, value: int) -> int:
        # PRD Section 10.1: JWT access tokens must be short-lived (<= 1 hour)
        if value > 60:
            raise ValueError("ACCESS_TOKEN_EXPIRE_MINUTES must be <= 60 per PRD Section 10.1")
        return value

    @property
    def cors_origins(self) -> List[str]:
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
