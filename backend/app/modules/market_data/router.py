import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.modules.market_data.schemas import AssetOut, PriceBarOut, PricePage
from app.modules.market_data.services.queries import MarketDataService

router = APIRouter(prefix="/assets", tags=["market data"])

DbSession = Annotated[Session, Depends(get_db)]


@router.get("", response_model=list[AssetOut])
def list_assets(
    db: DbSession,
    asset_class: Annotated[str | None, Query(description="EQUITY or GOLD")] = None,
    exchange: str | None = None,
    country: str | None = None,
) -> list[AssetOut]:
    assets = MarketDataService(db).list_assets(
        asset_class=asset_class, exchange=exchange, country=country
    )
    return [AssetOut.model_validate(asset) for asset in assets]


@router.get("/{asset_id}", response_model=AssetOut)
def get_asset(asset_id: uuid.UUID, db: DbSession) -> AssetOut:
    return AssetOut.model_validate(MarketDataService(db).get_asset(asset_id))


@router.get("/{asset_id}/prices", response_model=PricePage)
def get_prices(
    asset_id: uuid.UUID,
    db: DbSession,
    interval: Literal["1d"] = "1d",
    start: date | None = None,
    end: date | None = None,
    adjusted: Annotated[
        bool, Query(description="Scale open/high/low/close to the adjusted_close basis")
    ] = False,
    limit: Annotated[int, Query(ge=1, le=1000)] = 500,
    cursor: Annotated[str | None, Query(description="next_cursor from the previous page")] = None,
) -> PricePage:
    return MarketDataService(db).get_prices(
        asset_id, interval, start=start, end=end, adjusted=adjusted, limit=limit, cursor=cursor
    )


@router.get("/{asset_id}/latest", response_model=PriceBarOut)
def get_latest_price(
    asset_id: uuid.UUID,
    db: DbSession,
    interval: Literal["1d"] = "1d",
    adjusted: bool = False,
) -> PriceBarOut:
    return MarketDataService(db).get_latest(asset_id, interval, adjusted=adjusted)
