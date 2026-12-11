import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.metrics import HttpMetrics, metrics
from app.main import create_app


def client_for(settings: Settings, **update: object) -> TestClient:
    return TestClient(create_app(settings.model_copy(update=update)))


def test_request_id_is_generated_and_echoed(settings: Settings) -> None:
    client = client_for(settings)
    generated = client.get("/health").headers["X-Request-ID"]
    assert len(generated) == 32
    assert (
        client.get("/health", headers={"X-Request-ID": "abc-123"}).headers["X-Request-ID"]
        == "abc-123"
    )
    # Anything that could be abused in logs is replaced, not echoed.
    bad = client.get("/health", headers={"X-Request-ID": "bad id\twith spaces"})
    assert bad.headers["X-Request-ID"] != "bad id\twith spaces"


def test_metrics_are_off_by_default(settings: Settings) -> None:
    assert client_for(settings).get("/metrics").status_code == 404


def test_metrics_report_requests_by_route_template(settings: Settings) -> None:
    metrics.reset()
    client = client_for(settings, METRICS_ENABLED=True)
    client.get("/health")
    client.get("/api/v1/assets/00000000-0000-0000-0000-000000000000")  # 401, route template kept
    client.get("/does-not-exist")
    body = client.get("/metrics").text
    assert 'http_requests_total{method="GET",route="/health",status="200"} 1' in body
    assert 'route="/api/v1/assets/{asset_id}",status="401"' in body
    assert 'route="unmatched",status="404"' in body
    assert "00000000-0000" not in body  # raw ids never become labels
    assert 'http_request_duration_seconds_count{method="GET",route="/health"} 1' in body


def test_metrics_token_is_required_when_set(settings: Settings) -> None:
    client = client_for(settings, METRICS_ENABLED=True, METRICS_TOKEN="s3cret-token")
    assert client.get("/metrics").status_code == 401
    assert client.get("/metrics", headers={"Authorization": "Bearer wrong"}).status_code == 401
    ok = client.get("/metrics", headers={"Authorization": "Bearer s3cret-token"})
    assert ok.status_code == 200 and "http_requests_total" in ok.text


def test_histogram_buckets_are_cumulative() -> None:
    m = HttpMetrics()
    m.observe("GET", "/x", 200, 0.02)
    m.observe("GET", "/x", 200, 3.0)
    text = m.render()
    assert 'le="0.025"} 1' in text and 'le="2.5"} 1' in text and 'le="5.0"} 2' in text
    assert 'le="+Inf"} 2' in text and '_count{method="GET",route="/x"} 2' in text
    assert pytest.approx(3.02, abs=1e-6) == float(
        next(line for line in text.splitlines() if "_sum" in line).split()[-1]
    )
