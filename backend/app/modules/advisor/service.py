import math

import pandas as pd

from app.core.exceptions import UnprocessableError
from app.core.fx import fx_to_base
from app.core.ports import AssetRef, PriceHistorySource
from app.modules.advisor.schemas import (
    AllocationOut,
    AssetRankOut,
    BandPointOut,
    ProfileOut,
    ProjectionOut,
    RecommendationOut,
)
from app.quant import recommend, risk, simulation
from app.quant.portfolio import OptimizationError, portfolio_log_returns
from app.quant.recommend import PROFILES, RISKS, Profile, Risk
from app.quant.returns import convert_prices, log_returns
from app.quant.scorecard import MIN_HISTORY, score_prices

TRADING_DAYS = risk.TRADING_DAYS
MIN_ASSETS = 3


def _num(value: float) -> float | None:
    return None if math.isnan(value) or math.isinf(value) else float(value)


class AdvisorService:
    def __init__(self, history: PriceHistorySource) -> None:
        self._history = history

    def recommend(
        self,
        *,
        amount: float,
        currency: str,
        horizon_years: int,
        risk_level: Risk,
        window: int,
        paths: int,
        seed: int,
    ) -> RecommendationOut:
        notes: list[str] = []
        refs: dict[str, AssetRef] = {}
        prices: dict[str, pd.Series] = {}
        scores: dict[str, tuple[float, str]] = {}
        synthetic = False

        for ref in self._history.list_assets():
            hist = self._history.history(ref.asset_id)
            native = hist.frame["adjusted_close"].dropna()
            if len(native) < max(window, MIN_HISTORY) + 1:
                notes.append(f"{ref.symbol} was left out: not enough price history.")
                continue
            card = score_prices(native)
            series = native
            if hist.currency != currency:
                series = convert_prices(native, fx_to_base(self._history, hist.currency, currency))
            refs[ref.symbol] = ref
            prices[ref.symbol] = series
            scores[ref.symbol] = (card.score, card.label)
            synthetic = synthetic or hist.synthetic

        if len(prices) < MIN_ASSETS:
            raise UnprocessableError(
                f"At least {MIN_ASSETS} assets with enough history are needed to build a "
                "diversified recommendation",
                code="not_enough_market_data",
            )

        aligned = pd.concat(prices, axis=1, join="inner")
        returns = pd.concat({c: log_returns(aligned[c]) for c in aligned.columns}, axis=1)
        try:
            risk.ensure_observations(returns.iloc[:, 0], window)
        except risk.InsufficientDataError as exc:
            raise UnprocessableError(
                f"Not enough shared history: {exc.available} daily returns, {exc.required} needed",
                code="insufficient_data",
                details={"available": exc.available, "required": exc.required},
            ) from exc
        returns = returns.tail(window)
        last_price = {symbol: float(aligned[symbol].iloc[-1]) for symbol in aligned.columns}
        outlook = pd.Series({s: scores[s][0] for s in returns.columns})

        ranking = self._ranking(returns, refs, scores)
        horizon_days = horizon_years * TRADING_DAYS
        built: dict[str, ProfileOut] = {}
        for name in RISKS:
            built[name] = self._profile(
                PROFILES[name],
                returns,
                outlook,
                refs,
                scores,
                last_price,
                amount,
                horizon_days,
                paths,
                seed,
            )

        notes += [
            f"Based on {len(returns)} daily returns of {len(returns.columns)} assets, measured in "
            f"{currency}. Weights come from the profile's objective on that history, then lean "
            "slightly towards assets with a better outlook score.",
            f"The projection resamples past days ({paths:,} paths over {horizon_years} "
            f"year{'s' if horizon_years != 1 else ''}). It shows a range of plausible outcomes if "
            "the past is a fair guide, not a prediction.",
            "Ignores trading costs, taxes and whole-unit rounding. Educational output, not "
            "financial advice.",
        ]
        if synthetic:
            notes.append("Prices come from a synthetic demo source: not real market behaviour.")
        return RecommendationOut(
            amount=amount,
            currency=currency,
            horizon_years=horizon_years,
            risk=risk_level,
            window=window,
            observations=len(returns),
            synthetic_data=synthetic,
            recommended=built[risk_level],
            profiles=[built[name] for name in RISKS],
            ranking=ranking,
            notes=notes,
        )

    @staticmethod
    def _ranking(
        returns: pd.DataFrame, refs: dict[str, AssetRef], scores: dict[str, tuple[float, str]]
    ) -> list[AssetRankOut]:
        rows = []
        for symbol in returns.columns:
            column = returns[symbol]
            sharpe = risk.sharpe_ratio(column)
            rows.append(
                (
                    recommend.rank_score(scores[symbol][0], sharpe),
                    symbol,
                    risk.annualized_return(column),
                    risk.annualized_volatility(column),
                    sharpe,
                )
            )
        rows.sort(reverse=True)
        return [
            AssetRankOut(
                rank=i,
                asset_id=refs[symbol].asset_id,
                symbol=symbol,
                name=refs[symbol].name,
                asset_class=refs[symbol].asset_class,
                rank_score=score,
                outlook_score=scores[symbol][0],
                outlook_label=scores[symbol][1],
                annual_return=ann,
                annual_volatility=vol,
                sharpe=_num(sharpe),
            )
            for i, (score, symbol, ann, vol, sharpe) in enumerate(rows, start=1)
        ]

    @staticmethod
    def _profile(
        profile: Profile,
        returns: pd.DataFrame,
        outlook: pd.Series,
        refs: dict[str, AssetRef],
        scores: dict[str, tuple[float, str]],
        last_price: dict[str, float],
        amount: float,
        horizon_days: int,
        paths: int,
        seed: int,
    ) -> ProfileOut:
        try:
            weights, converged = recommend.allocate(returns, outlook, profile)
        except OptimizationError as exc:
            raise UnprocessableError(str(exc), code="optimization_failed") from exc
        mix = portfolio_log_returns(returns, weights)
        sim = simulation.simulate_portfolio(
            returns, weights, horizon=horizon_days, paths=paths, seed=seed
        )
        allocations = [
            AllocationOut(
                asset_id=refs[symbol].asset_id,
                symbol=symbol,
                name=refs[symbol].name,
                asset_class=refs[symbol].asset_class,
                weight=float(w),
                amount=float(w) * amount,
                price=last_price[symbol],
                units=float(w) * amount / last_price[symbol],
                outlook_score=scores[symbol][0],
                outlook_label=scores[symbol][1],
            )
            for symbol, w in ((str(k), v) for k, v in weights.sort_values(ascending=False).items())
        ]
        projection = ProjectionOut(
            horizon_days=horizon_days,
            paths=paths,
            expected_return=sim.expected_return,
            probability_of_loss=sim.probability_of_loss,
            expected_shortfall_5pct=sim.expected_shortfall(0.05),
            terminal_value={
                f"p{level}": sim.terminal_percentile(level) * amount
                for level in simulation.BAND_LEVELS
            },
            max_drawdown_median=sim.drawdown_percentile(50),
            bands=[
                BandPointOut(
                    day=int(day),
                    p5=float(sim.bands[5][i] * amount),
                    p25=float(sim.bands[25][i] * amount),
                    p50=float(sim.bands[50][i] * amount),
                    p75=float(sim.bands[75][i] * amount),
                    p95=float(sim.bands[95][i] * amount),
                )
                for i, day in enumerate(sim.checkpoints)
            ],
        )
        return ProfileOut(
            risk=profile.risk,
            title=profile.title,
            description=profile.description,
            objective=profile.objective,
            converged=converged,
            historical_return=risk.annualized_return(mix),
            historical_volatility=risk.annualized_volatility(mix),
            historical_sharpe=_num(risk.sharpe_ratio(mix)),
            allocations=allocations,
            projection=projection,
        )
