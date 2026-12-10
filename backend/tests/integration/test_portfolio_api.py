from typing import Any

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.market_data.models import Asset, FxRate, PriceBar
from app.modules.portfolio.models import Transaction
from app.quant import portfolio as pf
from app.quant import risk
from app.quant.returns import convert_prices, log_returns
from tests.helpers import API, TEST_PASSWORD, find_asset_id

SEED_DAY = "2024-01-02"


def create_portfolio(
    client: TestClient, headers: dict[str, str], name: str = "Core", base: str = "INR"
) -> str:
    response = client.post(
        f"{API}/portfolios", json={"name": name, "base_currency": base}, headers=headers
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def trade(
    client: TestClient,
    headers: dict[str, str],
    portfolio_id: str,
    symbol: str,
    side: str = "BUY",
    quantity: str = "10",
    price: str = "100",
    day: str = SEED_DAY,
    fees: str = "0",
) -> Any:
    return client.post(
        f"{API}/portfolios/{portfolio_id}/transactions",
        json={
            "asset_id": find_asset_id(client, headers, symbol),
            "side": side,
            "trade_date": day,
            "quantity": quantity,
            "price": price,
            "fees": fees,
        },
        headers=headers,
    )


def closes(db: Session, symbol: str, column: Any = PriceBar.adjusted_close) -> pd.Series:
    rows = db.execute(
        select(PriceBar.trade_date, column)
        .join(Asset, Asset.id == PriceBar.asset_id)
        .where(Asset.symbol == symbol)
        .order_by(PriceBar.trade_date)
    ).all()
    return pd.Series([float(v) for _, v in rows], index=pd.to_datetime([d for d, _ in rows]))


def usdinr(db: Session) -> pd.Series:
    rows = db.execute(select(FxRate.rate_date, FxRate.rate).order_by(FxRate.rate_date)).all()
    return pd.Series([float(r) for _, r in rows], index=pd.to_datetime([d for d, _ in rows]))


@pytest.fixture
def holdings(client: TestClient, auth_headers: dict[str, str], long_history: Session) -> str:
    """A portfolio in INR holding one Indian equity, one US equity and spot gold."""
    pid = create_portfolio(client, auth_headers)
    for symbol, quantity, price in [
        ("RELIANCE", "50", "2500"),
        ("AAPL", "10", "180"),
        ("XAUUSD", "2", "2000"),
    ]:
        assert (
            trade(client, auth_headers, pid, symbol, quantity=quantity, price=price).status_code
            == 201
        )
    return pid


# ----- portfolios ----------------------------------------------------------------------------


def test_portfolio_routes_require_authentication(client: TestClient) -> None:
    assert client.get(f"{API}/portfolios").status_code == 401
    assert client.post(f"{API}/portfolios", json={"name": "x"}).status_code == 401


def test_create_list_and_get(client: TestClient, auth_headers: dict[str, str]) -> None:
    pid = create_portfolio(client, auth_headers, "Retirement", "USD")
    listing = client.get(f"{API}/portfolios", headers=auth_headers).json()
    assert [(p["id"], p["name"], p["base_currency"]) for p in listing] == [
        (pid, "Retirement", "USD")
    ]
    assert (
        client.get(f"{API}/portfolios/{pid}", headers=auth_headers).json()["name"] == "Retirement"
    )


def test_default_base_currency_is_inr(client: TestClient, auth_headers: dict[str, str]) -> None:
    response = client.post(f"{API}/portfolios", json={"name": "Default"}, headers=auth_headers)
    assert response.json()["base_currency"] == "INR"


def test_duplicate_names_conflict_but_only_per_user(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    create_portfolio(client, auth_headers, "Core")
    again = client.post(f"{API}/portfolios", json={"name": "Core"}, headers=auth_headers)
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "portfolio_exists"


@pytest.mark.parametrize("payload", [{"name": ""}, {"name": "x", "base_currency": "inr"}, {}])
def test_invalid_portfolios_are_rejected(
    client: TestClient, auth_headers: dict[str, str], payload: dict[str, Any]
) -> None:
    assert client.post(f"{API}/portfolios", json=payload, headers=auth_headers).status_code == 422


def test_other_users_cannot_see_or_use_a_portfolio(
    client: TestClient, auth_headers: dict[str, str], seeded: Session
) -> None:
    pid = create_portfolio(client, auth_headers)
    client.post(
        f"{API}/auth/register", json={"email": "other@example.com", "password": TEST_PASSWORD}
    )
    login = client.post(
        f"{API}/auth/login", data={"username": "other@example.com", "password": TEST_PASSWORD}
    )
    other = {"Authorization": f"Bearer {login.json()['access_token']}"}

    assert client.get(f"{API}/portfolios", headers=other).json() == []
    for method, path in [
        ("get", f"/portfolios/{pid}"),
        ("get", f"/portfolios/{pid}/positions"),
        ("get", f"/portfolios/{pid}/transactions"),
        ("delete", f"/portfolios/{pid}"),
    ]:
        response = getattr(client, method)(f"{API}{path}", headers=other)
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "portfolio_not_found"
    assert trade(client, other, pid, "AAPL").status_code == 404
    # The same name is free for the other user.
    assert client.post(f"{API}/portfolios", json={"name": "Core"}, headers=other).status_code == 201


def test_deleting_a_portfolio_removes_its_transactions(
    client: TestClient, auth_headers: dict[str, str], seeded: Session
) -> None:
    pid = create_portfolio(client, auth_headers)
    assert trade(client, auth_headers, pid, "AAPL").status_code == 201
    assert client.delete(f"{API}/portfolios/{pid}", headers=auth_headers).status_code == 204
    assert client.get(f"{API}/portfolios/{pid}", headers=auth_headers).status_code == 404
    seeded.expire_all()
    assert seeded.scalar(select(func.count()).select_from(Transaction)) == 0


# ----- transactions --------------------------------------------------------------------------


def test_transactions_are_recorded_and_listed_in_order(
    client: TestClient, auth_headers: dict[str, str], seeded: Session
) -> None:
    pid = create_portfolio(client, auth_headers)
    later = trade(
        client, auth_headers, pid, "AAPL", quantity="1.5", price="190.25", day="2024-03-01"
    )
    assert later.status_code == 201
    assert isinstance(later.json()["quantity"], str)  # decimals travel as strings
    assert float(later.json()["quantity"]) == 1.5
    assert trade(client, auth_headers, pid, "AAPL", day="2024-02-01").status_code == 201
    listing = client.get(f"{API}/portfolios/{pid}/transactions", headers=auth_headers).json()
    assert [t["trade_date"] for t in listing] == ["2024-02-01", "2024-03-01"]


def test_unknown_assets_and_future_dates_are_rejected(
    client: TestClient, auth_headers: dict[str, str], seeded: Session
) -> None:
    pid = create_portfolio(client, auth_headers)
    unknown = client.post(
        f"{API}/portfolios/{pid}/transactions",
        json={
            "asset_id": "00000000-0000-0000-0000-000000000000",
            "side": "BUY", "trade_date": SEED_DAY, "quantity": "1", "price": "1",
        },
        headers=auth_headers,
    )  # fmt: skip
    assert unknown.status_code == 404
    assert unknown.json()["error"]["code"] == "asset_not_found"
    future = trade(client, auth_headers, pid, "AAPL", day="2999-01-01")
    assert future.status_code == 422
    assert future.json()["error"]["code"] == "future_trade_date"


@pytest.mark.parametrize(
    "overrides",
    [
        {"quantity": "0"},
        {"price": "-1"},
        {"fees": "-0.01"},
        {"side": "HOLD"},
        {"quantity": "1.123456789"},
    ],
)
def test_invalid_transaction_fields_are_rejected(
    client: TestClient, auth_headers: dict[str, str], seeded: Session, overrides: dict[str, str]
) -> None:
    pid = create_portfolio(client, auth_headers)
    kwargs: dict[str, Any] = {"quantity": "1", "price": "1", **overrides}
    assert trade(client, auth_headers, pid, "AAPL", **kwargs).status_code == 422


def test_overselling_is_rejected_and_nothing_is_stored(
    client: TestClient, auth_headers: dict[str, str], seeded: Session
) -> None:
    pid = create_portfolio(client, auth_headers)
    trade(client, auth_headers, pid, "AAPL", quantity="5")
    sale = trade(client, auth_headers, pid, "AAPL", side="SELL", quantity="6", day="2024-02-01")
    assert sale.status_code == 422
    error = sale.json()["error"]
    assert error["code"] == "insufficient_position"
    assert (float(error["details"]["held"]), float(error["details"]["selling"])) == (5, 6)
    assert len(client.get(f"{API}/portfolios/{pid}/transactions", headers=auth_headers).json()) == 1


def test_a_backdated_sale_cannot_overdraw_the_ledger(
    client: TestClient, auth_headers: dict[str, str], seeded: Session
) -> None:
    pid = create_portfolio(client, auth_headers)
    trade(client, auth_headers, pid, "AAPL", quantity="5", day="2024-01-02")
    assert (
        trade(
            client, auth_headers, pid, "AAPL", side="SELL", quantity="4", day="2024-02-01"
        ).status_code
        == 201
    )
    # A backdated sale is fine while the whole ledger still balances (4 + 1 of 5 held).
    assert (
        trade(
            client, auth_headers, pid, "AAPL", side="SELL", quantity="1", day="2024-01-15"
        ).status_code
        == 201
    )
    final = trade(client, auth_headers, pid, "AAPL", side="SELL", quantity="1", day="2024-01-20")
    assert final.status_code == 422  # 4 + 1 + 1 sold would exceed the 5 bought


# ----- positions and valuation ---------------------------------------------------------------


def test_positions_value_each_holding_in_the_base_currency(
    client: TestClient, auth_headers: dict[str, str], holdings: str, long_history: Session
) -> None:
    body = client.get(f"{API}/portfolios/{holdings}/positions", headers=auth_headers).json()
    assert body["base_currency"] == "INR"
    by_symbol = {p["symbol"]: p for p in body["positions"]}
    assert set(by_symbol) == {"RELIANCE", "AAPL", "XAUUSD"}

    last_close = closes(long_history, "AAPL", PriceBar.close)
    aapl = by_symbol["AAPL"]
    assert aapl["currency"] == "USD"
    assert aapl["last_price_date"] == last_close.index[-1].date().isoformat()
    assert aapl["market_value"] == pytest.approx(10 * last_close.iloc[-1])
    assert aapl["market_value_base"] == pytest.approx(
        aapl["market_value"] * usdinr(long_history).iloc[-1]
    )
    assert aapl["unrealized_pnl"] == pytest.approx(aapl["market_value"] - 1800)
    assert aapl["average_cost"].startswith("180") and aapl["cost_basis"].startswith("1800")
    assert aapl["synthetic_data"] is True

    reliance = by_symbol["RELIANCE"]
    assert reliance["market_value_base"] == pytest.approx(reliance["market_value"])  # already INR
    assert sum(p["weight"] for p in body["positions"]) == pytest.approx(1.0)
    assert body["total_market_value_base"] == pytest.approx(
        sum(p["market_value_base"] for p in body["positions"])
    )
    assert any("synthetic" in note for note in body["notes"])


def test_sales_move_p_and_l_into_realized(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    pid = create_portfolio(client, auth_headers, base="USD")
    trade(client, auth_headers, pid, "AAPL", quantity="10", price="100", fees="5")
    trade(
        client,
        auth_headers,
        pid,
        "AAPL",
        side="SELL",
        quantity="4",
        price="120",
        fees="1",
        day="2024-02-01",
    )
    position = client.get(f"{API}/portfolios/{pid}/positions", headers=auth_headers).json()[
        "positions"
    ][0]
    assert float(position["quantity"]) == 6
    assert float(position["realized_pnl"]) == pytest.approx(4 * 120 - 1 - 4 * 100.5)  # 77.0
    assert float(position["cost_basis"]) == pytest.approx(6 * 100.5)
    assert position["market_value_base"] == pytest.approx(
        position["market_value"]
    )  # USD asset, USD base


def test_closed_positions_disappear_from_the_summary(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    pid = create_portfolio(client, auth_headers)
    trade(client, auth_headers, pid, "TCS", quantity="3")
    trade(client, auth_headers, pid, "TCS", side="SELL", quantity="3", day="2024-02-01")
    body = client.get(f"{API}/portfolios/{pid}/positions", headers=auth_headers).json()
    assert body["positions"] == []
    assert body["total_market_value_base"] == 0


def test_holdings_without_prices_are_listed_but_not_valued(
    client: TestClient, auth_headers: dict[str, str], seeded: Session
) -> None:
    pid = create_portfolio(client, auth_headers)
    trade(client, auth_headers, pid, "TCS")
    body = client.get(f"{API}/portfolios/{pid}/positions", headers=auth_headers).json()
    position = body["positions"][0]
    assert position["market_value"] is None and position["weight"] is None
    assert any("no price data" in note for note in body["notes"])


def test_missing_exchange_rates_are_reported(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    pid = create_portfolio(client, auth_headers, base="GBP")
    trade(client, auth_headers, pid, "AAPL")
    response = client.get(f"{API}/portfolios/{pid}/positions", headers=auth_headers)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "fx_rates_unavailable"


# ----- portfolio risk ------------------------------------------------------------------------


def test_single_holding_risk_matches_the_asset_risk_endpoint(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    pid = create_portfolio(client, auth_headers)
    trade(client, auth_headers, pid, "RELIANCE", quantity="10", price="2500")
    portfolio = client.get(f"{API}/portfolios/{pid}/risk", headers=auth_headers).json()
    asset_id = find_asset_id(client, auth_headers, "RELIANCE")
    asset = client.get(f"{API}/risk/assets/{asset_id}", headers=auth_headers).json()
    for key in (
        "annualized_volatility",
        "annualized_return",
        "value_at_risk_1d",
        "expected_shortfall_1d",
    ):
        assert portfolio[key] == pytest.approx(asset[key])
    assert portfolio["contributions"][0]["risk_share"] == pytest.approx(1.0)


def test_multi_asset_risk_matches_the_quant_functions(
    client: TestClient, auth_headers: dict[str, str], holdings: str, long_history: Session
) -> None:
    body = client.get(f"{API}/portfolios/{holdings}/risk", headers=auth_headers).json()
    summary = client.get(f"{API}/portfolios/{holdings}/positions", headers=auth_headers).json()
    weights = pd.Series({p["symbol"]: p["weight"] for p in summary["positions"]})

    fx = usdinr(long_history)
    prices = pd.concat(
        {
            "RELIANCE": closes(long_history, "RELIANCE"),
            "AAPL": convert_prices(closes(long_history, "AAPL"), fx),
            "XAUUSD": convert_prices(closes(long_history, "XAUUSD"), fx),
        },
        axis=1,
        join="inner",
    )
    returns = pd.concat({c: log_returns(prices[c]) for c in prices.columns}, axis=1).tail(252)
    series = pf.portfolio_log_returns(returns, weights)

    assert body["currency"] == "INR" and body["observations"] == 252
    assert body["annualized_volatility"] == pytest.approx(risk.annualized_volatility(series))
    assert body["value_at_risk_1d"] == pytest.approx(risk.historical_var(series, 0.95))
    assert body["max_drawdown"]["depth"] == pytest.approx(risk.max_drawdown(series).depth)
    assert sum(c["risk_share"] for c in body["contributions"]) == pytest.approx(1.0)
    assert {c["symbol"] for c in body["contributions"]} == set(weights.index)
    assert body["correlations"]["AAPL"]["AAPL"] == pytest.approx(1.0)
    assert body["correlations"]["AAPL"]["RELIANCE"] == pytest.approx(
        body["correlations"]["RELIANCE"]["AAPL"]
    )
    assert body["synthetic_data"] is True


def test_diversifying_does_not_increase_volatility_beyond_the_riskiest_holding(
    client: TestClient, auth_headers: dict[str, str], holdings: str
) -> None:
    body = client.get(f"{API}/portfolios/{holdings}/risk", headers=auth_headers).json()
    solo = []
    for symbol in ("RELIANCE", "AAPL", "XAUUSD"):
        pid = create_portfolio(client, auth_headers, f"solo-{symbol}")
        trade(client, auth_headers, pid, symbol, quantity="1", price="1")
        solo.append(client.get(f"{API}/portfolios/{pid}/risk", headers=auth_headers).json())
    assert body["annualized_volatility"] <= max(s["annualized_volatility"] for s in solo) + 1e-9


def test_risk_needs_open_positions_and_enough_history(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    pid = create_portfolio(client, auth_headers)
    empty = client.get(f"{API}/portfolios/{pid}/risk", headers=auth_headers)
    assert empty.status_code == 422 and empty.json()["error"]["code"] == "empty_portfolio"
    trade(client, auth_headers, pid, "AAPL")
    short = client.get(
        f"{API}/portfolios/{pid}/risk", params={"window": 2520}, headers=auth_headers
    )
    assert short.status_code == 422
    assert short.json()["error"]["code"] == "insufficient_data"
    assert short.json()["error"]["details"]["required"] == 2520


def test_risk_with_unpriced_holdings_is_reported(
    client: TestClient, auth_headers: dict[str, str], seeded: Session
) -> None:
    pid = create_portfolio(client, auth_headers)
    trade(client, auth_headers, pid, "TCS")
    response = client.get(f"{API}/portfolios/{pid}/risk", headers=auth_headers)
    assert response.status_code == 422 and response.json()["error"]["code"] == "no_price_data"


@pytest.mark.parametrize("params", [{"window": 100}, {"confidence": 1.0}, {"risk_free_rate": -1}])
def test_risk_parameters_are_validated(
    client: TestClient, auth_headers: dict[str, str], holdings: str, params: dict[str, Any]
) -> None:
    response = client.get(f"{API}/portfolios/{holdings}/risk", params=params, headers=auth_headers)
    assert response.status_code == 422


# ----- optimization --------------------------------------------------------------------------


@pytest.mark.parametrize("objective", ["min_variance", "max_sharpe", "risk_parity"])
def test_optimization_returns_a_valid_allocation(
    client: TestClient, auth_headers: dict[str, str], holdings: str, objective: str
) -> None:
    response = client.get(
        f"{API}/portfolios/{holdings}/optimization",
        params={"objective": objective, "max_weight": 0.6},
        headers=auth_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    targets = [a["target_weight"] for a in body["allocations"]]
    assert sum(targets) == pytest.approx(1.0)
    assert all(0 <= t <= 0.6 + 1e-9 for t in targets)
    assert sum(a["current_weight"] for a in body["allocations"]) == pytest.approx(1.0)
    assert body["objective"] == objective and body["observations"] == 252
    assert body["synthetic_data"] is True
    assert any("in-sample" in note for note in body["notes"])


def test_min_variance_target_is_no_riskier_than_the_current_mix(
    client: TestClient, auth_headers: dict[str, str], holdings: str
) -> None:
    body = client.get(
        f"{API}/portfolios/{holdings}/optimization",
        params={"objective": "min_variance"},
        headers=auth_headers,
    ).json()
    assert (
        body["target"]["annualized_volatility"] <= body["current"]["annualized_volatility"] + 1e-6
    )


def test_max_sharpe_target_is_no_worse_than_the_current_mix(
    client: TestClient, auth_headers: dict[str, str], holdings: str
) -> None:
    body = client.get(
        f"{API}/portfolios/{holdings}/optimization",
        params={"objective": "max_sharpe"},
        headers=auth_headers,
    ).json()
    assert body["target"]["sharpe_ratio"] >= body["current"]["sharpe_ratio"] - 1e-6


def test_optimization_does_not_change_the_portfolio(
    client: TestClient, auth_headers: dict[str, str], holdings: str
) -> None:
    before = client.get(f"{API}/portfolios/{holdings}/transactions", headers=auth_headers).json()
    client.get(f"{API}/portfolios/{holdings}/optimization", headers=auth_headers)
    assert (
        client.get(f"{API}/portfolios/{holdings}/transactions", headers=auth_headers).json()
        == before
    )


def test_a_weight_cap_that_cannot_be_met_is_reported(
    client: TestClient, auth_headers: dict[str, str], holdings: str
) -> None:
    response = client.get(
        f"{API}/portfolios/{holdings}/optimization",
        params={"max_weight": 0.2},
        headers=auth_headers,
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "optimization_failed"


def test_optimization_needs_two_holdings(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    pid = create_portfolio(client, auth_headers)
    trade(client, auth_headers, pid, "AAPL")
    response = client.get(f"{API}/portfolios/{pid}/optimization", headers=auth_headers)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "not_enough_assets"


def test_unknown_objective_is_rejected(
    client: TestClient, auth_headers: dict[str, str], holdings: str
) -> None:
    response = client.get(
        f"{API}/portfolios/{holdings}/optimization",
        params={"objective": "yolo"},
        headers=auth_headers,
    )
    assert response.status_code == 422


# ----- base-currency cost basis ---------------------------------------------------------------


def test_cost_basis_in_base_currency_uses_the_trade_date_rate(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    pid = create_portfolio(client, auth_headers)  # INR base
    trade(client, auth_headers, pid, "AAPL", quantity="10", price="180", day="2024-06-03")
    position = client.get(f"{API}/portfolios/{pid}/positions", headers=auth_headers).json()[
        "positions"
    ][0]
    rates = usdinr(long_history)
    rate_then = rates.asof(pd.Timestamp("2024-06-03"))
    assert position["cost_basis_base"] == pytest.approx(1800 * rate_then)
    assert position["unrealized_pnl_base"] == pytest.approx(
        position["market_value_base"] - 1800 * rate_then
    )
    # Not the same as converting the asset-currency P&L at today's rate.
    assert position["unrealized_pnl_base"] != pytest.approx(
        position["unrealized_pnl"] * rates.iloc[-1]
    )


def test_a_sale_realizes_currency_movement_in_the_base_currency(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    pid = create_portfolio(client, auth_headers)
    trade(client, auth_headers, pid, "AAPL", quantity="10", price="180", day="2024-03-04")
    trade(
        client, auth_headers, pid, "AAPL", side="SELL", quantity="10", price="180", day="2024-09-02"
    )
    body = client.get(f"{API}/portfolios/{pid}/positions", headers=auth_headers).json()
    rates = usdinr(long_history)
    expected = 1800 * (
        rates.asof(pd.Timestamp("2024-09-02")) - rates.asof(pd.Timestamp("2024-03-04"))
    )
    assert body["positions"] == []  # closed, but the gain still counts in the totals
    assert body["total_realized_pnl_base"] == pytest.approx(expected)
    assert expected != 0


def test_weekend_trades_use_the_previous_available_rate(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    pid = create_portfolio(client, auth_headers)
    trade(
        client, auth_headers, pid, "AAPL", quantity="1", price="100", day="2024-06-09"
    )  # a Sunday
    position = client.get(f"{API}/portfolios/{pid}/positions", headers=auth_headers).json()[
        "positions"
    ][0]
    assert position["cost_basis_base"] == pytest.approx(
        100 * usdinr(long_history).asof(pd.Timestamp("2024-06-07"))
    )


def test_trades_before_the_first_rate_fall_back_and_say_so(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    pid = create_portfolio(client, auth_headers)
    trade(client, auth_headers, pid, "AAPL", quantity="1", price="100", day="2021-06-01")
    body = client.get(f"{API}/portfolios/{pid}/positions", headers=auth_headers).json()
    assert body["positions"][0]["cost_basis_base"] == pytest.approx(
        100 * usdinr(long_history).iloc[0]
    )
    assert any("before the first stored exchange rate" in n for n in body["notes"])


def test_assets_in_the_base_currency_have_identical_native_and_base_pnl(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    pid = create_portfolio(client, auth_headers)
    trade(client, auth_headers, pid, "RELIANCE", quantity="5", price="2500", day="2024-03-04")
    body = client.get(f"{API}/portfolios/{pid}/positions", headers=auth_headers).json()
    position = body["positions"][0]
    assert position["unrealized_pnl_base"] == pytest.approx(position["unrealized_pnl"])
    assert position["cost_basis_base"] == pytest.approx(float(position["cost_basis"]))
    assert body["total_unrealized_pnl_base"] == pytest.approx(position["unrealized_pnl_base"])
    assert not any("before the first" in n for n in body["notes"])
