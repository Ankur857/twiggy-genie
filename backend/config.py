import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parent
load_dotenv(BACKEND_DIR / ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    APP_NAME: str = "Twiggy Genie API"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = Field(default="development")
    LOG_LEVEL: str = Field(default="INFO")
    PORT: int = Field(default=8000)

    # Database
    DATABASE_URL: str = Field(default="")
    DB_POOL_SIZE: int = Field(default=10, ge=1)
    DB_MAX_OVERFLOW: int = Field(default=20, ge=0)
    DB_POOL_RECYCLE: int = Field(default=1800, ge=60)

    # Security / JWT
    JWT_SECRET_KEY: str = Field(default="")
    JWT_ALGORITHM: str = Field(default="HS256")
    JWT_ISSUER: str = Field(default="twiggy-genie")
    JWT_AUDIENCE: str = Field(default="twiggy-genie-api")
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30, ge=1)
    MCP_TOKEN_EXPIRE_MINUTES: int = Field(default=60, ge=1)
    EVAL_TOKEN_EXPIRE_MINUTES: int = Field(default=60, ge=1)

    # Evaluation authentication (isolated; never unrestricted in production)
    EVAL_AUTH_ENABLED: bool = Field(default=True)
    EVAL_API_KEY: str = Field(default="")
    EVAL_ALLOW_UNAUTHENTICATED_LOCAL: bool = Field(default=True)

    # Commerce rules
    DELIVERY_FEE: int = Field(default=30, ge=0)
    MAX_CART_QUANTITY: int = Field(default=20, ge=1)
    PREVIEW_EXPIRY_MINUTES: int = Field(default=5, ge=1)
    HIGH_VALUE_THRESHOLD: int = Field(default=2000, ge=0)

    # Simulated deterministic order lifecycle (seconds elapsed since placement)
    ORDER_PREPARING_AFTER_SECONDS: int = Field(default=60, ge=1)
    ORDER_OUT_FOR_DELIVERY_AFTER_SECONDS: int = Field(default=180, ge=2)
    ORDER_DELIVERED_AFTER_SECONDS: int = Field(default=360, ge=3)

    # CORS
    CORS_ORIGINS: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000"
    )

    # Rate limiting (requests per window)
    RATE_LIMIT_ENABLED: bool = Field(default=True)
    RATE_LIMIT_WINDOW_SECONDS: int = Field(default=60, ge=1)
    RATE_LIMIT_AUTH_MAX: int = Field(default=30, ge=1)
    RATE_LIMIT_CHAT_MAX: int = Field(default=60, ge=1)

    # Public URLs (for MCP integration docs & frontend approval links)
    PUBLIC_API_URL: str = Field(default="http://127.0.0.1:8000")
    PUBLIC_FRONTEND_URL: str = Field(default="http://localhost:3000")

    # LLM Provider Configuration (configurable, no hardcoded keys)
    LLM_PROVIDER: Literal["auto", "gemini", "groq", "openai", "none"] = Field(
        default="auto"
    )
    GEMINI_API_KEY: str = Field(default="")
    GEMINI_MODEL: str = Field(default="gemini-2.5-flash")
    GROQ_API_KEY: str = Field(default="")
    GROQ_MODEL: str = Field(default="llama-3.3-70b-versatile")
    OPENAI_API_KEY: str = Field(default="")
    OPENAI_BASE_URL: str = Field(default="")
    OPENAI_MODEL: str = Field(default="gpt-4o-mini")
    LLM_TIMEOUT_SECONDS: int = Field(default=30, ge=5)
    AGENT_MAX_STEPS: int = Field(default=8, ge=1, le=20)

    @property
    def cors_origins_list(self) -> list[str]:
        origins = [
            item.strip()
            for item in self.CORS_ORIGINS.split(",")
            if item.strip()
        ]
        return origins or ["http://localhost:3000"]

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.strip().lower() in {"prod", "production"}

    def resolved_llm_provider(self) -> str:
        if self.LLM_PROVIDER != "auto":
            return self.LLM_PROVIDER
        if self.GEMINI_API_KEY:
            return "gemini"
        if self.GROQ_API_KEY:
            return "groq"
        if self.OPENAI_API_KEY:
            return "openai"
        return "none"

    def validate_required(self) -> None:
        if not self.DATABASE_URL:
            raise RuntimeError("DATABASE_URL is not configured")
        if not self.JWT_SECRET_KEY or len(self.JWT_SECRET_KEY) < 32:
            raise RuntimeError("Configure a strong JWT_SECRET_KEY (at least 32 chars)")
        if self.is_production and self.EVAL_AUTH_ENABLED and not self.EVAL_API_KEY:
            raise RuntimeError(
                "EVAL_API_KEY must be configured when EVAL_AUTH_ENABLED is true in production"
            )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    # Allow explicit os.environ overrides for test suites
    return settings


settings = get_settings()
