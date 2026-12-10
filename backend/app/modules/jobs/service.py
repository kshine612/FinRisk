import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.jobs.models import JobRun

logger = logging.getLogger(__name__)

RUNNING, SUCCEEDED, FAILED = "running", "succeeded", "failed"


def start_run(db: Session, name: str, *, attempt: int = 1) -> uuid.UUID:
    run = JobRun(name=name, status=RUNNING, attempt=attempt)
    db.add(run)
    db.commit()
    return run.id


def finish_run(
    db: Session,
    run_id: uuid.UUID,
    *,
    ok: bool,
    result: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    run = db.get(JobRun, run_id)
    if run is None:
        return
    run.status = SUCCEEDED if ok else FAILED
    run.finished_at = datetime.now(UTC)
    run.result = result
    run.error = error[:2000] if error else None
    db.commit()


def tracked(
    session_factory: Callable[[], Session],
    name: str,
    attempt: int,
    work: Callable[[], tuple[bool, dict[str, Any]]],
) -> dict[str, Any]:
    """Run `work` and record the outcome. Tracking failures never break the job itself.

    `work` returns (ok, result). An exception is recorded as a failed run and re-raised.
    """
    run_id: uuid.UUID | None = None
    try:
        with session_factory() as db:
            run_id = start_run(db, name, attempt=attempt)
    except Exception:
        logger.exception("Could not record the start of job %s", name)

    def close(ok: bool, result: dict[str, Any] | None, error: str | None) -> None:
        if run_id is None:
            return
        try:
            with session_factory() as db:
                finish_run(db, run_id, ok=ok, result=result, error=error)
        except Exception:
            logger.exception("Could not record the end of job %s", name)

    try:
        ok, result = work()
    except Exception as exc:
        close(False, None, f"{type(exc).__name__}: {exc}")
        raise
    close(ok, result, None if ok else "Finished with failures")
    return result


def recent_runs(db: Session, *, name: str | None, limit: int) -> list[JobRun]:
    query = select(JobRun).order_by(JobRun.started_at.desc()).limit(limit)
    if name:
        query = query.where(JobRun.name == name)
    return list(db.scalars(query))


def get_run(db: Session, run_id: uuid.UUID) -> JobRun | None:
    return db.get(JobRun, run_id)
