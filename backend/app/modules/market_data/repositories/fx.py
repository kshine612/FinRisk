from collections.abc import Sequence
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.market_data.models import FxRate
from app.modules.market_data.repositories.upsert import upsert_changed


class FxRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def upsert_rates(self, rows: Sequence[dict[str, Any]]) -> int:
        return upsert_changed(
            self.db,
            FxRate,
            rows,
            key_columns=("base_currency", "quote_currency", "rate_date"),
            value_columns=("rate", "source_id"),
        )

    def get_rates(
        self, base: str, quote: str, *, start: date | None = None, end: date | None = None
    ) -> list[FxRate]:
        stmt = select(FxRate).where(FxRate.base_currency == base, FxRate.quote_currency == quote)
        if start is not None:
            stmt = stmt.where(FxRate.rate_date >= start)
        if end is not None:
            stmt = stmt.where(FxRate.rate_date <= end)
        return list(self.db.scalars(stmt.order_by(FxRate.rate_date)))
