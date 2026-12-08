import math

import numpy as np
import pandas as pd
import pytest

from app.quant.returns import convert_prices, log_returns, period_prices, simple_returns
from app.quant.risk import (
    InsufficientDataError,
    annualized_return,
    annualized_volatility,
    correlation_matrix,
    ensure_observations,
    historical_cvar,
    historical_var,
    max_drawdown,
    sharpe_ratio,
    sortino_ratio,
)


def daily(values: list[float], start: str = "2024-01-01") -> pd.Series:
    return pd.Series(values, index=pd.bdate_range(start, periods=len(values)), dtype=float)


# --- returns -----------------------------------------------------------------------------


def test_log_and_simple_returns_are_consistent() -> None:
    prices = daily([100, 110, 99, 105])
    simple = simple_returns(prices)
    assert len(simple) == 3
    assert simple.iloc[0] == pytest.approx(0.10)
    assert log_returns(prices).to_numpy() == pytest.approx(np.log1p(simple.to_numpy()))


def test_returns_reject_non_positive_prices() -> None:
    with pytest.raises(ValueError, match="positive"):
        log_returns(daily([100, 0, 50]))


def test_weekly_prices_use_the_last_trading_day_of_each_week() -> None:
    prices = daily([float(i) for i in range(1, 16)])  # three weeks of business days
    weekly = period_prices(prices, "weekly")
    assert weekly.tolist() == [5.0, 10.0, 15.0]
    assert period_prices(prices, "daily") is prices


def test_conversion_keeps_only_common_dates_and_never_fills() -> None:
    prices = daily([10, 20, 30, 40])
    fx = prices.drop(prices.index[1]) * 0 + [2.0, 4.0, 5.0]
    converted = convert_prices(prices, fx)
    assert converted.index.tolist() == [prices.index[0], prices.index[2], prices.index[3]]
    assert converted.tolist() == [20.0, 120.0, 200.0]


def test_base_currency_log_return_is_local_plus_fx_return() -> None:
    prices = daily([100, 102, 101, 105])
    fx = daily([80, 81, 80.5, 82])
    combined = log_returns(convert_prices(prices, fx))
    assert combined.to_numpy() == pytest.approx((log_returns(prices) + log_returns(fx)).to_numpy())


# --- risk --------------------------------------------------------------------------------


def test_volatility_scales_with_the_square_root_of_time() -> None:
    rng = np.random.default_rng(1)
    r = pd.Series(rng.normal(0, 0.01, 500))
    assert annualized_volatility(r) == pytest.approx(r.std(ddof=1) * math.sqrt(252))
    assert annualized_volatility(pd.Series([0.01] * 10)) == pytest.approx(0.0)


def test_annualized_return_is_geometric() -> None:
    r = pd.Series([math.log(1.001)] * 252)
    assert annualized_return(r) == pytest.approx(1.001**252 - 1)


def test_sharpe_has_the_right_sign_and_responds_to_the_risk_free_rate() -> None:
    rng = np.random.default_rng(2)
    r = pd.Series(rng.normal(0.0008, 0.01, 750))
    assert sharpe_ratio(r) > 0
    assert sharpe_ratio(r, risk_free_rate=0.06) < sharpe_ratio(r, risk_free_rate=0.0)
    assert sharpe_ratio(-r) < 0
    assert math.isnan(sharpe_ratio(pd.Series([0.001] * 20)))  # no variance, no ratio


def test_sortino_ignores_upside_volatility() -> None:
    steady = pd.Series([0.01, -0.01] * 100)
    upside_heavy = pd.Series([0.03, -0.01] * 100)
    assert sortino_ratio(upside_heavy) > sortino_ratio(steady)
    assert math.isnan(sortino_ratio(pd.Series([0.01] * 20)))  # no downside at all


def test_max_drawdown_finds_the_peak_and_trough() -> None:
    prices = daily([100, 120, 90, 110, 80, 95])
    result = max_drawdown(log_returns(prices))
    # Peak 120 (second price) to trough 80 (fifth price): 1 - 80/120.
    assert result.depth == pytest.approx(1 - 80 / 120)
    assert result.peak_date == prices.index[1]
    assert result.trough_date == prices.index[4]


def test_max_drawdown_of_a_rising_series_is_zero() -> None:
    result = max_drawdown(log_returns(daily([100, 101, 102, 103])))
    assert (result.depth, result.peak_date, result.trough_date) == (0.0, None, None)


def test_drawdown_can_start_from_the_first_price() -> None:
    result = max_drawdown(log_returns(daily([100, 80, 90])))
    assert result.depth == pytest.approx(0.2)
    assert result.peak_date is None  # the peak is the starting level, before the first return


def test_var_and_cvar_on_a_known_distribution() -> None:
    r = pd.Series(np.arange(-50, 51) / 1000)  # -5.0% ... +5.0% in 0.1% steps
    var = historical_var(r, 0.95)
    cvar = historical_cvar(r, 0.95)
    assert var == pytest.approx(1 - math.exp(-0.045))
    assert cvar == pytest.approx(1 - math.exp(-0.0475), rel=1e-6)  # mean of -5.0%..-4.5%
    assert cvar >= var
    assert historical_var(r, 0.99) > var


def test_var_is_never_negative() -> None:
    assert historical_var(pd.Series([0.01, 0.02, 0.03] * 50), 0.95) == 0.0


@pytest.mark.parametrize("confidence", [0.5, 1.0, 1.5, 0.0])
def test_var_rejects_invalid_confidence(confidence: float) -> None:
    with pytest.raises(ValueError, match="confidence"):
        historical_var(pd.Series([0.01, -0.01]), confidence)


def test_observation_minimum_is_enforced() -> None:
    ensure_observations(pd.Series(range(250)))
    with pytest.raises(InsufficientDataError) as caught:
        ensure_observations(pd.Series(range(100)))
    assert (caught.value.available, caught.value.required) == (100, 250)


def test_correlation_uses_only_dates_where_every_asset_has_a_return() -> None:
    frame = pd.DataFrame(
        {"a": [0.01, 0.02, np.nan, 0.03, 0.05], "b": [0.02, 0.04, 0.5, 0.06, 0.10]}
    )
    matrix = correlation_matrix(frame)
    assert matrix.loc["a", "b"] == pytest.approx(1.0)
    assert matrix.loc["a", "a"] == 1.0
