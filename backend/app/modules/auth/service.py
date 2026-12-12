import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.core.security import burn_password_check, hash_password, verify_password
from app.modules.auth.models import User


def normalize_email(email: str) -> str:
    return email.strip().lower()


def register_user(db: Session, email: str, password: str) -> User:
    email = normalize_email(email)
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise ConflictError("An account with this email already exists", code="email_taken")
    user = User(email=email, password_hash=hash_password(password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:  # concurrent registration with the same email
        db.rollback()
        raise ConflictError(
            "An account with this email already exists", code="email_taken"
        ) from exc
    db.refresh(user)
    return user


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.email == normalize_email(email)))
    if user is None:
        burn_password_check(password)
        return None
    if not verify_password(password, user.password_hash) or not user.is_active:
        return None
    return user


def set_admin(db: Session, email: str, admin: bool) -> User | None:
    """Grant or revoke administrator rights. Returns None when no such user exists."""
    user = db.scalar(select(User).where(User.email == normalize_email(email)))
    if user is None:
        return None
    user.is_admin = admin
    db.commit()
    return user


def get_user(db: Session, user_id: uuid.UUID) -> User | None:
    return db.get(User, user_id)
