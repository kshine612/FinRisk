"""Shared FastAPI dependencies. Feature modules do not import this file; it is for the API layer."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.modules.auth.dependencies import CurrentUser

DbSession = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]

__all__ = ["AppSettings", "CurrentUser", "DbSession"]
