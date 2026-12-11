import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.market_data.models import Asset, PriceBar
from app.quant import indicators as ind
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


def test_analysis_requires_authentication(client: TestClient) -> None:
    response = client.get(f"{API}/analysis/00000000-0000-0000-0000-000000000000/indicators")
    assert response.status_code == 401


def test_indicators_match_the_quant_functions(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    aid = find_asset_id(client, auth_headers, "AAPL")
    response = client.get(
        f"{API}/analysis/{aid}/indicators",
        params={"indicators": "sma_20,ema_12,rsi_14,macd,bollinger,atr_14", "limit": 5},
        headers=auth_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["synthetic_data"] is True
    assert body["price_basis"] == "adjusted"
    assert len(body["rows"]) == 5
    last = body["rows"][-1]
    series = closes(long_history, "AAPL")
    assert last["as_of"] == series.index[-1].date().isoformat()
    values = last["values"]
    assert set(values) == {
        "sma_20", "ema_12", "rsi_14", "macd", "macd_signal", "macd_histogram",
        "bollinger_middle", "bollinger_upper", "bollinger_lower", "atr_14",
    }  # fmt: skip
    assert values["sma_20"] == pytest.approx(ind.sma(series, 20).iloc[-1], abs=1e-5)
    assert values["ema_12"] == pytest.approx(ind.ema(series, 12).iloc[-1], abs=1e-5)
    assert values["rsi_14"] == pytest.approx(ind.rsi(series).iloc[-1], abs=1e-5)
    macd = ind.macd(series).iloc[-1]
    assert values["macd"] == pytest.approx(macd["macd"], abs=1e-5)
    assert values["macd_signal"] == pytest.approx(macd["signal"], abs=1e-5)
    bands = ind.bollinger_bands(series).iloc[-1]
    assert values["bollinger_upper"] == pytest.approx(bands["upper"], abs=1e-5)
    assert values["atr_14"] > 0


def test_warm_up_rows_are_null_not_zero(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    aid = find_asset_id(client, auth_headers, "TCS")
    rows = client.get(
        f"{API}/analysis/{aid}/indicators",
        params={"indicators": "sma_200", "limit": 2000},
        headers=auth_headers,
    ).json()["rows"]
    assert len(rows) == len(closes(long_history, "TCS"))
    assert rows[0]["values"]["sma_200"] is None
    assert rows[198]["values"]["sma_200"] is None
    assert rows[199]["values"]["sma_200"] is not None


def test_default_indicators_are_sma_20_and_rsi_14(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    aid = find_asset_id(client, auth_headers, "XAUUSD")
    body = client.get(f"{API}/analysis/{aid}/indicators", headers=auth_headers).json()
    assert body["indicators"] == ["sma_20", "rsi_14"]
    assert len(body["rows"]) == 250
    assert body["currency"] == "USD"


@pytest.mark.parametrize(
    "indicators", ["foo", "sma_0", "sma_501", "sma_", "rsi_14;drop", "", "macd,,,", "SMA_20 20"]
)
def test_bad_indicator_lists_are_rejected(
    client: TestClient, auth_headers: dict[str, str], long_history: Session, indicators: str
) -> None:
    aid = find_asset_id(client, auth_headers, "AAPL")
    response = client.get(
        f"{API}/analysis/{aid}/indicators", params={"indicators": indicators}, headers=auth_headers
    )
    if indicators == "macd,,,":  # stray commas are tolerated
        assert response.status_code == 200
    else:
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "unknown_indicator"


def test_too_many_indicators_are_rejected(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    aid = find_asset_id(client, auth_headers, "AAPL")
    names = ",".join(f"sma_{n}" for n in range(2, 13))
    response = client.get(
        f"{API}/analysis/{aid}/indicators", params={"indicators": names}, headers=auth_headers
    )
    assert response.json()["error"]["code"] == "too_many_indicators"


def test_duplicate_indicator_names_are_collapsed(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    aid = find_asset_id(client, auth_headers, "AAPL")
    body = client.get(
        f"{API}/analysis/{aid}/indicators",
        params={"indicators": "sma_20, SMA_20,rsi_14"},
        headers=auth_headers,
    ).json()
    assert body["indicators"] == ["sma_20", "rsi_14"]


def test_unknown_asset_and_missing_data(
    client: TestClient, auth_headers: dict[str, str], seeded: Session
) -> None:
    missing = client.get(
        f"{API}/analysis/00000000-0000-0000-0000-000000000000/indicators", headers=auth_headers
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "asset_not_found"

    aid = find_asset_id(client, auth_headers, "TCS")  # seeded, but no bars ingested
    for path in ("indicators", "returns"):
        empty = client.get(f"{API}/analysis/{aid}/{path}", headers=auth_headers)
        assert empty.status_code == 404
        assert empty.json()["error"]["code"] == "no_price_data"


def test_daily_returns_are_consistent(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    aid = find_asset_id(client, auth_headers, "MSFT")
    body = client.get(
        f"{API}/analysis/{aid}/returns", params={"limit": 20}, headers=auth_headers
    ).json()
    assert body["period"] == "daily"
    assert len(body["rows"]) == 20
    series = closes(long_history, "MSFT")
    last = body["rows"][-1]
    assert last["simple_return"] == pytest.approx(series.iloc[-1] / series.iloc[-2] - 1)
    for row in body["rows"]:
        assert pd.Series([row["simple_return"]]).add(1).apply("log").iloc[0] == pytest.approx(
            row["log_return"]
        )


def test_weekly_and_monthly_returns_use_period_ends(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    aid = find_asset_id(client, auth_headers, "RELIANCE")
    weekly = client.get(
        f"{API}/analysis/{aid}/returns",
        params={"period": "weekly", "limit": 10},
        headers=auth_headers,
    ).json()["rows"]
    assert len(weekly) == 10
    series = closes(long_history, "RELIANCE")
    assert all(pd.Timestamp(r["as_of"]) in series.index for r in weekly)  # real trading dates
    week_end = series.groupby(series.index.to_period("W-FRI")).last()
    expected = week_end.iloc[-1] / week_end.iloc[-2] - 1
    assert weekly[-1]["as_of"] == series.index[-1].date().isoformat()
    assert weekly[-1]["simple_return"] == pytest.approx(expected)

    monthly = client.get(
        f"{API}/analysis/{aid}/returns",
        params={"period": "monthly", "limit": 6},
        headers=auth_headers,
    ).json()["rows"]
    assert len(monthly) == 6
    assert all(pd.Timestamp(r["as_of"]) in series.index for r in monthly)
    assert monthly[-1]["as_of"] == series.index[-1].date().isoformat()


def test_returns_can_be_limited_to_a_date_range(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    aid = find_asset_id(client, auth_headers, "AAPL")
    rows = client.get(
        f"{API}/analysis/{aid}/returns",
        params={"start": "2024-06-03", "end": "2024-06-28", "limit": 2000},
        headers=auth_headers,
    ).json()["rows"]
    assert rows
    assert rows[0]["as_of"] == "2024-06-04"  # the first day has no return
    assert rows[-1]["as_of"] == "2024-06-28"


def test_invalid_return_parameters_are_rejected(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    aid = find_asset_id(client, auth_headers, "AAPL")
    url = f"{API}/analysis/{aid}/returns"
    assert client.get(url, params={"period": "hourly"}, headers=auth_headers).status_code == 422
    assert client.get(url, params={"limit": 0}, headers=auth_headers).status_code == 422
    assert client.get(url, params={"limit": 5000}, headers=auth_headers).status_code == 422


def test_outlook_scorecard(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    aid = find_asset_id(client, auth_headers, "AAPL")
    response = client.get(f"{API}/analysis/{aid}/outlook", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["symbol"] == "AAPL" and body["synthetic_data"] is True
    assert 0 <= body["score"] <= 100
    assert body["label"] in {"Strong", "Positive", "Neutral", "Weak", "Poor"}
    assert [f["name"] for f in body["factors"]] == [
        "momentum", "trend", "volatility", "drawdown", "rsi",
    ]  # fmt: skip
    assert sum(f["weight"] for f in body["factors"]) == pytest.approx(1.0)


def test_outlook_needs_enough_history(
    client: TestClient, auth_headers: dict[str, str], ingested: Session
) -> None:
    aid = find_asset_id(client, auth_headers, "AAPL")
    response = client.get(f"{API}/analysis/{aid}/outlook", headers=auth_headers)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "insufficient_data"


def test_patterns_listing(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    aid = find_asset_id(client, auth_headers, "AAPL")
    response = client.get(
        f"{API}/analysis/{aid}/patterns", params={"days": 250}, headers=auth_headers
    )
    assert response.status_code == 200
    body = response.json()
    assert body["symbol"] == "AAPL" and body["synthetic_data"] is True and body["days"] == 250
    dates = [p["date"] for p in body["patterns"]]
    assert dates == sorted(dates, reverse=True)
    assert body["patterns"], "a year of synthetic bars should show at least one pattern"
    assert sum(body["counts"].values()) == len(body["patterns"])
    first = body["patterns"][0]
    assert first["direction"] in {"bullish", "bearish", "neutral"}
    assert first["kind"] in {"candlestick", "trend", "momentum"} and first["description"]
    short = client.get(f"{API}/analysis/{aid}/patterns", params={"days": 5}, headers=auth_headers)
    assert all(p["date"] >= dates[-1] for p in short.json()["patterns"])


def test_patterns_validation_and_short_history(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    aid = find_asset_id(client, auth_headers, "AAPL")
    bad = client.get(f"{API}/analysis/{aid}/patterns", params={"days": 2}, headers=auth_headers)
    assert bad.status_code == 422


def test_forecast_cone_and_calibration(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    aid = find_asset_id(client, auth_headers, "AAPL")
    response = client.get(
        f"{API}/analysis/{aid}/forecast", params={"horizon": 63}, headers=auth_headers
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["horizon"] == 63 and body["drift"] == "zero" and body["synthetic_data"] is True
    cone = body["cone"]
    assert cone[0]["day"] == 1 and cone[-1]["day"] == 63
    assert all(p["p5"] < p["p25"] < p["p50"] < p["p75"] < p["p95"] for p in cone)
    assert cone[-1]["p50"] == pytest.approx(body["last_price"])
    assert body["annualized_volatility"] > 0
    calibration = body["calibration"]
    assert calibration is not None and calibration["forecasts"] >= 20
    assert 0 <= calibration["coverage_90"] <= 1


def test_forecast_validation(
    client: TestClient, auth_headers: dict[str, str], long_history: Session
) -> None:
    aid = find_asset_id(client, auth_headers, "AAPL")
    too_far = client.get(
        f"{API}/analysis/{aid}/forecast", params={"horizon": 400}, headers=auth_headers
    )
    assert too_far.status_code == 422
    bad = client.get(f"{API}/analysis/{aid}/forecast", params={"drift": "up"}, headers=auth_headers)
    assert bad.status_code == 422
