import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.main import create_app
from tests.helpers import API, TEST_PASSWORD, create_portfolio

SECRET = "x" * 40


def settings_for(**update: object) -> Settings:
    return Settings(JWT_SECRET_KEY=SECRET, **update)  # type: ignore[arg-type]


def test_security_headers_on_api_responses() -> None:
    client = TestClient(create_app(settings_for()))
    response = client.get("/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Content-Security-Policy"] == "default-src 'none'"


def test_docs_follow_the_environment() -> None:
    dev = TestClient(create_app(settings_for(APP_ENV="development")))
    assert dev.get("/docs").status_code == 200
    assert "Content-Security-Policy" not in dev.get("/docs").headers  # docs need their assets
    prod = TestClient(create_app(settings_for(APP_ENV="production")))
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert prod.get(path).status_code == 404
    forced = TestClient(create_app(settings_for(APP_ENV="production", DOCS_ENABLED=True)))
    assert forced.get("/openapi.json").status_code == 200


def test_unsigned_jwt_algorithms_are_refused() -> None:
    with pytest.raises(ValidationError):
        settings_for(JWT_ALGORITHM="none")


def test_forged_and_tampered_tokens_are_rejected(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    import jwt

    token = auth_headers["Authorization"].split()[1]
    user_id = client.get(f"{API}/auth/me", headers=auth_headers).json()["id"]
    bad = {
        "unsigned": jwt.encode({"sub": user_id, "exp": 4102444800}, key="", algorithm="none"),
        "wrong key": jwt.encode({"sub": user_id, "exp": 4102444800}, "y" * 40, algorithm="HS256"),
        "no expiry": jwt.encode({"sub": user_id}, "y" * 40, algorithm="HS256"),
        "tampered": token[:-3] + ("AAA" if not token.endswith("AAA") else "BBB"),
    }
    for name, value in bad.items():
        response = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {value}"})
        assert response.status_code == 401, name


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "performance"),
        ("get", "risk"),
        ("get", "optimization"),
        ("get", "simulation"),
        ("get", "backtest"),
        ("post", "stress"),
    ],
)
def test_other_users_cannot_run_analytics_on_my_portfolio(
    client: TestClient, auth_headers: dict[str, str], method: str, path: str
) -> None:
    pid = create_portfolio(client, auth_headers)
    client.post(
        f"{API}/auth/register", json={"email": "intruder@example.com", "password": TEST_PASSWORD}
    )
    login = client.post(
        f"{API}/auth/login", data={"username": "intruder@example.com", "password": TEST_PASSWORD}
    )
    other = {"Authorization": f"Bearer {login.json()['access_token']}"}
    response = getattr(client, method)(f"{API}/portfolios/{pid}/{path}", headers=other)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "portfolio_not_found"


def test_oversized_passwords_are_refused_before_hashing(client: TestClient) -> None:
    response = client.post(
        f"{API}/auth/register",
        json={"email": "big@example.com", "password": "a" * 5000},
    )
    assert response.status_code == 422
