from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

ORIGIN = "https://app.example.com"


def make_client(settings: Settings, origins: str) -> TestClient:
    return TestClient(create_app(settings.model_copy(update={"CORS_ORIGINS": origins})))


def preflight(client: TestClient, origin: str):  # type: ignore[no-untyped-def]
    return client.options(
        "/api/v1/portfolios",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        },
    )


def test_cross_origin_access_is_off_by_default(settings: Settings) -> None:
    response = preflight(make_client(settings, ""), ORIGIN)
    assert "access-control-allow-origin" not in response.headers


def test_configured_origins_are_allowed_and_others_are_not(settings: Settings) -> None:
    client = make_client(settings, f"{ORIGIN}, http://localhost:5173")
    allowed = preflight(client, ORIGIN)
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-credentials" not in allowed.headers
    assert "access-control-allow-origin" not in preflight(client, "https://evil.example").headers
