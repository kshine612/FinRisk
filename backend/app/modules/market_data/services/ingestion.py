import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta

from sqlalchemy.orm import Session
from tenacity import (
    Retrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)
from tenacity.wait import wait_base

from app.core.exceptions import NotFoundError
from app.modules.market_data.interfaces import (
    AssetRef,
    Interval,
    MarketDataProvider,
    ProviderError,
    ProviderUnavailableError,
    RawBar,
)
from app.modules.market_data.models import Asset
from app.modules.market_data.repositories.assets import AssetRepository
from app.modules.market_data.repositories.prices import PriceRepository
from app.modules.market_data.validation import RejectedBar, validate_bar

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IngestionResult:
    symbol: str
    source: str
    fetched: int
    written: int
    rejected: list[RejectedBar] = field(default_factory=list)


class IngestionService:
    def __init__(
        self,
        db: Session,
        providers: Mapping[str, MarketDataProvider],
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        retry_wait: wait_base | None = None,
    ) -> None:
        self.db = db
        self.providers = providers
        self.assets = AssetRepository(db)
        self.prices = PriceRepository(db)
        self.clock = clock
        self._retry_wait = retry_wait or wait_exponential(multiplier=0.5, max=5)

    def ingest_asset(
        self, asset: Asset, start: date, end: date, interval: Interval = "1d"
    ) -> IngestionResult:
        provider, ref, source_id, source_name = self._route(asset)
        bars = self._fetch_with_retry(provider, ref, interval, start, end)

        now = self.clock()
        # One day of tolerance: exchanges ahead of UTC can be on tomorrow's date.
        latest_allowed = now.date() + timedelta(days=1)
        rows: list[dict[str, object]] = []
        rejected: list[RejectedBar] = []
        for bar in bars:
            reason = validate_bar(bar, latest_allowed)
            if reason is not None:
                rejected.append(RejectedBar(bar.trade_date, reason))
                continue
            rows.append(
                {
                    "asset_id": asset.id,
                    "interval": interval,
                    "trade_date": bar.trade_date,
                    "open": bar.open,
                    "high": bar.high,
                    "low": bar.low,
                    "close": bar.close,
                    "adjusted_close": bar.adjusted_close,
                    "volume": bar.volume,
                    "source_id": source_id,
                    "ingested_at": now,
                }
            )

        try:
            written = self.prices.upsert_bars(rows)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        if rejected:
            logger.warning(
                "%s: rejected %d invalid bars from %s", asset.symbol, len(rejected), source_name
            )
        return IngestionResult(asset.symbol, source_name, len(bars), written, rejected)

    def ingest_all(
        self, start: date, end: date, interval: Interval = "1d"
    ) -> tuple[list[IngestionResult], dict[str, str]]:
        """Ingest every active asset. One asset failing does not stop the rest."""
        results: list[IngestionResult] = []
        failures: dict[str, str] = {}
        for asset in self.assets.list_assets():
            try:
                results.append(self.ingest_asset(asset, start, end, interval))
            except (ProviderError, NotFoundError) as exc:
                logger.error("Ingestion failed for %s: %s", asset.symbol, exc)
                failures[asset.symbol] = str(exc)
        return results, failures

    def _route(self, asset: Asset):  # type: ignore[no-untyped-def]
        for mapping, source in self.assets.active_mappings(asset.id):
            provider = self.providers.get(source.name)
            if provider is None:
                continue
            ref = AssetRef(
                asset_id=asset.id,
                provider_symbol=mapping.provider_symbol,
                currency=asset.currency,
                exchange=asset.exchange,
            )
            if provider.supports(ref):
                return provider, ref, source.id, source.name
        raise NotFoundError(
            f"No usable data provider is mapped to {asset.symbol}", code="no_provider_mapping"
        )

    def _fetch_with_retry(
        self,
        provider: MarketDataProvider,
        ref: AssetRef,
        interval: Interval,
        start: date,
        end: date,
    ) -> list[RawBar]:
        retrying = Retrying(
            retry=retry_if_exception_type(ProviderUnavailableError),
            stop=stop_after_attempt(3),
            wait=self._retry_wait,
            reraise=True,
        )
        return retrying(provider.fetch_bars, ref, interval, start, end)
