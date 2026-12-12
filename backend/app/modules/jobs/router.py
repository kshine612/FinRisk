import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.ports import require_admin
from app.database.session import get_db
from app.modules.jobs import service

router = APIRouter(prefix="/jobs", tags=["jobs"], dependencies=[Depends(require_admin)])


class JobRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    status: str
    attempt: int
    started_at: datetime
    finished_at: datetime | None
    result: dict[str, Any] | None
    error: str | None


@router.get("", response_model=list[JobRunOut])
def list_runs(
    db: Annotated[Session, Depends(get_db)],
    name: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[JobRunOut]:
    """Most recent background job runs, newest first (for example the daily ingestion)."""
    return [JobRunOut.model_validate(r) for r in service.recent_runs(db, name=name, limit=limit)]


@router.get("/{run_id}", response_model=JobRunOut)
def get_run(run_id: uuid.UUID, db: Annotated[Session, Depends(get_db)]) -> JobRunOut:
    run = service.get_run(db, run_id)
    if run is None:
        raise NotFoundError("Job run not found", code="job_run_not_found")
    return JobRunOut.model_validate(run)
