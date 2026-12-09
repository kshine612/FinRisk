import numpy as np
import pandas as pd
import pytest

from app.quant import portfolio as pf


def sample(
    n: int = 400, vols: tuple[float, ...] = (0.01, 0.02, 0.03), seed: int = 7
) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    data = rng.normal(0.0004, 1.0, size=(n, len(vols))) * np.array(vols)
    return pd.DataFrame(data, columns=list("ABCDE")[: len(vols)])


def test_portfolio_returns_combine_simple_returns() -> None:
    returns = sample()
    weights = pd.Series({"A": 0.5, "B": 0.5})
    result = pf.portfolio_log_returns(returns, weights)
    expected = np.log1p(0.5 * np.expm1(returns["A"]) + 0.5 * np.expm1(returns["B"]))
    assert result.to_numpy() == pytest.approx(expected.to_numpy())
    assert result.index.equals(returns.index)


def test_a_single_full_weight_reproduces_the_asset() -> None:
    returns = sample()
    result = pf.portfolio_log_returns(returns, pd.Series({"B": 1.0}))
    assert result.to_numpy() == pytest.approx(returns["B"].to_numpy())


def test_risk_contributions_add_up_to_one() -> None:
    returns = sample()
    shares = pf.risk_contributions(returns, pd.Series({"A": 0.2, "B": 0.3, "C": 0.5}))
    assert shares.sum() == pytest.approx(1.0)
    assert shares["C"] > shares["A"]  # the most volatile asset with the biggest weight


@pytest.mark.parametrize("objective", ["min_variance", "max_sharpe", "risk_parity"])
def test_weights_are_long_only_and_fully_invested(objective: pf.Objective) -> None:
    result = pf.optimize_weights(sample(), objective, max_weight=0.7)
    assert result.weights.sum() == pytest.approx(1.0)
    assert (result.weights >= 0).all()
    assert (result.weights <= 0.7 + 1e-9).all()
    assert list(result.weights.index) == ["A", "B", "C"]


def test_min_variance_beats_equal_weight_and_favours_the_calm_asset() -> None:
    returns = sample()
    result = pf.optimize_weights(returns, "min_variance")
    equal = pd.Series(1 / 3, index=returns.columns)
    optimal_var = pf.portfolio_log_returns(returns, result.weights).var()
    assert optimal_var < pf.portfolio_log_returns(returns, equal).var()
    assert result.weights.idxmax() == "A"


def test_risk_parity_equalises_risk_contributions() -> None:
    returns = sample()
    result = pf.optimize_weights(returns, "risk_parity")
    shares = pf.risk_contributions(returns, result.weights)
    assert shares.to_numpy() == pytest.approx(np.full(3, 1 / 3), abs=0.03)
    assert result.weights["A"] > result.weights["C"]  # lower volatility gets more capital


def test_max_sharpe_prefers_the_asset_with_the_best_reward_for_risk() -> None:
    rng = np.random.default_rng(1)
    returns = pd.DataFrame(
        {
            "GOOD": rng.normal(0.002, 0.01, 500),
            "BAD": rng.normal(-0.001, 0.01, 500),
        }
    )
    result = pf.optimize_weights(returns, "max_sharpe")
    assert result.weights["GOOD"] > 0.9


def test_a_cap_that_cannot_fully_invest_is_rejected() -> None:
    with pytest.raises(pf.OptimizationError):
        pf.optimize_weights(sample(vols=(0.01, 0.02)), "min_variance", max_weight=0.4)


def test_a_single_asset_cannot_be_optimized() -> None:
    with pytest.raises(pf.OptimizationError):
        pf.optimize_weights(sample(vols=(0.01,)), "min_variance")
