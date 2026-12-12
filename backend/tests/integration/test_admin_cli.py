import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import app.cli as cli
from tests.helpers import API, TEST_PASSWORD


def test_make_and_revoke_admin_from_the_command_line(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(cli, "get_session_factory", lambda: lambda: db)
    email = "boss@example.com"
    client.post(f"{API}/auth/register", json={"email": email, "password": TEST_PASSWORD})
    login = client.post(f"{API}/auth/login", data={"username": email, "password": TEST_PASSWORD})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert client.get(f"{API}/jobs", headers=headers).status_code == 403

    assert cli.main(["make-admin", "Boss@Example.com"]) == 0  # case-insensitive, like login
    assert "now an administrator" in capsys.readouterr().out
    assert client.get(f"{API}/jobs", headers=headers).status_code == 200  # same token, no re-login

    assert cli.main(["revoke-admin", email]) == 0
    assert client.get(f"{API}/jobs", headers=headers).status_code == 403


def test_unknown_user_is_reported(
    db: Session, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "get_session_factory", lambda: lambda: db)
    assert cli.main(["make-admin", "ghost@example.com"]) == 1
    assert "No user with email" in capsys.readouterr().err
