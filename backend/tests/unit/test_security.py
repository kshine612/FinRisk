from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import Settings
from app.core.exceptions import AuthenticationError
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def make_settings(**overrides: object) -> Settings:
    return Settings(DATABASE_URL="sqlite://", JWT_SECRET_KEY="a" * 40, **overrides)  # type: ignore[arg-type]


def test_password_hash_round_trip() -> None:
    hashed = hash_password("correct horse")
    assert hashed != "correct horse"
    assert hashed.startswith("$argon2")
    assert verify_password("correct horse", hashed)
    assert not verify_password("wrong horse", hashed)


def test_password_hashes_are_salted() -> None:
    assert hash_password("same-password") != hash_password("same-password")


def test_token_round_trip() -> None:
    settings = make_settings()
    token = create_access_token("user-123", settings)
    assert decode_access_token(token, settings) == "user-123"


def test_expired_token_is_rejected() -> None:
    settings = make_settings(ACCESS_TOKEN_EXPIRE_MINUTES=30)
    issued = datetime.now(UTC) - timedelta(minutes=90)
    token = create_access_token("user-123", settings, now=issued)
    with pytest.raises(AuthenticationError):
        decode_access_token(token, settings)


def test_token_signed_with_another_secret_is_rejected() -> None:
    token = create_access_token("user-123", make_settings())
    other = Settings(DATABASE_URL="sqlite://", JWT_SECRET_KEY="b" * 40)  # type: ignore[call-arg]
    with pytest.raises(AuthenticationError):
        decode_access_token(token, other)


def test_unsigned_token_is_rejected() -> None:
    expires = datetime.now(UTC) + timedelta(minutes=5)
    token = jwt.encode({"sub": "user-123", "exp": expires}, None, algorithm="none")
    with pytest.raises(AuthenticationError):
        decode_access_token(token, make_settings())


def test_token_without_expiry_is_rejected() -> None:
    settings = make_settings()
    token = jwt.encode({"sub": "user-123"}, settings.JWT_SECRET_KEY, algorithm="HS256")
    with pytest.raises(AuthenticationError):
        decode_access_token(token, settings)


def test_garbage_token_is_rejected() -> None:
    with pytest.raises(AuthenticationError):
        decode_access_token("not.a.jwt", make_settings())
