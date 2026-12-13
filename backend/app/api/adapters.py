"""Adapters that implement one module's port on top of another module's public service."""

from datetime import date
from uuid import UUID

import pandas as pd
from sqlalchemy.orm import Session

from app.core.ports import AssetRef, PriceHistory
from app.modules.market_data.services.queries import MarketDataService

_COLUMNS = ["open", "high", "low", "close", "adjusted_close", "volume"]


class MarketDataPriceHistory:
    """PriceHistorySource backed by the market data module."""

    interval = "1d"

    def __init__(self, db: Session) -> None:
        self._service = MarketDataService(db)

    def list_assets(self) -> list[AssetRef]:
        return sorted(
            (
                AssetRef(a.id, a.symbol, a.name, a.asset_class, a.currency)
                for a in self._service.list_assets()
                if a.is_active
            ),
            key=lambda ref: ref.symbol,
        )

    def history(
        self, asset_id: UUID, *, start: date | None = None, end: date | None = None
    ) -> PriceHistory:
        asset = self._service.get_asset(asset_id)
        bars = self._service.get_bars(asset_id, self.interval, start=start, end=end)
        frame = pd.DataFrame(
            {
                "open": [float(b.open) for b in bars],
                "high": [float(b.high) for b in bars],
                "low": [float(b.low) for b in bars],
                "close": [float(b.close) for b in bars],
                "adjusted_close": [
                    float(b.adjusted_close if b.adjusted_close is not None else b.close)
                    for b in bars
                ],
                "volume": [float(b.volume) if b.volume is not None else float("nan") for b in bars],
            },
            columns=_COLUMNS,
            index=pd.DatetimeIndex(pd.to_datetime([b.trade_date for b in bars]), name="date"),
            dtype=float,
        )
        return PriceHistory(
            asset_id=asset.id,
            symbol=asset.symbol,
            currency=asset.currency,
            asset_class=asset.asset_class,
            frame=frame,
            synthetic=bool(bars) and self._service.has_synthetic_data(asset_id, self.interval),
        )

    def fx_series(
        self, base: str, quote: str, *, start: date | None = None, end: date | None = None
    ) -> pd.Series:
        rates = self._service.get_fx_rates(base, quote, start=start, end=end)
        return pd.Series(
            [float(r.rate) for r in rates],
            index=pd.DatetimeIndex(pd.to_datetime([r.rate_date for r in rates]), name="date"),
            name=f"{base}{quote}",
            dtype=float,
        )
