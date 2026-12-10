import numpy as np
import pandas as pd
import pytest

from app.quant.backtest import BacktestError, run_backtest


def returns(n: int = 600, seed: int = 3) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    data = rng.normal([0.0006, 0.0003, 0.0004], [0.02, 0.008, 0.012], size=(n, 3))
    return pd.DataFrame(
        data, columns=["A", "B", "C"], index=pd.bdate_range("2022-01-03", periods=n)
    )


def test_equal_weight_matches_manual_buy_and_hold_first_block() -> None:
    r = returns(300)  # 200 invested days, so the curve is not decimated
    res = run_backtest(r, "equal_weight", lookback=100, rebalance_every=20)
    first = r.iloc[100:120]
    growth = np.exp(first.cumsum()).mean(axis=1)  # 1/3 each, no costs, drifting
    assert res.values[19] == pytest.approx(float(growth.iloc[-1]), rel=1e-12)
    assert res.dates[0] == r.index[100]


def test_walk_forward_does_not_peek() -> None:
    r = returns()
    base = run_backtest(r, "min_variance", lookback=100, rebalance_every=20)
    changed = r.copy()
    changed.iloc[300:, 0] = 0.5  # a wild future must not change earlier results
    other = run_backtest(changed, "min_variance", lookback=100, rebalance_every=20)
    limit = r.index[299]
    early = [v for d, v in zip(base.dates, base.values, strict=True) if d < limit]
    early2 = [v for d, v in zip(other.dates, other.values, strict=True) if d < limit]
    assert early == pytest.approx(early2)


def test_costs_reduce_results_and_turnover_is_reported() -> None:
    r = returns()
    free = run_backtest(r, "min_variance", lookback=100, rebalance_every=20)
    costly = run_backtest(r, "min_variance", lookback=100, rebalance_every=20, cost_bps=50)
    assert costly.total_return < free.total_return
    assert 0 < free.average_turnover < 1
    assert free.rebalances == len(range(100, 600, 20))


def test_all_strategies_produce_valid_weights_and_metrics() -> None:
    r = returns()
    current = pd.Series({"A": 0.5, "B": 0.3, "C": 0.2})
    for name in ("equal_weight", "min_variance", "risk_parity", "max_sharpe", "current"):
        res = run_backtest(r, name, lookback=120, rebalance_every=21, current_weights=current)
        assert sum(res.final_weights.values()) == pytest.approx(1.0)
        assert res.max_drawdown >= 0 and res.annualized_volatility > 0
        assert len(res.dates) == len(res.values) <= 251


def test_min_variance_is_calmer_than_equal_weight() -> None:
    r = returns()
    mv = run_backtest(r, "min_variance", lookback=120, rebalance_every=21)
    ew = run_backtest(r, "equal_weight", lookback=120, rebalance_every=21)
    assert mv.annualized_volatility < ew.annualized_volatility


def test_bad_inputs() -> None:
    r = returns(150)
    with pytest.raises(BacktestError):
        run_backtest(r, "equal_weight", lookback=140, rebalance_every=21)
    with pytest.raises(BacktestError):
        run_backtest(r, "nope", lookback=50, rebalance_every=21)
    with pytest.raises(BacktestError):
        run_backtest(r.iloc[:, :1], "equal_weight", lookback=50, rebalance_every=21)
