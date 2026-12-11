import numpy as np
import pandas as pd
import pytest

from app.quant.forecast import backtest_cone, build_cone, ewma_volatility


def walk(n: int, sigma: float, mu: float = 0.0, seed: int = 11) -> pd.Series:
    rng = np.random.default_rng(seed)
    prices = 100 * np.exp(np.cumsum(rng.normal(mu, sigma, n)))
    return pd.Series(prices, index=pd.bdate_range("2021-01-04", periods=n))


def test_ewma_tracks_the_true_volatility() -> None:
    r = np.log(walk(1500, 0.015)).diff().dropna()
    assert ewma_volatility(r) == pytest.approx(0.015, rel=0.35)
    calm_then_wild = pd.Series(np.r_[np.full(200, 0.001), np.full(10, 0.05)])
    assert ewma_volatility(calm_then_wild) > 0.02  # reacts quickly to a shock


def test_cone_is_ordered_and_widens_with_time() -> None:
    prices = walk(400, 0.01)
    cone = build_cone(prices, 60)
    first, last = cone.points[0], cone.points[-1]
    assert last.day == 60 and first.day == 1
    for p in cone.points:
        b = p.bands
        assert b[5] < b[25] < b[50] < b[75] < b[95]
    assert last.bands[95] / last.bands[5] > first.bands[95] / first.bands[5]
    assert last.bands[50] == pytest.approx(cone.last_price)  # zero drift
    assert [p.day for p in cone.points] == sorted({p.day for p in cone.points})


def test_cone_width_matches_the_square_root_rule() -> None:
    cone = build_cone(walk(400, 0.01), 100)
    z = 1.6448536
    by_day = {p.day: p for p in cone.points}
    for d in (1, 25, 100):
        width = np.log(by_day[d].bands[95] / by_day[d].bands[50])
        assert width == pytest.approx(z * cone.daily_volatility * np.sqrt(d), rel=1e-6)


def test_historical_drift_shifts_the_median() -> None:
    prices = walk(400, 0.01, mu=0.002)
    assert (
        build_cone(prices, 30, drift="historical").points[-1].bands[50]
        > build_cone(prices, 30).points[-1].bands[50]
    )


def test_calibration_is_reasonable_on_data_the_model_fits() -> None:
    result = backtest_cone(walk(1500, 0.012), 21)
    assert result is not None and result.forecasts > 100
    assert 0.80 <= result.coverage_90 <= 0.98
    assert 0.35 <= result.coverage_50 <= 0.65
    assert 0 < result.median_abs_error < 0.2


def test_calibration_is_none_for_short_history() -> None:
    assert backtest_cone(walk(300, 0.01), 21) is None


def test_needs_enough_returns() -> None:
    with pytest.raises(ValueError):
        build_cone(walk(20, 0.01), 5)
