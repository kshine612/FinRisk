"""Latency budgets for the heaviest endpoints on three years of daily bars.

The budgets are deliberately generous (several times what a laptop needs) so they only fail on a
real regression, such as an accidental per-row query or an O(n^2) loop. Run just these with
`pytest -m performance -s` to see the timings.
"""

import time
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from tests.helpers import API, find_asset_id

pytestmark = pytest.mark.performance


def timed(call: Callable[[], object]) -> tuple[float, object]:
    started = time.perf_counter()
    result = call()
    return time.perf_counter() - started, result


@pytest.mark.parametrize(
    ("name", "path", "params", "budget"),
    [
        ("positions", "positions", {}, 3.0),
        ("risk", "risk", {}, 5.0),
        ("optimization", "optimization", {"objective": "max_sharpe"}, 8.0),
        ("performance", "performance", {}, 5.0),
        ("stress", "stress", {}, 5.0),
        ("simulation", "simulation", {"horizon": 252, "paths": 5000}, 10.0),
        ("backtest", "backtest", {"lookback": 120, "window": 756}, 20.0),
    ],
)
def test_portfolio_endpoint_latency(
    client: TestClient,
    auth_headers: dict[str, str],
    holdings: str,
    name: str,
    path: str,
    params: dict[str, object],
    budget: float,
) -> None:
    url = f"{API}/portfolios/{holdings}/{path}"
    if name == "stress":
        seconds, response = timed(lambda: client.post(url, headers=auth_headers))
    else:
        seconds, response = timed(lambda: client.get(url, params=params, headers=auth_headers))
    assert response.status_code == 200, response.text  # type: ignore[attr-defined]
    print(f"\n{name}: {seconds * 1000:.0f} ms (budget {budget * 1000:.0f} ms)")
    assert seconds < budget


@pytest.mark.parametrize(
    ("name", "suffix", "budget"),
    [("indicators", "indicators?indicators=sma_50,rsi_14,macd,bollinger", 3.0),
     ("outlook", "outlook", 3.0),
     ("patterns", "patterns?days=500", 3.0)],
)  # fmt: skip
def test_analysis_endpoint_latency(
    client: TestClient,
    auth_headers: dict[str, str],
    holdings: str,
    name: str,
    suffix: str,
    budget: float,
) -> None:
    aid = find_asset_id(client, auth_headers, "AAPL")
    seconds, response = timed(
        lambda: client.get(f"{API}/analysis/{aid}/{suffix}", headers=auth_headers)
    )
    assert response.status_code == 200, response.text  # type: ignore[attr-defined]
    print(f"\n{name}: {seconds * 1000:.0f} ms (budget {budget * 1000:.0f} ms)")
    assert seconds < budget
