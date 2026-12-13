import math

import numpy as np
import pandas as pd
import pytest

from app.quant.recommend import PROFILES, allocate, rank_score, tilt_weights


def returns_frame(n: int = 400) -> pd.DataFrame:
    rng = np.random.default_rng(1)
    data = rng.normal([0.0004, 0.0002, 0.0006, 0.0001], [0.012, 0.006, 0.02, 0.003], (n, 4))
    return pd.DataFrame(data, columns=list("ABCD"))


def test_tilt_keeps_weights_unchanged_at_neutral_score() -> None:
    weights = pd.Series({"A": 0.5, "B": 0.5})
    tilted = tilt_weights(weights, pd.Series({"A": 50.0, "B": 50.0}))
    assert tilted.tolist() == pytest.approx([0.5, 0.5])


def test_tilt_favours_the_better_outlook_and_sums_to_one() -> None:
    weights = pd.Series({"A": 0.5, "B": 0.5})
    tilted = tilt_weights(weights, pd.Series({"A": 90.0, "B": 10.0}))
    assert tilted["A"] > tilted["B"] and tilted.sum() == pytest.approx(1.0)


@pytest.mark.parametrize("risk", ["conservative", "balanced", "aggressive"])
def test_allocation_is_fully_invested_and_diversified(risk: str) -> None:
    frame = returns_frame()
    scores = pd.Series(50.0, index=frame.columns)
    weights, _ = allocate(frame, scores, PROFILES[risk])  # type: ignore[index]
    assert weights.sum() == pytest.approx(1.0) and (weights >= 0).all()
    assert weights.max() < 0.8


def test_conservative_has_lower_volatility_than_aggressive() -> None:
    frame = returns_frame()
    scores = pd.Series(50.0, index=frame.columns)

    def vol(risk: str) -> float:
        w, _ = allocate(frame, scores, PROFILES[risk])  # type: ignore[index]
        return float((frame[w.index] @ w).std())

    assert vol("conservative") <= vol("aggressive")


def test_cap_is_relaxed_when_few_assets() -> None:
    frame = returns_frame().iloc[:, :3]
    weights, _ = allocate(frame, pd.Series(50.0, index=frame.columns), PROFILES["conservative"])
    assert weights.sum() == pytest.approx(1.0)


def test_rank_score_handles_nan_sharpe() -> None:
    assert rank_score(80.0, math.nan) == pytest.approx(40.0)
    assert rank_score(80.0, 2.0) > rank_score(80.0, 0.0) > rank_score(80.0, -1.0)


def test_judge_asset_verdicts() -> None:
    from app.quant.recommend import invested_share, judge_asset

    assert judge_asset(75, 0.8, 0.2)[0] == "viable"
    assert judge_asset(45, 0.1, 0.02)[0] == "mixed"
    assert judge_asset(30, -0.4, -0.1)[0] == "avoid"
    assert judge_asset(70, math.nan, 0.0)[0] == "mixed"
    assert all(judge_asset(50, 0.5, 0.1)[1])  # always explains itself
    assert invested_share("balanced", 0.10) == 1.0
    assert invested_share("balanced", 0.40) == pytest.approx(0.5)
    assert invested_share("conservative", 0.40) < invested_share("aggressive", 0.40)
