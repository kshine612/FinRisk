"""Celery application and schedule.

    uv run celery -A app.worker.celery_app worker --loglevel=info
    uv run celery -A app.worker.celery_app beat --loglevel=info

Run exactly one beat process. Any number of workers may run; the task is idempotent.
"""

import logging
from datetime import UTC, datetime

from celery import Celery
from celery.schedules import crontab

from app.core.config import get_settings
from app.database.session import get_session_factory
from app.jobs.ingest import run_daily_ingestion
from app.modules.jobs.service import tracked

logger = logging.getLogger(__name__)

settings = get_settings()

celery_app = Celery("finrisk", broker=settings.REDIS_URL, backend=settings.REDIS_URL)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,  # a crashed worker's task is redelivered; ingestion is idempotent
    worker_prefetch_multiplier=1,
    result_expires=7 * 24 * 3600,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "daily-market-data-ingestion": {
            "task": "finrisk.ingest_daily",
            # Weekdays, after the US close (21:00 UTC). Indian markets have closed by then too.
            "schedule": crontab(
                hour=settings.INGEST_HOUR_UTC, minute=settings.INGEST_MINUTE_UTC, day_of_week="1-5"
            ),
        }
    },
)


@celery_app.task(name="finrisk.ingest_daily", bind=True, max_retries=2, default_retry_delay=300)
def ingest_daily(self, lookback_days: int | None = None) -> dict[str, object]:  # type: ignore[no-untyped-def]
    """Refresh recent prices and exchange rates. Retries when anything failed."""
    current = get_settings()
    factory = get_session_factory()
    failures: dict[str, str] = {}

    def work() -> tuple[bool, dict[str, object]]:
        summary = run_daily_ingestion(
            factory,
            current.MARKET_DATA_PROVIDER,
            today=datetime.now(UTC).date(),
            lookback_days=lookback_days or current.INGEST_LOOKBACK_DAYS,
        )
        failures.update(summary.failures)
        return summary.ok, summary.as_dict()

    result = tracked(factory, "daily_ingestion", self.request.retries + 1, work)
    if not failures:
        logger.info("Daily ingestion finished: %s", result)
        return result
    if self.request.retries < self.max_retries:
        logger.warning("Daily ingestion had failures, retrying: %s", failures)
        raise self.retry(countdown=self.default_retry_delay)
    logger.error("Daily ingestion finished with failures: %s", result)
    return result
