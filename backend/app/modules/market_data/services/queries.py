import uuid
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy.orm import Session

from app.core.exceptions import AppError, NotFoundError
from app.modules.market_data.models import Asset, FxRate, PriceBar
from app.modules.market_data.repositories.assets import AssetRepository
from app.modules.market_data.repositories.fx import FxRepository
from app.modules.market_data.repositories.prices import PriceRepository
from app.modules.market_data.schemas import PriceBarOut, PricePage

_SIX_PLACES = Decimal("0.000001")


def _to_out(bar: PriceBar, *, adjusted: bool) -> PriceBarOut:
    """Raw bar, or one scaled so open/high/low/close are on the adjusted_close basis."""
    if adjusted and bar.adjusted_close is not None:
        factor = bar.adjusted_close / bar.close

        def scale(value: Decimal) -> Decimal:
            return (value * factor).quantize(_SIX_PLACES, rounding=ROUND_HALF_UP)

        return PriceBarOut(
            trade_date=bar.trade_date,
            open=scale(bar.open),
            high=scale(bar.high),
            low=scale(bar.low),
            close=bar.adjusted_close,
            adjusted_close=bar.adjusted_close,
            volume=bar.volume,
        )
    return PriceBarOut(
        trade_date=bar.trade_date,
        open=bar.open,
        high=bar.high,
        low=bar.low,
        close=bar.close,
        adjusted_close=bar.adjusted_close,
        volume=bar.volume,
    )


class MarketDataService:
    """Read side of the market data module."""

    def __init__(self, db: Session) -> None:
        self.assets = AssetRepository(db)
        self.prices = PriceRepository(db)
        self.fx = FxRepository(db)

    def list_assets(
        self,
        *,
        asset_class: str | None = None,
        exchange: str | None = None,
        country: str | None = None,
    ) -> list[Asset]:
        return self.assets.list_assets(asset_class=asset_class, exchange=exchange, country=country)

    def get_asset(self, asset_id: uuid.UUID) -> Asset:
        asset = self.assets.get(asset_id)
        if asset is None:
            raise NotFoundError("Asset not found", code="asset_not_found")
        return asset

    def get_prices(
        self,
        asset_id: uuid.UUID,
        interval: str,
        *,
        start: date | None,
        end: date | None,
        adjusted: bool,
        limit: int,
        cursor: str | None,
    ) -> PricePage:
        self.get_asset(asset_id)
        if start and end and start > end:
            raise AppError("start must not be after end", code="invalid_range")
        after: date | None = None
        if cursor:
            try:
                after = date.fromisoformat(cursor)
            except ValueError as exc:
                raise AppError("Invalid cursor", code="invalid_cursor") from exc

        bars = self.prices.query_bars(
            asset_id, interval, start=start, end=end, after=after, limit=limit + 1
        )
        has_more = len(bars) > limit
        page = bars[:limit]
        return PricePage(
            items=[_to_out(bar, adjusted=adjusted) for bar in page],
            next_cursor=page[-1].trade_date.isoformat() if has_more else None,
        )

    def get_latest(self, asset_id: uuid.UUID, interval: str, *, adjusted: bool) -> PriceBarOut:
        self.get_asset(asset_id)
        bar = self.prices.latest_bar(asset_id, interval)
        if bar is None:
            raise NotFoundError("No price data for this asset yet", code="no_price_data")
        return _to_out(bar, adjusted=adjusted)

    def get_bars(
        self,
        asset_id: uuid.UUID,
        interval: str,
        *,
        start: date | None = None,
        end: date | None = None,
    ) -> list[PriceBar]:
        """All stored bars in the range, ascending. Raises NotFoundError for an unknown asset."""
        self.get_asset(asset_id)
        return self.prices.all_bars(asset_id, interval, start=start, end=end)

    def has_synthetic_data(self, asset_id: uuid.UUID, interval: str) -> bool:
        return self.prices.uses_synthetic_source(asset_id, interval)

    def get_fx_rates(
        self, base: str, quote: str, *, start: date | None = None, end: date | None = None
    ) -> list[FxRate]:
        return self.fx.get_rates(base, quote, start=start, end=end)
