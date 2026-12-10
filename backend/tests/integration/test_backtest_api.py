import pytest
from fastapi.testclient import TestClient

from tests.helpers import API


def backtest(client: TestClient, headers: dict[str, str], pid: str, **params: object):  # type: ignore[no-untyped-def]
    return client.get(f"{API}/portfolios/{pid}/backtest", params=params, headers=headers)


def test_backtest_requires_authentication(client: TestClient) -> None:
    pid = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"{API}/portfolios/{pid}/backtest").status_code == 401


def test_backtest_runs_all_strategies(
    client: TestClient, auth_headers: dict[str, str], holdings: str
) -> None:
    response = backtest(client, auth_headers, holdings, lookback=120, window=500)
    assert response.status_code == 200
    body = response.json()
    assert [s["strategy"] for s in body["strategies"]] == [
        "equal_weight", "min_variance", "risk_parity", "max_sharpe", "current",
    ]  # fmt: skip
    assert body["synthetic_data"] is True and body["start_date"] < body["end_date"]
    for s in body["strategies"]:
        assert sum(s["final_weights"].values()) == pytest.approx(1.0)
        assert s["curve"][-1]["value"] == pytest.approx(1 + s["total_return"])
        assert s["rebalances"] >= 2


def test_backtest_costs_and_strategy_selection(
    client: TestClient, auth_headers: dict[str, str], holdings: str
) -> None:
    free = backtest(client, auth_headers, holdings, strategies="min_variance", lookback=120)
    costly = backtest(
        client, auth_headers, holdings, strategies="min_variance", lookback=120, cost_bps=100
    )
    a, b = free.json()["strategies"][0], costly.json()["strategies"][0]
    assert len(free.json()["strategies"]) == 1
    assert b["total_return"] < a["total_return"]


def test_backtest_validation(
    client: TestClient, auth_headers: dict[str, str], holdings: str
) -> None:
    r = backtest(client, auth_headers, holdings, strategies="magic")
    assert r.status_code == 422 and r.json()["error"]["code"] == "unknown_strategy"
    r = backtest(client, auth_headers, holdings, window=300, lookback=300)
    assert r.status_code == 422 and r.json()["error"]["code"] == "insufficient_data"
    r = backtest(client, auth_headers, holdings, max_weight=0.2)
    assert r.status_code == 422 and r.json()["error"]["code"] == "optimization_failed"
