import uuid
from collections.abc import Callable, Sequence
from datetime import date
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.modules.market_data.models import PriceBar

_CHUNK_SIZE = 500
_VALUE_COLUMNS = ("open", "high", "low", "close", "adjusted_close", "volume", "source_id")


class PriceRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def upsert_bars(self, rows: Sequence[dict[str, Any]]) -> int:
        """Insert bars or update changed ones; returns how many rows were written.

        The conflict update only fires when a stored value differs, so re-running an
        ingestion over identical data touches nothing and keeps `ingested_at` stable.
        """
        if not rows:
            return 0
        dialect = self.db.get_bind().dialect.name
        insert: Callable[..., Any]
        if dialect == "postgresql":
            insert = pg_insert
        elif dialect == "sqlite":
            insert = sqlite_insert
        else:
            raise NotImplementedError(f"Upsert is not implemented for {dialect}")

        written = 0
        for offset in range(0, len(rows), _CHUNK_SIZE):
            chunk = rows[offset : offset + _CHUNK_SIZE]
            stmt = insert(PriceBar).values(list(chunk))
            changed = or_(
                *(
                    getattr(PriceBar, column).is_distinct_from(getattr(stmt.excluded, column))
                    for column in _VALUE_COLUMNS
                )
            )
            stmt = stmt.on_conflict_do_update(
                index_elements=[PriceBar.asset_id, PriceBar.interval, PriceBar.trade_date],
                set_={
                    **{column: getattr(stmt.excluded, column) for column in _VALUE_COLUMNS},
                    "ingested_at": stmt.excluded.ingested_at,
                },
                where=changed,
            )
            # RETURNING lists exactly the rows inserted or changed. cursor.rowcount is not
            # reliable here: psycopg reports -1 for this statement shape on PostgreSQL.
            written += len(self.db.execute(stmt.returning(PriceBar.trade_date)).all())
        return written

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
