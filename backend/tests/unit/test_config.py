import pytest
from pydantic import ValidationError

from app.core.config import PLACEHOLDER_SECRET, Settings, get_settings


def build(**overrides: object) -> Settings:
    return Settings(DATABASE_URL="sqlite://", **overrides)  # type: ignore[arg-type]


def test_placeholder_secret_is_allowed_in_development() -> None:
    settings = build(APP_ENV="development", JWT_SECRET_KEY=PLACEHOLDER_SECRET)
    assert settings.APP_ENV == "development"


@pytest.mark.parametrize("env", ["production", "staging"])
def test_placeholder_secret_is_rejected_outside_development(env: str) -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        build(APP_ENV=env, JWT_SECRET_KEY=PLACEHOLDER_SECRET)


def test_short_secret_is_rejected_outside_development() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        build(APP_ENV="production", JWT_SECRET_KEY="too-short")


def test_strong_secret_is_accepted_in_production() -> None:
    settings = build(APP_ENV="production", JWT_SECRET_KEY="x" * 48)
    assert settings.APP_ENV == "production"


def test_get_settings_is_cached() -> None:
    assert get_settings() is get_settings()


@pytest.mark.parametrize("scheme", ["postgres", "postgresql"])
def test_plain_postgres_urls_use_the_psycopg_driver(scheme: str) -> None:
    settings = Settings(
        DATABASE_URL=f"{scheme}://u:p@host:5432/db", JWT_SECRET_KEY=PLACEHOLDER_SECRET
    )
    assert settings.DATABASE_URL == "postgresql+psycopg://u:p@host:5432/db"


def test_explicit_driver_is_kept() -> None:
    url = "postgresql+psycopg://u:p@host/db"
    assert url == Settings(DATABASE_URL=url, JWT_SECRET_KEY=PLACEHOLDER_SECRET).DATABASE_URL
