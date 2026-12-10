import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.modules.jobs.service import recent_runs, tracked
from tests.helpers import API


def factory_for(db: Session) -> sessionmaker[Session]:
    return sessionmaker(bind=db.get_bind(), expire_on_commit=False)


def test_jobs_require_authentication(client: TestClient) -> None:
    assert client.get(f"{API}/jobs").status_code == 401


def test_successful_run_is_recorded_and_listed(
    client: TestClient, auth_headers: dict[str, str], db: Session
) -> None:
    result = tracked(factory_for(db), "daily_ingestion", 1, lambda: (True, {"rows_written": 5}))
    assert result == {"rows_written": 5}

    runs = client.get(f"{API}/jobs", headers=auth_headers).json()
    assert len(runs) == 1
    assert runs[0]["name"] == "daily_ingestion" and runs[0]["status"] == "succeeded"
    assert runs[0]["result"] == {"rows_written": 5} and runs[0]["finished_at"] is not None
    one = client.get(f"{API}/jobs/{runs[0]['id']}", headers=auth_headers)
    assert one.status_code == 200 and one.json()["attempt"] == 1


def test_failed_and_crashed_runs_are_recorded(
    client: TestClient, auth_headers: dict[str, str], db: Session
) -> None:
    factory = factory_for(db)
    tracked(factory, "daily_ingestion", 1, lambda: (False, {"failures": {"AAPL": "timeout"}}))

    def crash() -> tuple[bool, dict[str, object]]:
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        tracked(factory, "other_job", 2, crash)

    by_name = {r["name"]: r for r in client.get(f"{API}/jobs", headers=auth_headers).json()}
    assert by_name["daily_ingestion"]["status"] == "failed"
    assert by_name["daily_ingestion"]["result"]["failures"] == {"AAPL": "timeout"}
    assert by_name["other_job"]["status"] == "failed"
    assert (
        by_name["other_job"]["error"] == "RuntimeError: boom"
        and by_name["other_job"]["attempt"] == 2
    )

    only = client.get(f"{API}/jobs", params={"name": "other_job"}, headers=auth_headers).json()
    assert [r["name"] for r in only] == ["other_job"]
    assert len(recent_runs(db, name=None, limit=1)) == 1


def test_unknown_run_is_404(client: TestClient, auth_headers: dict[str, str]) -> None:
    response = client.get(f"{API}/jobs/00000000-0000-0000-0000-000000000000", headers=auth_headers)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "job_run_not_found"
