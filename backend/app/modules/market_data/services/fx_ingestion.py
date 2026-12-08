import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session
from tenacity import Retrying, retry_if_exception_type, stop_after_attempt, wait_exponential
from tenacity.wait import wait_base

from app.core.exceptions import NotFoundError
from app.modules.market_data.interfaces import FxProvider, FxRatePoint, ProviderUnavailableError
from app.modules.market_data.models import DataSource
from app.modules.market_data.repositories.fx import FxRepository

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FxIngestionResult:
    pair: str
    source: str
    fetched: int
    written: int
    rejected: list[date] = field(default_factory=list)


class FxIngestionService:
    def __init__(
        self,
        db: Session,
        providers: Mapping[str, FxProvider],
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        retry_wait: wait_base | None = None,
    ) -> None:
        self.db = db
        self.providers = providers
        self.fx = FxRepository(db)
        self.clock = clock
        self._retry_wait = retry_wait or wait_exponential(multiplier=0.5, max=5)

    def ingest_pair(
        self, provider_name: str, base: str, quote: str, start: date, end: date
    ) -> FxIngestionResult:
        provider = self.providers.get(provider_name)
        source = self.db.scalar(select(DataSource).where(DataSource.name == provider_name))
        if provider is None or source is None:
            raise NotFoundError(
                f"No FX data source named {provider_name!r}", code="unknown_data_source"
            )

        retrying = Retrying(
            retry=retry_if_exception_type(ProviderUnavailableError),
            stop=stop_after_attempt(3),
            wait=self._retry_wait,
            reraise=True,
        )
        points: list[FxRatePoint] = retrying(provider.fetch_rates, base, quote, start, end)

        now = self.clock()
        latest_allowed = now.date() + timedelta(days=1)
        rows: list[dict[str, object]] = []
        rejected: list[date] = []
        for point in points:
            if point.rate <= Decimal(0) or point.rate_date > latest_allowed:
                rejected.append(point.rate_date)
                continue
            rows.append(
                {
                    "base_currency": base,
                    "quote_currency": quote,
                    "rate_date": point.rate_date,
                    "rate": point.rate,
                    "source_id": source.id,
                    "ingested_at": now,
                }
            )
        try:
            written = self.fx.upsert_rates(rows)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        if rejected:
            logger.warning("%s%s: rejected %d invalid rates", base, quote, len(rejected))
        return FxIngestionResult(f"{base}{quote}", source.name, len(points), written, rejected)
