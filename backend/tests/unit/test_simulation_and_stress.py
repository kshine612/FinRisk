from datetime import date

import numpy as np
import pandas as pd
import pytest

from app.quant.simulation import BAND_LEVELS, simulate_portfolio
from app.quant.stress import Exposure, Shock, apply_shock, worst_windows


def returns(n: int = 500, seed: int = 3, vols=(0.01, 0.02)) -> pd.DataFrame:  # type: ignore[no-untyped-def]
    rng = np.random.default_rng(seed)
    data = rng.normal(0.0003, 1.0, size=(n, len(vols))) * np.array(vols)
    return pd.DataFrame(
        data, columns=list("AB")[: len(vols)], index=pd.bdate_range("2023-01-02", periods=n)
    )


W = pd.Series({"A": 0.5, "B": 0.5})


@pytest.mark.parametrize("method", ["bootstrap", "normal"])
def test_simulation_shapes_and_start_value(method: str) -> None:
    result = simulate_portfolio(returns(), W, horizon=60, paths=300, method=method, seed=1)  # type: ignore[arg-type]
    assert result.terminal.shape == (300,) and result.max_drawdown.shape == (300,)
    assert result.checkpoints[0] == 0 and result.checkpoints[-1] == 60
    for level in BAND_LEVELS:
        assert result.bands[level][0] == pytest.approx(1.0)  # every path starts at 1
        assert len(result.bands[level]) == len(result.checkpoints)
    assert (result.terminal > 0).all()
    assert ((result.max_drawdown >= 0) & (result.max_drawdown < 1)).all()


@pytest.mark.parametrize("method", ["bootstrap", "normal"])
def test_bands_are_ordered_at_every_checkpoint(method: str) -> None:
    result = simulate_portfolio(returns(), W, horizon=120, paths=400, method=method, seed=2)  # type: ignore[arg-type]
    stacked = np.vstack([result.bands[level] for level in BAND_LEVELS])
    assert (np.diff(stacked, axis=0) >= -1e-12).all()
    assert np.ptp(result.bands[95] - result.bands[5]) > 0  # the fan widens


def test_the_same_seed_gives_the_same_paths_and_another_seed_does_not() -> None:
    a = simulate_portfolio(returns(), W, horizon=30, paths=200, seed=7)
    b = simulate_portfolio(returns(), W, horizon=30, paths=200, seed=7)
    c = simulate_portfolio(returns(), W, horizon=30, paths=200, seed=8)
    assert np.array_equal(a.terminal, b.terminal)
    assert not np.array_equal(a.terminal, c.terminal)


def test_the_median_terminal_value_tracks_the_historical_drift() -> None:
    data = returns(n=2000, seed=11)
    result = simulate_portfolio(data, W, horizon=252, paths=2000, seed=5)
    drift = np.log1p(np.expm1(data).to_numpy() @ W.to_numpy()).mean() * 252
    assert np.log(result.terminal_percentile(50)) == pytest.approx(drift, abs=0.05)


def test_a_riskier_portfolio_has_a_wider_fan_and_deeper_drawdowns() -> None:
    data = returns()
    calm = simulate_portfolio(data, pd.Series({"A": 1.0}), horizon=252, paths=800, seed=1)
    wild = simulate_portfolio(data, pd.Series({"B": 1.0}), horizon=252, paths=800, seed=1)
    spread = lambda r: r.terminal_percentile(95) - r.terminal_percentile(5)  # noqa: E731
    assert spread(wild) > spread(calm)
    assert wild.drawdown_percentile(50) > calm.drawdown_percentile(50)


def test_loss_statistics() -> None:
    data = returns()
    # Strongly negative drift: nearly every path ends below the start.
    bleeding = data - 0.01
    result = simulate_portfolio(bleeding, W, horizon=100, paths=300, seed=1)
    assert result.probability_of_loss > 0.95
    assert result.expected_shortfall() >= 1 - result.terminal_percentile(5) - 1e-9
    # Strongly positive drift: no shortfall.
    rising = simulate_portfolio(data + 0.01, W, horizon=100, paths=300, seed=1)
    assert rising.probability_of_loss < 0.05 and rising.expected_shortfall() == 0.0


def test_simulation_input_validation() -> None:
    with pytest.raises(ValueError):
        simulate_portfolio(returns(), W, horizon=0, paths=10)
    with pytest.raises(ValueError):
        simulate_portfolio(returns(), W, horizon=10, paths=10, method="magic")  # type: ignore[arg-type]


def test_chunking_does_not_change_the_result_shape() -> None:
    result = simulate_portfolio(
        returns(), W, horizon=10, paths=1234, seed=1
    )  # > one 500-path chunk
    assert result.terminal.shape == (1234,)


EXPOSURES = [
    Exposure("RELIANCE", "EQUITY", "INR", 600.0),
    Exposure("AAPL", "EQUITY", "USD", 300.0),
    Exposure("XAUUSD", "GOLD", "USD", 100.0),
]


def test_equity_shock_hits_equities_only() -> None:
    impact = apply_shock(EXPOSURES, Shock("sell-off", "", equity=-0.2), "INR")
    assert impact.change_base == pytest.approx(-180.0)
    assert impact.change_pct == pytest.approx(-0.18)
    assert {p.key: p.change_base for p in impact.positions}["XAUUSD"] == 0.0


def test_fx_shock_touches_only_foreign_currency_assets() -> None:
    impact = apply_shock(EXPOSURES, Shock("weak rupee", "", fx=0.05), "INR")
    by_key = {p.key: p.change_base for p in impact.positions}
    assert by_key["RELIANCE"] == 0.0
    assert by_key["AAPL"] == pytest.approx(15.0) and by_key["XAUUSD"] == pytest.approx(5.0)


def test_price_and_fx_shocks_compound() -> None:
    impact = apply_shock(EXPOSURES, Shock("both", "", equity=-0.1, fx=0.1), "INR")
    assert {p.key: p.change_pct for p in impact.positions}["AAPL"] == pytest.approx(0.9 * 1.1 - 1)


def test_shocks_follow_the_base_currency() -> None:
    # In a USD portfolio the USD assets are the domestic ones.
    impact = apply_shock(EXPOSURES, Shock("fx", "", fx=0.1), "USD")
    by_key = {p.key: p.change_base for p in impact.positions}
    assert by_key["AAPL"] == 0.0 and by_key["RELIANCE"] == pytest.approx(60.0)


def test_an_empty_portfolio_has_no_impact() -> None:
    impact = apply_shock([], Shock("x", "", equity=-0.5), "INR")
    assert impact.change_base == 0.0 and impact.change_pct == 0.0


def test_worst_windows_find_the_deepest_fall_and_its_dates() -> None:
    index = pd.bdate_range("2024-01-01", periods=30)
    series = pd.Series(0.001, index=index)
    series.iloc[10:13] = [-0.05, -0.04, -0.03]  # a three-day slide
    one, three = worst_windows(series, [1, 3])
    assert (
        one.simple_return == pytest.approx(np.expm1(-0.05))
        and one.start_date == one.end_date == index[10].date()
    )
    assert three.simple_return == pytest.approx(np.expm1(-0.12))
    assert (three.start_date, three.end_date) == (index[10].date(), index[12].date())


def test_windows_longer_than_the_history_are_skipped() -> None:
    series = pd.Series([0.01, -0.01], index=pd.bdate_range("2024-01-01", periods=2))
    assert [w.horizon for w in worst_windows(series, [1, 5])] == [1]
    assert isinstance(worst_windows(series, [1])[0].end_date, date)
