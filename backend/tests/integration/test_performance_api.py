from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.helpers import API, SEED_DAY, create_portfolio, find_asset_id, trade


def performance(client: TestClient, headers: dict[str, str], pid: str) -> Any:
    return client.get(f"{API}/portfolios/{pid}/performance", headers=headers)


def test_performance_requires_authentication(client: TestClient) -> None:
    pid = "00000000-0000-0000-0000-000000000000"
    assert client.get(f"{API}/portfolios/{pid}/performance").status_code == 401


def test_empty_portfolio_is_rejected(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    pid = create_portfolio(client, auth_headers)
    response = performance(client, auth_headers, pid)
    assert response.status_code == 422 and response.json()["error"]["code"] == "empty_portfolio"


def test_performance_matches_the_ledger(
    client: TestClient, auth_headers: dict[str, str], holdings: str
) -> None:
    response = performance(client, auth_headers, holdings)
    assert response.status_code == 200, response.text
    body = response.json()
    summary = client.get(f"{API}/portfolios/{holdings}/positions", headers=auth_headers).json()

    assert body["start_date"] == SEED_DAY and body["synthetic_data"] is True
    assert body["current_value_base"] == pytest.approx(summary["total_market_value_base"], rel=0.02)
    # Everything was bought on day one, so net invested is the total cost and TWR is a single run.
    assert body["net_invested_base"] == pytest.approx(summary["total_cost_basis_base"], rel=1e-6)
    assert body["gain_base"] == pytest.approx(
        body["current_value_base"] - body["net_invested_base"]
    )
    curve = body["curve"]
    assert curve[0]["date"] == SEED_DAY and curve[0]["twr_index"] == pytest.approx(1.0)
    assert curve[-1]["twr_index"] == pytest.approx(1 + body["twr_total"])
    assert len(curve) <= 401


def test_adding_money_later_does_not_change_the_time_weighted_return(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    pid = create_portfolio(client, auth_headers)
    assert (
        trade(client, auth_headers, pid, "RELIANCE", quantity="10", price="2500").status_code == 201
    )
    base = performance(client, auth_headers, pid).json()

    aid = find_asset_id(client, auth_headers, "RELIANCE")
    day = "2024-06-03"
    bars = client.get(
        f"{API}/assets/{aid}/prices", params={"start": day, "end": day}, headers=auth_headers
    ).json()["items"]
    close = bars[0]["close"]  # buying at the day's close makes the purchase itself neutral
    added = trade(client, auth_headers, pid, "RELIANCE", quantity="10", price=close, day=day)
    assert added.status_code == 201
    after = performance(client, auth_headers, pid).json()
    assert after["net_invested_base"] > base["net_invested_base"] * 1.2
    # Same asset throughout, so a deposit must not move the time-weighted return.
    assert after["twr_total"] == pytest.approx(base["twr_total"], rel=1e-6)
