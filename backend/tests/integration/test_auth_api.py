from fastapi.testclient import TestClient
from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app.modules.auth.models import User
from tests.helpers import API

EMAIL = "kj@example.com"
PASSWORD = "correct-horse-battery"


def register(client: TestClient, email: str = EMAIL, password: str = PASSWORD):  # type: ignore[no-untyped-def]
    return client.post(f"{API}/auth/register", json={"email": email, "password": password})


def login(client: TestClient, email: str = EMAIL, password: str = PASSWORD):  # type: ignore[no-untyped-def]
    return client.post(f"{API}/auth/login", data={"username": email, "password": password})


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_register_returns_the_user_without_secrets(client: TestClient) -> None:
    response = register(client)
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == EMAIL
    assert body["is_active"] is True
    assert "password" not in body
    assert "password_hash" not in body


def test_register_normalizes_email_and_rejects_duplicates(client: TestClient) -> None:
    assert register(client, "KJ@Example.com").json()["email"] == EMAIL
    duplicate = register(client, EMAIL)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "email_taken"


def test_register_validation_errors_use_the_error_envelope(client: TestClient) -> None:
    response = register(client, password="short")
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert any(item["location"][-1] == "password" for item in error["details"])


def test_register_rejects_an_invalid_email(client: TestClient) -> None:
    assert register(client, email="not-an-email").status_code == 422


def test_login_token_opens_the_me_endpoint(client: TestClient) -> None:
    register(client)
    response = login(client)
    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    me = client.get(f"{API}/auth/me", headers=bearer(response.json()["access_token"]))
    assert me.status_code == 200
    assert me.json()["email"] == EMAIL


def test_login_email_is_case_insensitive(client: TestClient) -> None:
    register(client)
    assert login(client, "KJ@EXAMPLE.COM").status_code == 200


def test_wrong_password_and_unknown_user_look_the_same(client: TestClient) -> None:
    register(client)
    wrong = login(client, password="not-the-password")
    unknown = login(client, email="nobody@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert wrong.json()["error"]["code"] == "invalid_credentials"


def test_me_requires_a_token(client: TestClient) -> None:
    response = client.get(f"{API}/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_me_rejects_a_garbage_token(client: TestClient) -> None:
    assert client.get(f"{API}/auth/me", headers=bearer("garbage")).status_code == 401


def test_token_stops_working_when_the_user_is_deleted(client: TestClient, db: Session) -> None:
    register(client)
    token = login(client).json()["access_token"]
    db.execute(delete(User))
    db.commit()
    assert client.get(f"{API}/auth/me", headers=bearer(token)).status_code == 401


def test_inactive_user_cannot_log_in_or_use_an_existing_token(
    client: TestClient, db: Session
) -> None:
    register(client)
    token = login(client).json()["access_token"]
    db.execute(update(User).values(is_active=False))
    db.commit()
    assert client.get(f"{API}/auth/me", headers=bearer(token)).status_code == 401
    assert login(client).status_code == 401


def test_login_is_rate_limited_after_repeated_failures(client: TestClient) -> None:
    register(client)
    for _ in range(3):
        assert login(client, password="wrong-password").status_code == 401
    blocked = login(client, password="wrong-password")
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"
    assert blocked.headers["Retry-After"] == "60"
    # The limit is per account, so another email is unaffected.
    assert login(client, email="other@example.com").status_code == 401


def test_successful_login_resets_the_failure_count(client: TestClient) -> None:
    register(client)
    for _ in range(2):
        login(client, password="wrong-password")
    assert login(client).status_code == 200
    for _ in range(2):
        assert login(client, password="wrong-password").status_code == 401
