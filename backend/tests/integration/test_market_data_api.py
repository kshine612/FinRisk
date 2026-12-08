import uuid
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from tenacity.wait import wait_none

from app.database.seed import ASSET_SEEDS
from app.modules.market_data.models import Asset
from app.modules.market_data.services.ingestion import IngestionService
from tests.helpers import API, FakeProvider, make_bar

START, END = date(2024, 1, 1), date(2024, 3, 29)
EXPECTED_BARS = sum(
    1
    for n in range((END - START).days + 1)
    if date.fromordinal(START.toordinal() + n).weekday() < 5
)  # noqa: E501


def asset_id(client: TestClient, headers: dict[str, str], symbol: str) -> str:
    assets = client.get(f"{API}/assets", headers=headers).json()
    return next(a["id"] for a in assets if a["symbol"] == symbol)


def test_market_data_requires_authentication(client: TestClient) -> None:
    for path in ("/assets", f"/assets/{uuid.uuid4()}", f"/assets/{uuid.uuid4()}/prices"):
        response = client.get(f"{API}{path}")
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "not_authenticated"


def test_assets_cover_indian_and_us_equities_and_both_gold_types(
    client: TestClient, auth_headers: dict[str, str], seeded: Session
) -> None:
    assets = client.get(f"{API}/assets", headers=auth_headers).json()
    assert len(assets) == len(ASSET_SEEDS)
    by_symbol = {a["symbol"]: a for a in assets}
    assert (by_symbol["RELIANCE"]["exchange"], by_symbol["RELIANCE"]["currency"]) == ("NSE", "INR")
    assert (by_symbol["AAPL"]["exchange"], by_symbol["AAPL"]["currency"]) == ("NASDAQ", "USD")
    assert by_symbol["XAUUSD"]["price_unit"] == "TROY_OUNCE"
    assert by_symbol["GOLDBEES"]["instrument_type"] == "ETF"


def test_assets_can_be_filtered(
    client: TestClient, auth_headers: dict[str, str], seeded: Session
) -> None:
    gold = client.get(f"{API}/assets", params={"asset_class": "GOLD"}, headers=auth_headers)
    assert {a["symbol"] for a in gold.json()} == {"GOLDBEES", "XAUUSD"}
    us = client.get(f"{API}/assets", params={"country": "US"}, headers=auth_headers)
    assert {a["symbol"] for a in us.json()} == {"AAPL", "MSFT"}


def test_inactive_assets_are_hidden(
    client: TestClient, auth_headers: dict[str, str], seeded: Session
) -> None:
    seeded.scalars(select(Asset).where(Asset.symbol == "TCS")).one().is_active = False
    seeded.commit()
    symbols = {a["symbol"] for a in client.get(f"{API}/assets", headers=auth_headers).json()}
    assert "TCS" not in symbols


def test_get_asset_and_not_found(
    client: TestClient, auth_headers: dict[str, str], seeded: Session
) -> None:
    found = client.get(
        f"{API}/assets/{asset_id(client, auth_headers, 'TCS')}", headers=auth_headers
    )
    assert found.status_code == 200
    assert found.json()["symbol"] == "TCS"

    missing = client.get(f"{API}/assets/{uuid.uuid4()}", headers=auth_headers)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "asset_not_found"

    assert client.get(f"{API}/assets/not-a-uuid", headers=auth_headers).status_code == 422


def test_prices_are_returned_in_date_order_as_decimal_strings(
    client: TestClient, auth_headers: dict[str, str], ingested: Session
) -> None:
    aid = asset_id(client, auth_headers, "RELIANCE")
    body = client.get(f"{API}/assets/{aid}/prices", headers=auth_headers).json()
    items = body["items"]
    assert len(items) == EXPECTED_BARS
    assert body["next_cursor"] is None
    dates = [item["trade_date"] for item in items]
    assert dates == sorted(dates)
    assert isinstance(items[0]["close"], str)
    assert Decimal(items[0]["high"]) >= Decimal(items[0]["low"])


def test_pagination_walks_the_whole_series_without_gaps_or_repeats(
    client: TestClient, auth_headers: dict[str, str], ingested: Session
) -> None:
    aid = asset_id(client, auth_headers, "AAPL")
    seen: list[str] = []
    cursor: str | None = None
    pages = 0
    while True:
        params: dict[str, str | int] = {"limit": 10}
        if cursor:
            params["cursor"] = cursor
        page = client.get(f"{API}/assets/{aid}/prices", params=params, headers=auth_headers).json()
        seen += [item["trade_date"] for item in page["items"]]
        pages += 1
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert len(seen) == EXPECTED_BARS
    assert len(set(seen)) == EXPECTED_BARS
    assert seen == sorted(seen)
    assert pages == -(-EXPECTED_BARS // 10)


def test_prices_can_be_limited_to_a_date_range(
    client: TestClient, auth_headers: dict[str, str], ingested: Session
) -> None:
    aid = asset_id(client, auth_headers, "MSFT")
    params = {"start": "2024-02-01", "end": "2024-02-29"}
    items = client.get(f"{API}/assets/{aid}/prices", params=params, headers=auth_headers).json()[
        "items"
    ]
    assert items
    assert all("2024-02-01" <= item["trade_date"] <= "2024-02-29" for item in items)


def test_spot_gold_has_no_volume(
    client: TestClient, auth_headers: dict[str, str], ingested: Session
) -> None:
    aid = asset_id(client, auth_headers, "XAUUSD")
    items = client.get(f"{API}/assets/{aid}/prices", headers=auth_headers).json()["items"]
    assert all(item["volume"] is None for item in items)


def test_adjusted_prices_are_on_the_adjusted_close_basis(
    client: TestClient, auth_headers: dict[str, str], seeded: Session
) -> None:
    bar = make_bar(
        date(2024, 1, 2),
        "100",
        adjusted_close=Decimal("50"),
        high=Decimal("110"),
        low=Decimal("90"),
    )  # noqa: E501
    reliance = seeded.scalars(select(Asset).where(Asset.symbol == "RELIANCE")).one()
    IngestionService(seeded, {"demo": FakeProvider([bar])}, retry_wait=wait_none()).ingest_asset(
        reliance, START, END
    )
    url = f"{API}/assets/{reliance.id}/prices"
    raw = client.get(url, headers=auth_headers).json()["items"][0]
    adjusted = client.get(url, params={"adjusted": True}, headers=auth_headers).json()["items"][0]
    assert float(raw["close"]) == pytest.approx(100)
    assert float(adjusted["close"]) == pytest.approx(50)
    assert float(adjusted["open"]) == pytest.approx(50)
    assert float(adjusted["high"]) == pytest.approx(55)
    assert float(adjusted["low"]) == pytest.approx(45)


def test_latest_returns_the_most_recent_bar(
    client: TestClient, auth_headers: dict[str, str], ingested: Session
) -> None:
    aid = asset_id(client, auth_headers, "TCS")
    latest = client.get(f"{API}/assets/{aid}/latest", headers=auth_headers).json()
    last = client.get(f"{API}/assets/{aid}/prices", headers=auth_headers).json()["items"][-1]
    assert latest["trade_date"] == last["trade_date"] == "2024-03-29"


def test_latest_without_data_is_a_404(
    client: TestClient, auth_headers: dict[str, str], seeded: Session
) -> None:
    aid = asset_id(client, auth_headers, "TCS")
    response = client.get(f"{API}/assets/{aid}/latest", headers=auth_headers)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "no_price_data"


def test_invalid_price_queries_are_rejected(
    client: TestClient, auth_headers: dict[str, str], seeded: Session
) -> None:
    url = f"{API}/assets/{asset_id(client, auth_headers, 'TCS')}/prices"
    reversed_range = client.get(
        url, params={"start": "2024-03-01", "end": "2024-01-01"}, headers=auth_headers
    )
    assert reversed_range.status_code == 400
    assert reversed_range.json()["error"]["code"] == "invalid_range"

    bad_cursor = client.get(url, params={"cursor": "yesterday"}, headers=auth_headers)
    assert bad_cursor.json()["error"]["code"] == "invalid_cursor"

    assert client.get(url, params={"limit": 0}, headers=auth_headers).status_code == 422
    assert client.get(url, params={"limit": 5000}, headers=auth_headers).status_code == 422
    assert client.get(url, params={"interval": "1h"}, headers=auth_headers).status_code == 422
