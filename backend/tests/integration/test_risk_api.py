import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.market_data.models import Asset, FxRate, PriceBar
from app.quant import risk
from app.quant.returns import convert_prices, log_returns
from tests.helpers import API, find_asset_id


def closes(db: Session, symbol: str) -> pd.Series:
    rows = db.execute(
        select(PriceBar.trade_date, PriceBar.adjusted_close)
        .join(Asset, Asset.id == PriceBar.asset_id)
        .where(Asset.symbol == symbol)
        .order_by(PriceBar.trade_date)
    ).all()
    return pd.Series(
        [float(price) for _, price in rows], index=pd.to_datetime([day for day, _ in rows])
    )


def usdinr(db: Session) -> pd.Series:
    rows = db.execute(select(FxRate.rate_date, FxRate.rate).order_by(FxRate.rate_date)).all()
    return pd.Series([float(r) for _, r in rows], index=pd.to_datetime([d for d, _ in rows]))


def get_risk(client: TestClient, headers: dict[str, str], symbol: str, **params: object):  # type: ignore[no-untyped-def]
    aid = find_asset_id(client, headers, symbol)
    return client.get(f"{API}/risk/assets/{aid}", params=params, headers=headers)


def test_risk_requires_authentication(client: TestClient) -> None:
    response = client.get(f"{API}/risk/assets/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 401


def test_metrics_match_the_quant_functions(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    response = get_risk(client, auth_headers, "RELIANCE", risk_free_rate=0.05)
    assert response.status_code == 200
    body = response.json()
    expected = log_returns(closes(long_history, "RELIANCE")).tail(252)

    assert (body["symbol"], body["currency"], body["window"], body["observations"]) == (
        "RELIANCE", "INR", 252, 252,
    )  # fmt: skip
    assert body["start_date"] == expected.index[0].date().isoformat()
    assert body["end_date"] == expected.index[-1].date().isoformat()
    assert body["annualized_volatility"] == pytest.approx(risk.annualized_volatility(expected))
    assert body["annualized_return"] == pytest.approx(risk.annualized_return(expected))
    assert body["sharpe_ratio"] == pytest.approx(risk.sharpe_ratio(expected, 0.05))
    assert body["sortino_ratio"] == pytest.approx(risk.sortino_ratio(expected, 0.05))
    assert body["value_at_risk_1d"] == pytest.approx(risk.historical_var(expected, 0.95))
    assert body["expected_shortfall_1d"] == pytest.approx(risk.historical_cvar(expected, 0.95))
    assert body["max_drawdown"]["depth"] == pytest.approx(risk.max_drawdown(expected).depth)


def test_results_are_sane_and_labelled_synthetic(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    body = get_risk(client, auth_headers, "XAUUSD").json()
    assert body["synthetic_data"] is True
    assert any("synthetic" in note for note in body["notes"])
    assert 0 < body["annualized_volatility"] < 1
    assert 0 <= body["value_at_risk_1d"] <= body["expected_shortfall_1d"] < 1
    drawdown = body["max_drawdown"]
    assert 0 <= drawdown["depth"] < 1
    if drawdown["peak_date"] and drawdown["trough_date"]:
        assert drawdown["peak_date"] < drawdown["trough_date"]


def test_higher_confidence_means_a_larger_loss_estimate(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    low = get_risk(client, auth_headers, "TCS", confidence=0.90).json()
    high = get_risk(client, auth_headers, "TCS", confidence=0.99).json()
    assert high["value_at_risk_1d"] >= low["value_at_risk_1d"]
    assert high["expected_shortfall_1d"] >= low["expected_shortfall_1d"]


def test_a_higher_risk_free_rate_lowers_the_sharpe_ratio(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    zero = get_risk(client, auth_headers, "MSFT", risk_free_rate=0.0).json()
    high = get_risk(client, auth_headers, "MSFT", risk_free_rate=0.10).json()
    assert high["sharpe_ratio"] < zero["sharpe_ratio"]


def test_usd_asset_measured_in_inr_includes_currency_movement(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    body = get_risk(client, auth_headers, "AAPL", base_currency="INR").json()
    converted = log_returns(convert_prices(closes(long_history, "AAPL"), usdinr(long_history)))
    expected = converted.tail(252)
    assert body["currency"] == "INR"
    assert body["annualized_volatility"] == pytest.approx(risk.annualized_volatility(expected))
    assert body["value_at_risk_1d"] == pytest.approx(risk.historical_var(expected, 0.95))
    assert any("converted from USD to INR" in note for note in body["notes"])
    in_usd = get_risk(client, auth_headers, "AAPL").json()
    assert body["annualized_volatility"] != pytest.approx(in_usd["annualized_volatility"])


def test_inr_asset_measured_in_usd_uses_the_inverse_rate(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    body = get_risk(client, auth_headers, "RELIANCE", base_currency="USD").json()
    fx = 1.0 / usdinr(long_history)  # USD per INR, from the stored USDINR rates
    expected = log_returns(convert_prices(closes(long_history, "RELIANCE"), fx)).tail(252)
    assert body["currency"] == "USD"
    assert body["annualized_volatility"] == pytest.approx(risk.annualized_volatility(expected))


def test_base_currency_equal_to_the_asset_currency_changes_nothing(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    plain = get_risk(client, auth_headers, "TCS").json()
    same = get_risk(client, auth_headers, "TCS", base_currency="INR").json()
    assert same == plain


def test_missing_exchange_rates_are_reported(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    response = get_risk(client, auth_headers, "AAPL", base_currency="GBP")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "fx_rates_unavailable"


def test_short_history_is_reported_with_the_numbers(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    response = get_risk(client, auth_headers, "AAPL", window=2520)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "insufficient_data"
    assert error["details"]["required"] == 2520
    assert 250 < error["details"]["available"] < 2520


def test_a_few_days_of_data_is_not_enough(
    client: TestClient, auth_headers: dict[str, str], ingested: Session
) -> None:
    response = get_risk(client, auth_headers, "AAPL")  # `ingested` holds about 65 bars
    assert response.json()["error"]["code"] == "insufficient_data"


def test_unknown_asset_and_missing_data(
    client: TestClient, auth_headers: dict[str, str], seeded: Session
) -> None:
    missing = client.get(
        f"{API}/risk/assets/00000000-0000-0000-0000-000000000000", headers=auth_headers
    )
    assert missing.status_code == 404
    assert get_risk(client, auth_headers, "TCS").json()["error"]["code"] == "no_price_data"


@pytest.mark.parametrize(
    "params",
    [
        {"window": 100},
        {"window": 3000},
        {"confidence": 1.0},
        {"confidence": 0.5},
        {"risk_free_rate": -0.01},
        {"base_currency": "inr"},
        {"base_currency": "RUPEE"},
    ],
)
def test_invalid_parameters_are_rejected(
    client: TestClient,
    auth_headers: dict[str, str],
    long_history: Session,
    params: dict[str, object],
) -> None:
    response = get_risk(client, auth_headers, "AAPL", **params)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
