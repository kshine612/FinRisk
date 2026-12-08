import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class AssetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    symbol: str
    name: str
    asset_class: str
    instrument_type: str
    exchange: str
    country: str
    currency: str
    price_unit: str
    timezone: str
    is_active: bool


class PriceBarOut(BaseModel):
    """Decimals serialize as JSON strings, so prices never pass through floats."""

    trade_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    adjusted_close: Decimal | None
    volume: Decimal | None


class PricePage(BaseModel):
    items: list[PriceBarOut]
    next_cursor: str | None = None
