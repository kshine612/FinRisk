import pytest
from fastapi.testclient import TestClient

from tests.helpers import API

URL = f"{API}/advisor/recommendation"


def test_requires_authentication(client: TestClient) -> None:
    assert client.get(URL, params={"amount": 1000}).status_code == 401


def test_rejects_bad_parameters(client: TestClient, auth_headers: dict[str, str]) -> None:
    for params in (
        {"amount": 0},
        {"amount": -5},
        {"amount": 1000, "risk": "reckless"},
        {"amount": 1000, "horizon_years": 0},
        {"amount": 1000, "currency": "rupees"},
    ):
        assert client.get(URL, params=params, headers=auth_headers).status_code == 422


def test_needs_price_history(
    client: TestClient, auth_headers: dict[str, str], seeded: object
) -> None:
    response = client.get(URL, params={"amount": 100000}, headers=auth_headers)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "not_enough_market_data"


def test_recommendation_splits_the_amount(
    client: TestClient, auth_headers: dict[str, str], long_history: object
) -> None:
    amount = 250_000
    response = client.get(
        URL,
        params={"amount": amount, "horizon_years": 2, "risk": "balanced", "paths": 500},
        headers=auth_headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["synthetic_data"] is True and body["currency"] == "INR"
    assert [p["risk"] for p in body["profiles"]] == ["conservative", "balanced", "aggressive"]
    assert body["recommended"]["risk"] == "balanced"

    for profile in body["profiles"]:
        allocations = profile["allocations"]
        assert sum(a["weight"] for a in allocations) == pytest.approx(1.0)
        assert sum(a["amount"] for a in allocations) == pytest.approx(amount)
        for a in allocations:
            assert a["units"] * a["price"] == pytest.approx(a["amount"])
            assert 0 <= a["outlook_score"] <= 100
        # Largest holding first, and nothing dominates beyond the profile's cap (plus the tilt).
        assert [a["weight"] for a in allocations] == sorted(
            (a["weight"] for a in allocations), reverse=True
        )
        assert len(allocations) >= 3

        projection = profile["projection"]
        value = projection["terminal_value"]
        assert value["p5"] <= value["p25"] <= value["p50"] <= value["p75"] <= value["p95"]
        assert projection["horizon_days"] == 2 * 252
        assert 0 <= projection["probability_of_loss"] <= 1
        assert projection["bands"][0]["p50"] == pytest.approx(amount)
        assert projection["bands"][-1]["day"] == projection["horizon_days"]

    ranking = body["ranking"]
    assert [r["rank"] for r in ranking] == list(range(1, len(ranking) + 1))
    assert [r["rank_score"] for r in ranking] == sorted(
        (r["rank_score"] for r in ranking), reverse=True
    )


def test_profiles_differ_and_currency_converts(
    client: TestClient, auth_headers: dict[str, str], long_history: object
) -> None:
    inr = client.get(URL, params={"amount": 100000, "paths": 300}, headers=auth_headers).json()
    usd = client.get(
        URL, params={"amount": 1200, "currency": "USD", "paths": 300}, headers=auth_headers
    ).json()
    assert usd["currency"] == "USD"
    weights = {
        p["risk"]: tuple(round(a["weight"], 3) for a in p["allocations"]) for p in inr["profiles"]
    }
    assert len(set(weights.values())) > 1  # the three profiles are not all the same mix
    # The same asset costs far fewer dollars than rupees per unit.
    price_inr = {a["symbol"]: a["price"] for a in inr["recommended"]["allocations"]}
    price_usd = {a["symbol"]: a["price"] for a in usd["recommended"]["allocations"]}
    shared = set(price_inr) & set(price_usd)
    assert shared and all(price_usd[s] < price_inr[s] for s in shared)


def test_same_seed_repeats(
    client: TestClient, auth_headers: dict[str, str], long_history: object
) -> None:
    params = {"amount": 50000, "paths": 300, "seed": 7}
    first = client.get(URL, params=params, headers=auth_headers).json()
    second = client.get(URL, params=params, headers=auth_headers).json()
    assert first["recommended"] == second["recommended"]


ASSESS = f"{API}/advisor/assessment"


def asset_ids(client: TestClient, headers: dict[str, str]) -> dict[str, str]:
    return {a["symbol"]: a["id"] for a in client.get(f"{API}/assets", headers=headers).json()}


def assess(client: TestClient, headers: dict[str, str], symbols: list[str], **params: object):  # type: ignore[no-untyped-def]
    ids = asset_ids(client, headers)
    query = [("asset_ids", ids[s]) for s in symbols] + [(k, str(v)) for k, v in params.items()]
    return client.get(ASSESS, params=query, headers=headers)


def test_assessment_requires_authentication_and_assets(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    assert client.get(ASSESS, params={"capital": 1000}).status_code == 401
    assert client.get(ASSESS, params={"capital": 1000}, headers=auth_headers).status_code == 422
    unknown = "00000000-0000-0000-0000-000000000000"
    response = client.get(
        ASSESS, params={"capital": 1000, "asset_ids": unknown}, headers=auth_headers
    )
    assert response.status_code in (404, 422)


def test_assessment_sizes_the_investment_within_the_loss_tolerance(
    client: TestClient, auth_headers: dict[str, str], long_history: object
) -> None:
    capital = 500_000
    response = assess(
        client, auth_headers, ["AAPL", "TCS", "XAUUSD"], capital=capital, paths=500, risk="balanced"
    )
    assert response.status_code == 200
    body = response.json()
    assert body["verdict"] in ("viable", "mixed", "avoid")
    assert body["invest_amount"] + body["keep_amount"] == pytest.approx(capital)
    assert 0 <= body["invested_share"] <= 1
    assert body["worst_case_loss_total"] <= body["max_loss_accepted"] + 1e-9
    assert {a["symbol"] for a in body["assets"]} == {"AAPL", "TCS", "XAUUSD"}
    for a in body["assets"]:
        assert a["verdict"] in ("viable", "mixed", "avoid") and a["reasons"]
        assert (a["weight"] == 0) == (a["verdict"] == "avoid")
    assert sum(a["amount"] for a in body["assets"]) == pytest.approx(body["invest_amount"])
    if body["invest_amount"] > 0:
        assert sum(a["weight"] for a in body["assets"]) == pytest.approx(1.0)
        assert body["projection"]["bands"][0]["p50"] == pytest.approx(body["invest_amount"])
    else:
        assert body["projection"] is None and body["verdict"] == "avoid"


def test_assessing_each_asset_alone_is_consistent(
    client: TestClient, auth_headers: dict[str, str], long_history: object
) -> None:
    for symbol in asset_ids(client, auth_headers):
        body = assess(client, auth_headers, [symbol], capital=100000, paths=300).json()
        (only,) = body["assets"]
        assert only["symbol"] == symbol
        if only["verdict"] == "avoid":
            # Nothing is put into an asset that does not look viable; the money stays in cash.
            assert body["verdict"] == "avoid" and body["invest_amount"] == 0
            assert body["keep_amount"] == pytest.approx(100000) and body["projection"] is None
        else:
            assert only["weight"] == pytest.approx(1.0) and body["invest_amount"] > 0
            assert only["amount"] == pytest.approx(body["invest_amount"])


def test_a_more_cautious_style_invests_no_more_than_a_bolder_one(
    client: TestClient, auth_headers: dict[str, str], long_history: object
) -> None:
    symbols = ["AAPL", "MSFT", "TCS"]
    cautious = assess(
        client,
        auth_headers,
        symbols,
        capital=100000,
        paths=300,
        risk="conservative",
        horizon_years=5,
    ).json()
    bold = assess(
        client, auth_headers, symbols, capital=100000, paths=300, risk="aggressive", horizon_years=5
    ).json()
    assert cautious["invest_amount"] <= bold["invest_amount"] + 1e-6
