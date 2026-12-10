from datetime import date, timedelta
from unittest.mock import patch

import pytest
from celery.schedules import crontab
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.cli import main as cli_main
from app.core.config import Settings
from app.jobs.ingest import IngestionSummary, run_daily_ingestion, run_ingestion
from app.modules.market_data.models import FxRate, PriceBar
from app.worker import celery_app as worker

TODAY = date(2024, 6, 14)  # a Friday


def count(db: Session, model: type) -> int:
    db.expire_all()
    return db.scalar(select(func.count()).select_from(model)) or 0


@pytest.fixture
def factory(seeded: Session) -> sessionmaker[Session]:
    return sessionmaker(bind=seeded.get_bind(), expire_on_commit=False)


def test_a_full_run_stores_prices_and_rates(seeded: Session) -> None:
    summary = run_ingestion(seeded, "demo", date(2024, 1, 1), TODAY)
    assert summary.ok
    assert len(summary.prices) == 6 and len(summary.fx) == 1
    assert count(seeded, PriceBar) == sum(r.written for r in summary.prices) > 0
    assert count(seeded, FxRate) > 0
    assert summary.as_dict()["rows_written"] == count(seeded, PriceBar) + count(seeded, FxRate)


def test_running_again_writes_nothing(seeded: Session) -> None:
    run_ingestion(seeded, "demo", date(2024, 1, 1), TODAY)
    again = run_ingestion(seeded, "demo", date(2024, 1, 1), TODAY)
    assert again.as_dict()["rows_written"] == 0


def test_the_daily_job_refreshes_only_the_lookback_window(
    seeded: Session, factory: sessionmaker[Session]
) -> None:
    summary = run_daily_ingestion(factory, "demo", today=TODAY, lookback_days=10)
    assert summary.ok
    earliest = seeded.scalar(select(func.min(PriceBar.trade_date)))
    assert earliest is not None and earliest >= TODAY - timedelta(days=10)
    # A second run with a wider window fills in the older days without duplicating the rest.
    before = count(seeded, PriceBar)
    run_daily_ingestion(factory, "demo", today=TODAY, lookback_days=20)
    assert count(seeded, PriceBar) > before


def test_a_missing_data_source_is_reported_not_raised(db: Session) -> None:
    # Nothing was seeded, so no asset is active and the FX pair has no source row.
    summary = run_ingestion(db, "demo", date(2024, 1, 1), TODAY)
    assert not summary.ok
    assert "USDINR" in summary.failures


def test_the_task_runs_through_celery_and_returns_a_json_summary(
    seeded: Session, factory: sessionmaker[Session]
) -> None:
    with patch.object(worker, "get_session_factory", return_value=factory):
        result = worker.ingest_daily.apply(kwargs={"lookback_days": 14})
    assert result.successful()
    summary = result.get()
    assert summary["ok"] is True and summary["rows_written"] > 0
    assert count(seeded, PriceBar) > 0


def test_failures_are_retried_then_reported(
    monkeypatch: pytest.MonkeyPatch, factory: sessionmaker[Session]
) -> None:
    calls = []

    def failing(*args: object, **kwargs: object) -> IngestionSummary:
        calls.append(1)
        return IngestionSummary(failures={"RELIANCE": "provider down"})

    monkeypatch.setattr(worker, "run_daily_ingestion", failing)
    monkeypatch.setattr(worker.ingest_daily, "default_retry_delay", 0)
    with patch.object(worker, "get_session_factory", return_value=factory):
        result = worker.ingest_daily.apply()
    assert len(calls) == 3  # first try plus two retries
    assert result.get()["failures"] == {"RELIANCE": "provider down"}


def test_the_schedule_runs_on_weekdays_after_the_us_close() -> None:
    entry = worker.celery_app.conf.beat_schedule["daily-market-data-ingestion"]
    assert entry["task"] == "finrisk.ingest_daily" == worker.ingest_daily.name
    schedule = entry["schedule"]
    assert isinstance(schedule, crontab)
    assert schedule.hour == {22} and schedule.minute == {0}
    assert schedule.day_of_week == {1, 2, 3, 4, 5}


def test_celery_only_accepts_json(settings: Settings) -> None:
    conf = worker.celery_app.conf
    assert conf.task_serializer == "json" and list(conf.accept_content) == ["json"]
    assert conf.task_acks_late is True


def test_the_cli_uses_the_same_job(
    seeded: Session, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import app.cli as cli

    monkeypatch.setattr(cli, "get_session_factory", lambda: lambda: seeded)
    assert cli_main(["ingest", "--start", "2024-05-01", "--end", "2024-06-14"]) == 0
    out = capsys.readouterr().out
    assert "RELIANCE" in out and "USDINR" in out
