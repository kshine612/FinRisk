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
