import uuid
from collections.abc import Sequence
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.market_data.models import DataSource, PriceBar
from app.modules.market_data.repositories.upsert import upsert_changed

_VALUE_COLUMNS = ("open", "high", "low", "close", "adjusted_close", "volume", "source_id")


class PriceRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def upsert_bars(self, rows: Sequence[dict[str, Any]]) -> int:
        """Insert bars or update changed ones; returns how many rows were written."""
        return upsert_changed(
            self.db,
            PriceBar,
            rows,
            key_columns=("asset_id", "interval", "trade_date"),
            value_columns=_VALUE_COLUMNS,
        )

    def query_bars(
        self,
        asset_id: uuid.UUID,
        interval: str,
        *,
        start: date | None = None,
        end: date | None = None,
        after: date | None = None,
        limit: int = 500,
    ) -> list[PriceBar]:
        """Bars in ascending date order. `after` is an exclusive cursor on trade_date."""
        stmt = select(PriceBar).where(PriceBar.asset_id == asset_id, PriceBar.interval == interval)
        if start is not None:
            stmt = stmt.where(PriceBar.trade_date >= start)
        if end is not None:
            stmt = stmt.where(PriceBar.trade_date <= end)
        if after is not None:
            stmt = stmt.where(PriceBar.trade_date > after)
        stmt = stmt.order_by(PriceBar.trade_date).limit(limit)
        return list(self.db.scalars(stmt))

    def all_bars(
        self,
        asset_id: uuid.UUID,
        interval: str,
        *,
        start: date | None = None,
        end: date | None = None,
    ) -> list[PriceBar]:
        """Every bar in the range, ascending. For calculations that need the whole history."""
        stmt = select(PriceBar).where(PriceBar.asset_id == asset_id, PriceBar.interval == interval)
        if start is not None:
            stmt = stmt.where(PriceBar.trade_date >= start)
        if end is not None:
            stmt = stmt.where(PriceBar.trade_date <= end)
        return list(self.db.scalars(stmt.order_by(PriceBar.trade_date)))

    def latest_bar(self, asset_id: uuid.UUID, interval: str) -> PriceBar | None:
        stmt = (
            select(PriceBar)
            .where(PriceBar.asset_id == asset_id, PriceBar.interval == interval)
            .order_by(PriceBar.trade_date.desc())
            .limit(1)
        )
        return self.db.scalars(stmt).first()

    def latest_trade_date(self, asset_id: uuid.UUID, interval: str) -> date | None:
        bar = self.latest_bar(asset_id, interval)
        return bar.trade_date if bar else None

    def uses_synthetic_source(self, asset_id: uuid.UUID, interval: str) -> bool:
        """True if any stored bar for the asset came from a synthetic data source."""
        stmt = (
            select(DataSource.id)
            .join(PriceBar, PriceBar.source_id == DataSource.id)
            .where(
                PriceBar.asset_id == asset_id,
                PriceBar.interval == interval,
                DataSource.is_synthetic.is_(True),
            )
            .limit(1)
        )
        return self.db.scalars(stmt).first() is not None
