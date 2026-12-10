import uuid
from typing import Annotated

import redis
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthenticationError
from app.core.rate_limit import FailureRateLimiter, RedisFailureRateLimiter
from app.core.security import decode_access_token
from app.database.session import get_db
from app.modules.auth import service
from app.modules.auth.models import User

# auto_error=False so a missing header uses our JSON error envelope, not FastAPI's default.
oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl=f"{get_settings().API_V1_PREFIX}/auth/login", auto_error=False
)

LoginLimiter = FailureRateLimiter | RedisFailureRateLimiter
_login_limiter: LoginLimiter | None = None


def get_login_limiter(settings: Annotated[Settings, Depends(get_settings)]) -> LoginLimiter:
    global _login_limiter
    if _login_limiter is None:
        attempts = settings.LOGIN_RATE_LIMIT_ATTEMPTS
        window = settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS
        if settings.RATE_LIMIT_BACKEND == "redis":
            client = redis.Redis.from_url(
                settings.REDIS_URL, socket_connect_timeout=1, socket_timeout=1
            )
            _login_limiter = RedisFailureRateLimiter(client, attempts, window)
        else:
            _login_limiter = FailureRateLimiter(attempts, window)
    return _login_limiter


def get_current_user(
    token: Annotated[str | None, Depends(oauth2_scheme)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    if token is None:
        raise AuthenticationError("Not authenticated")
    subject = decode_access_token(token, settings)
    try:
        user_id = uuid.UUID(subject)
    except ValueError as exc:
        raise AuthenticationError() from exc
    user = service.get_user(db, user_id)
    if user is None or not user.is_active:
        raise AuthenticationError()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
