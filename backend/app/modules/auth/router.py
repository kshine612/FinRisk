from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthenticationError
from app.core.rate_limit import FailureRateLimiter
from app.core.security import create_access_token
from app.database.session import get_db
from app.modules.auth import service
from app.modules.auth.dependencies import CurrentUser, get_login_limiter
from app.modules.auth.schemas import RegisterRequest, TokenOut, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Annotated[Session, Depends(get_db)]) -> UserOut:
    user = service.register_user(db, payload.email, payload.password)
    return UserOut.model_validate(user)


@router.post("/login", response_model=TokenOut)
def login(
    request: Request,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    limiter: Annotated[FailureRateLimiter, Depends(get_login_limiter)],
) -> TokenOut:
    # The OAuth2 password form calls the email field "username" so Swagger's Authorize works.
    client_host = request.client.host if request.client else "unknown"
    key = f"{client_host}:{service.normalize_email(form.username)}"
    limiter.check(key)
    user = service.authenticate(db, form.username, form.password)
    if user is None:
        limiter.record_failure(key)
        raise AuthenticationError("Incorrect email or password", code="invalid_credentials")
    limiter.reset(key)
    return TokenOut(access_token=create_access_token(str(user.id), settings))


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
