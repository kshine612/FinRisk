from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest

from app.modules.portfolio.positions import Entry, InsufficientPositionError, compute_positions

A, B = uuid4(), uuid4()


def entry(side: str, day: int, qty: str, price: str, fees: str = "0", asset=A) -> Entry:  # type: ignore[no-untyped-def]
    return Entry(asset, side, date(2024, 1, day), Decimal(qty), Decimal(price), Decimal(fees))


def test_average_cost_includes_fees() -> None:
    positions = compute_positions([entry("BUY", 1, "10", "100", "5"), entry("BUY", 2, "10", "120")])
    position = positions[A]
    assert position.quantity == 20
    assert position.cost_basis == Decimal("2205")  # 1005 + 1200
    assert position.average_cost == Decimal("110.25")


def test_sale_realizes_gain_against_average_cost() -> None:
    positions = compute_positions(
        [
            entry("BUY", 1, "10", "100"),
            entry("BUY", 2, "10", "120"),
            entry("SELL", 3, "5", "130", "2"),
        ]
    )
    position = positions[A]
    assert position.quantity == 15
    assert position.realized_pnl == Decimal("98")  # 5 * 130 - 2 - 5 * 110
    assert position.cost_basis == Decimal("1650")
    assert position.average_cost == Decimal("110")  # a sale does not change the average cost


def test_selling_everything_resets_the_position() -> None:
    position = compute_positions([entry("BUY", 1, "3", "10"), entry("SELL", 2, "3", "12")])[A]
    assert (position.quantity, position.cost_basis, position.realized_pnl) == (0, 0, Decimal("6"))
    assert position.average_cost is None


def test_selling_more_than_held_is_rejected() -> None:
    with pytest.raises(InsufficientPositionError) as caught:
        compute_positions([entry("BUY", 1, "5", "10"), entry("SELL", 2, "6", "10")])
    assert caught.value.held == 5
    assert caught.value.selling == 6


def test_a_sale_dated_before_the_purchase_is_rejected() -> None:
    with pytest.raises(InsufficientPositionError):
        compute_positions([entry("SELL", 1, "1", "10"), entry("BUY", 2, "1", "10")])


def test_same_day_buy_then_sell_is_allowed_whatever_the_input_order() -> None:
    position = compute_positions([entry("SELL", 1, "2", "11"), entry("BUY", 1, "2", "10")])[A]
    assert position.quantity == 0
    assert position.realized_pnl == Decimal("2")


def test_assets_are_tracked_separately() -> None:
    positions = compute_positions([entry("BUY", 1, "1", "10"), entry("BUY", 1, "2", "5", asset=B)])
    assert positions[A].quantity == 1
    assert positions[B].cost_basis == Decimal("10")


def test_fractional_units_stay_exact() -> None:
    position = compute_positions([entry("BUY", 1, "0.1", "3"), entry("BUY", 2, "0.2", "3")])[A]
    assert position.quantity == Decimal("0.3")
    assert position.cost_basis == Decimal("0.9")


def fx_entry(side: str, day: int, qty: str, price: str, rate: str) -> Entry:
    return Entry(
        A, side, date(2024, 1, day), Decimal(qty), Decimal(price), Decimal("0"), Decimal(rate)
    )


def test_base_cost_uses_the_rate_of_each_purchase_day() -> None:
    position = compute_positions(
        [fx_entry("BUY", 1, "10", "100", "80"), fx_entry("BUY", 2, "10", "100", "90")]
    )[A]
    assert position.cost_basis == 2000  # asset currency, unaffected by the rate
    assert position.cost_basis_base == 170000  # 1000 * 80 + 1000 * 90


def test_a_sale_realizes_the_currency_move_as_well_as_the_price_move() -> None:
    position = compute_positions(
        [
            fx_entry("BUY", 1, "10", "100", "80"),
            fx_entry("BUY", 2, "10", "100", "90"),
            fx_entry("SELL", 3, "10", "120", "100"),
        ]
    )[A]
    assert position.realized_pnl == 200  # 1200 - 1000, in the asset's currency
    assert position.realized_pnl_base == 35000  # 120000 proceeds - 85000 released cost
    assert position.cost_basis_base == 85000 and position.quantity == 10


def test_an_unchanged_price_can_still_show_a_base_currency_gain() -> None:
    position = compute_positions(
        [fx_entry("BUY", 1, "1", "100", "80"), fx_entry("SELL", 2, "1", "100", "85")]
    )[A]
    assert position.realized_pnl == 0
    assert position.realized_pnl_base == 500


def test_without_rates_base_equals_asset_currency() -> None:
    position = compute_positions(
        [entry("BUY", 1, "10", "100", "5"), entry("SELL", 2, "4", "120", "1")]
    )[A]
    assert position.cost_basis_base == position.cost_basis
    assert position.realized_pnl_base == position.realized_pnl


def test_closing_a_position_clears_base_cost() -> None:
    position = compute_positions(
        [fx_entry("BUY", 1, "2", "10", "80"), fx_entry("SELL", 2, "2", "10", "80")]
    )[A]
    assert position.cost_basis_base == 0 and position.realized_pnl_base == 0
