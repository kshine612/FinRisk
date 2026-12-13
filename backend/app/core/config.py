from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PLACEHOLDER_SECRET = "replace_with_a_long_random_secret"
MIN_SECRET_LENGTH = 32


class Settings(BaseSettings):
    APP_NAME: str = "FinRisk"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"

    DATABASE_URL: str
    REDIS_URL: str = "redis://localhost:6379/0"

    JWT_SECRET_KEY: str
    JWT_ALGORITHM: Literal["HS256", "HS384", "HS512"] = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    LOGIN_RATE_LIMIT_ATTEMPTS: int = 10
    LOGIN_RATE_LIMIT_WINDOW_SECONDS: int = 60
    # "memory" counts failures per process; "redis" shares them across API workers.
    RATE_LIMIT_BACKEND: Literal["memory", "redis"] = "memory"

    # Prometheus-style /metrics: off by default; a METRICS_TOKEN must then be sent as a bearer.
    METRICS_ENABLED: bool = False
    METRICS_TOKEN: str = ""

    MARKET_DATA_PROVIDER: str = "demo"

    # Scheduled ingestion (Celery beat), in UTC. Weekdays only.
    INGEST_HOUR_UTC: int = Field(default=22, ge=0, le=23)
    INGEST_MINUTE_UTC: int = Field(default=0, ge=0, le=59)
    INGEST_LOOKBACK_DAYS: int = Field(default=10, ge=1, le=365)

    # Interactive API docs (/docs, /redoc, /openapi.json). Off by default outside development.
    DOCS_ENABLED: bool | None = None

    # Comma-separated browser origins allowed to call the API, e.g. https://app.example.com.
    # Empty means no cross-origin access. The dev frontend uses a proxy and needs none.
    CORS_ORIGINS: str = ""

    @property
    def docs_enabled(self) -> bool:
        return self.APP_ENV == "development" if self.DOCS_ENABLED is None else self.DOCS_ENABLED

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("DATABASE_URL")
    @classmethod
    def _use_psycopg_driver(cls, value: str) -> str:
        """Hosts such as Render hand out plain postgres:// URLs; the app uses psycopg 3."""
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix) :]
        return value

    @model_validator(mode="after")
    def reject_weak_secret_outside_development(self) -> "Settings":
        if self.APP_ENV != "development" and (
            self.JWT_SECRET_KEY == PLACEHOLDER_SECRET
            or len(self.JWT_SECRET_KEY) < MIN_SECRET_LENGTH
        ):
            raise ValueError(
                f"JWT_SECRET_KEY must be set to a random value of at least {MIN_SECRET_LENGTH} "
                "characters when APP_ENV is not 'development'"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """Cached settings. Tests clear the cache or override this function as a dependency."""
    return Settings()
