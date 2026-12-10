from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.helpers import API, TEST_PASSWORD, create_portfolio, trade


def positions(client: TestClient, headers: dict[str, str], pid: str) -> dict[str, dict[str, Any]]:
    body = client.get(f"{API}/portfolios/{pid}/positions", headers=headers).json()
    return {p["symbol"]: p for p in body["positions"]}


def stress(
    client: TestClient, headers: dict[str, str], pid: str, payload: dict[str, Any] | None = None
) -> Any:
    return client.post(f"{API}/portfolios/{pid}/stress", json=payload, headers=headers)


def simulate(client: TestClient, headers: dict[str, str], pid: str, **params: Any) -> Any:
    return client.get(f"{API}/portfolios/{pid}/simulation", params=params, headers=headers)


# ----- stress testing ------------------------------------------------------------------------


def test_stress_and_simulation_require_authentication(client: TestClient) -> None:
    pid = "00000000-0000-0000-0000-000000000000"
    assert client.post(f"{API}/portfolios/{pid}/stress").status_code == 401
    assert client.get(f"{API}/portfolios/{pid}/simulation").status_code == 401


def test_standard_scenarios_apply_to_the_right_asset_classes(
    client: TestClient, auth_headers: dict[str, str], holdings: str
) -> None:
    body = stress(client, auth_headers, holdings).json()
    held = positions(client, auth_headers, holdings)
    total = body["total_value_base"]
    assert total == pytest.approx(sum(p["market_value_base"] for p in held.values()))
    equities = held["RELIANCE"]["market_value_base"] + held["AAPL"]["market_value_base"]
    gold = held["XAUUSD"]["market_value_base"]
    foreign = (
        held["AAPL"]["market_value_base"] + held["XAUUSD"]["market_value_base"]
    )  # USD, base INR
    by_name = {s["name"]: s for s in body["scenarios"]}

    assert len(body["scenarios"]) == 7 and not any(s["custom"] for s in body["scenarios"])
    assert by_name["Equity sell-off"]["change_base"] == pytest.approx(-0.20 * equities)
    assert by_name["Gold rally"]["change_base"] == pytest.approx(0.15 * gold)
    assert by_name["Base currency weakens 5%"]["change_base"] == pytest.approx(0.05 * foreign)
    assert by_name["Equity sell-off"]["change_pct"] == pytest.approx(-0.20 * equities / total)
    for scenario in body["scenarios"]:
        assert scenario["value_after_base"] == pytest.approx(total + scenario["change_base"])
        assert sum(p["change_base"] for p in scenario["positions"]) == pytest.approx(
            scenario["change_base"]
        )
    reliance = {p["symbol"]: p for p in by_name["Base currency weakens 5%"]["positions"]}[
        "RELIANCE"
    ]
    assert reliance["change_base"] == 0  # already in the base currency


def test_custom_scenarios_are_added_and_can_replace_the_standard_ones(
    client: TestClient, auth_headers: dict[str, str], holdings: str
) -> None:
    custom = {"name": "My shock", "equity": -0.5, "gold": 0.2, "fx": 0.1}
    both = stress(client, auth_headers, holdings, {"scenarios": [custom]}).json()["scenarios"]
    assert len(both) == 8 and both[-1]["custom"] is True and both[-1]["name"] == "My shock"
    only = stress(
        client, auth_headers, holdings, {"scenarios": [custom], "include_standard": False}
    ).json()["scenarios"]
    assert [s["name"] for s in only] == ["My shock"]
    held = positions(client, auth_headers, holdings)
    expected_aapl = held["AAPL"]["market_value_base"] * (0.5 * 1.1 - 1)
    aapl = {p["symbol"]: p for p in only[0]["positions"]}["AAPL"]
    assert aapl["change_base"] == pytest.approx(expected_aapl)  # price and currency compound


def test_historical_windows_are_losses_that_cover_the_var(
    client: TestClient, auth_headers: dict[str, str], holdings: str
) -> None:
    body = stress(client, auth_headers, holdings).json()
    windows = {w["horizon_days"]: w for w in body["historical"]}
    assert set(windows) == {1, 5, 21}
    assert body["observations"] == 504
    for w in windows.values():
        assert w["worst_return"] < 0
        assert w["change_base"] == pytest.approx(w["worst_return"] * body["total_value_base"])
        assert w["start_date"] <= w["end_date"]
    assert windows[1]["start_date"] == windows[1]["end_date"]
    assert windows[21]["worst_return"] <= windows[5]["worst_return"] <= windows[1]["worst_return"]
    # The single worst day is at least as bad as the 95% one-day VaR over the same window.
    risk = client.get(
        f"{API}/portfolios/{holdings}/risk", params={"window": 504}, headers=auth_headers
    ).json()
    assert -windows[1]["worst_return"] >= risk["value_at_risk_1d"] - 1e-9


def test_stress_is_read_only_and_labelled(
    client: TestClient, auth_headers: dict[str, str], holdings: str
) -> None:
    before = client.get(f"{API}/portfolios/{holdings}/transactions", headers=auth_headers).json()
    body = stress(client, auth_headers, holdings).json()
    assert (
        client.get(f"{API}/portfolios/{holdings}/transactions", headers=auth_headers).json()
        == before
    )
    assert body["synthetic_data"] is True
    assert any("not forecasts" in n for n in body["notes"])


@pytest.mark.parametrize(
    "payload",
    [
        {"scenarios": [{"name": "x", "equity": -1.5}]},
        {"scenarios": [{"name": "", "equity": -0.1}]},
        {"scenarios": [{"name": "x", "fx": -0.95}]},
        {"scenarios": [{"name": str(i)} for i in range(11)]},
        {"window": 100},
    ],
)
def test_invalid_stress_requests_are_rejected(
    client: TestClient, auth_headers: dict[str, str], holdings: str, payload: dict[str, Any]
) -> None:
    response = stress(client, auth_headers, holdings, payload)
    assert response.status_code == 422 and response.json()["error"]["code"] == "validation_error"


def test_stress_needs_positions_and_history(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    pid = create_portfolio(client, auth_headers)
    assert stress(client, auth_headers, pid).json()["error"]["code"] == "empty_portfolio"
    trade(client, auth_headers, pid, "AAPL")
    short = stress(client, auth_headers, pid, {"window": 2520})
    assert short.status_code == 422 and short.json()["error"]["code"] == "insufficient_data"


def test_stress_is_private_to_the_owner(
    client: TestClient, auth_headers: dict[str, str], holdings: str
) -> None:
    client.post(
        f"{API}/auth/register", json={"email": "snoop@example.com", "password": TEST_PASSWORD}
    )
    login = client.post(
        f"{API}/auth/login", data={"username": "snoop@example.com", "password": TEST_PASSWORD}
    )
    other = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert stress(client, other, holdings).status_code == 404
    assert simulate(client, other, holdings).status_code == 404


# ----- Monte Carlo simulation ----------------------------------------------------------------


def test_simulation_fan_starts_at_todays_value_and_is_ordered(
    client: TestClient, auth_headers: dict[str, str], holdings: str
) -> None:
    response = simulate(client, auth_headers, holdings, horizon=120, paths=500)
    assert response.status_code == 200, response.text
    body = response.json()
    total = positions(client, auth_headers, holdings)
    start = sum(p["market_value_base"] for p in total.values())
    assert body["start_value_base"] == pytest.approx(start)
    assert (body["horizon"], body["paths"], body["method"], body["seed"]) == (
        120,
        500,
        "bootstrap",
        42,
    )

    bands = body["bands"]
    assert bands[0]["day"] == 0 and bands[-1]["day"] == 120
    first = bands[0]
    assert all(first[k] == pytest.approx(start) for k in ("p5", "p25", "p50", "p75", "p95"))
    for point in bands:
        assert point["p5"] <= point["p25"] <= point["p50"] <= point["p75"] <= point["p95"]
    assert bands[-1]["p95"] - bands[-1]["p5"] > bands[1]["p95"] - bands[1]["p5"]  # the fan widens
    terminal = body["terminal_value_base"]
    assert terminal["p50"] == pytest.approx(bands[-1]["p50"])
    assert terminal["p5"] <= terminal["p50"] <= terminal["p95"]


def test_simulation_summary_statistics_are_consistent(
    client: TestClient, auth_headers: dict[str, str], holdings: str
) -> None:
    body = simulate(client, auth_headers, holdings, horizon=252, paths=1000).json()
    assert 0 <= body["probability_of_loss"] <= 1
    assert 0 <= body["expected_shortfall_5pct"] < 1
    assert 0 <= body["max_drawdown_median"] <= body["max_drawdown_p95"] < 1
    assert body["synthetic_data"] is True and body["observations"] == 504
    # If under 95% of paths ended above 5th percentile's complement, the shortfall is defined.
    if body["terminal_value_base"]["p5"] < body["start_value_base"]:
        assert body["expected_shortfall_5pct"] > 0
    assert any("seed" in n for n in body["notes"])


def test_the_same_seed_repeats_and_a_different_seed_does_not(
    client: TestClient, auth_headers: dict[str, str], holdings: str
) -> None:
    a = simulate(client, auth_headers, holdings, horizon=60, paths=300, seed=7).json()
    b = simulate(client, auth_headers, holdings, horizon=60, paths=300, seed=7).json()
    c = simulate(client, auth_headers, holdings, horizon=60, paths=300, seed=8).json()
    assert a == b
    assert a["terminal_value_base"] != c["terminal_value_base"]


def test_both_methods_work_and_say_how_they_were_made(
    client: TestClient, auth_headers: dict[str, str], holdings: str
) -> None:
    normal = simulate(client, auth_headers, holdings, horizon=60, paths=300, method="normal").json()
    boot = simulate(
        client, auth_headers, holdings, horizon=60, paths=300, method="bootstrap"
    ).json()
    assert normal["method"] == "normal" and boot["method"] == "bootstrap"
    assert any("normal distribution" in n for n in normal["notes"])
    assert any("resampled" in n for n in boot["notes"])


@pytest.mark.parametrize(
    "params",
    [
        {"horizon": 1},
        {"horizon": 1000},
        {"paths": 50},
        {"paths": 10000},
        {"method": "magic"},
        {"seed": -1},
        {"window": 100},
    ],
)
def test_invalid_simulation_parameters_are_rejected(
    client: TestClient, auth_headers: dict[str, str], holdings: str, params: dict[str, Any]
) -> None:
    response = simulate(client, auth_headers, holdings, **params)
    assert response.status_code == 422 and response.json()["error"]["code"] == "validation_error"


def test_simulation_needs_positions_and_history(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    pid = create_portfolio(client, auth_headers)
    assert simulate(client, auth_headers, pid).json()["error"]["code"] == "empty_portfolio"
    trade(client, auth_headers, pid, "AAPL")
    short = simulate(client, auth_headers, pid, window=2520)
    assert short.status_code == 422 and short.json()["error"]["code"] == "insufficient_data"
