"""Connects module ports to their implementations. The only place modules meet."""

from fastapi import FastAPI

from app.api.adapters import MarketDataPriceHistory
from app.api.dependencies import DbSession
from app.core.ports import PriceHistorySource, get_price_history_source


def build_price_history_source(db: DbSession) -> PriceHistorySource:
    return MarketDataPriceHistory(db)


def wire_dependencies(app: FastAPI) -> None:
    app.dependency_overrides[get_price_history_source] = build_price_history_source
