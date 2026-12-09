"""Connects module ports to their implementations. The only place modules meet."""

from uuid import UUID

from fastapi import FastAPI

from app.api.adapters import MarketDataPriceHistory
from app.api.dependencies import CurrentUser, DbSession
from app.core.ports import PriceHistorySource, get_current_user_id, get_price_history_source


def build_price_history_source(db: DbSession) -> PriceHistorySource:
    return MarketDataPriceHistory(db)


def build_current_user_id(user: CurrentUser) -> UUID:
    return user.id


def wire_dependencies(app: FastAPI) -> None:
    app.dependency_overrides[get_price_history_source] = build_price_history_source
    app.dependency_overrides[get_current_user_id] = build_current_user_id
