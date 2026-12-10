"""Market data ingestion as one callable unit, shared by the CLI and the scheduled worker."""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.modules.market_data.interfaces import ProviderError
from app.modules.market_data.providers.registry import build_fx_providers, build_providers
from app.modules.market_data.services.fx_ingestion import FxIngestionResult, FxIngestionService
from app.modules.market_data.services.ingestion import IngestionResult, IngestionService

logger = logging.getLogger(__name__)

FX_PAIRS = (("USD", "INR"),)


@dataclass
class IngestionSummary:
    prices: list[IngestionResult] = field(default_factory=list)
    fx: list[FxIngestionResult] = field(default_factory=list)
    failures: dict[str, str] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.failures

    def as_dict(self) -> dict[str, object]:
        """JSON-safe form for the task result backend and logs."""
        return {
            "ok": self.ok,
            "assets": len(self.prices),
            "fx_pairs": len(self.fx),
            "rows_written": sum(r.written for r in self.prices) + sum(r.written for r in self.fx),
            "rows_rejected": sum(len(r.rejected) for r in self.prices)
            + sum(len(r.rejected) for r in self.fx),
            "failures": dict(self.failures),
        }


def run_ingestion(db: Session, provider_name: str, start: date, end: date) -> IngestionSummary:
    """Fetch and store prices for every active asset, then exchange rates. Idempotent.

    One failing asset or pair never stops the rest; failures are collected in the summary.
    """
    summary = IngestionSummary()
    results, failures = IngestionService(db, build_providers()).ingest_all(start, end)
    summary.prices = list(results)
    summary.failures.update(failures)

    fx_service = FxIngestionService(db, build_fx_providers())
    for base, quote in FX_PAIRS:
        try:
            summary.fx.append(fx_service.ingest_pair(provider_name, base, quote, start, end))
        except (ProviderError, AppError) as exc:
            summary.failures[f"{base}{quote}"] = str(exc)
    for name, reason in summary.failures.items():
        logger.warning("Ingestion failed for %s: %s", name, reason)
    return summary


def run_daily_ingestion(
    session_factory: Callable[[], Session],
    provider_name: str,
    *,
    today: date,
    lookback_days: int,
) -> IngestionSummary:
    """Refresh the most recent days. The overlap picks up late corrections and missed runs."""
    with session_factory() as db:
        return run_ingestion(db, provider_name, today - timedelta(days=lookback_days), today)
