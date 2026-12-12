"""Connects module ports to their implementations. The only place modules meet."""

from uuid import UUID

from fastapi import FastAPI

from app.api.adapters import MarketDataPriceHistory
from app.api.dependencies import CurrentUser, DbSession
from app.core.exceptions import ForbiddenError
from app.core.ports import (
    PriceHistorySource,
    get_current_user_id,
    get_price_history_source,
    require_admin,
)


def build_price_history_source(db: DbSession) -> PriceHistorySource:
    return MarketDataPriceHistory(db)


def build_current_user_id(user: CurrentUser) -> UUID:
    return user.id


def build_require_admin(user: CurrentUser) -> None:
    if not user.is_admin:
        raise ForbiddenError("Administrator access required", code="admin_required")


def wire_dependencies(app: FastAPI) -> None:
    app.dependency_overrides[get_price_history_source] = build_price_history_source
    app.dependency_overrides[get_current_user_id] = build_current_user_id
    app.dependency_overrides[require_admin] = build_require_admin
