import math
from dataclasses import dataclass
from uuid import UUID

import pandas as pd

from app.core.exceptions import UnprocessableError
from app.core.fx import fx_to_base
from app.core.ports import AssetRef, PriceHistorySource
from app.modules.advisor.schemas import (
    AllocationOut,
    AssessmentOut,
    AssetRankOut,
    AssetVerdictOut,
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


def _projection(
    sim: simulation.SimulationResult, amount: float, horizon_days: int, paths: int
) -> ProjectionOut:
    return ProjectionOut(
        horizon_days=horizon_days,
        paths=paths,
        expected_return=sim.expected_return,
        probability_of_loss=sim.probability_of_loss,
        expected_shortfall_5pct=sim.expected_shortfall(0.05),
        terminal_value={
            f"p{level}": sim.terminal_percentile(level) * amount for level in simulation.BAND_LEVELS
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


@dataclass(frozen=True)
class _Market:
    notes: list[str]
    refs: dict[str, AssetRef]
    scores: dict[str, tuple[float, str]]
    returns: pd.DataFrame
    last_price: dict[str, float]
    synthetic: bool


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
        market = self._load(currency, window, only=None, minimum=MIN_ASSETS)
        notes, refs, scores = market.notes, market.refs, market.scores
        returns, last_price, synthetic = market.returns, market.last_price, market.synthetic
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

    def assess(
        self,
        *,
        asset_ids: list[UUID],
        capital: float,
        currency: str,
        horizon_years: int,
        risk_level: Risk,
        window: int,
        paths: int,
        seed: int,
    ) -> AssessmentOut:
        market = self._load(currency, window, only=set(asset_ids), minimum=1)
        returns, scores, refs = market.returns, market.scores, market.refs
        horizon_days = horizon_years * TRADING_DAYS

        stats = {}
        for symbol in returns.columns:
            column = returns[symbol]
            sharpe = risk.sharpe_ratio(column)
            annual = risk.annualized_return(column)
            verdict, reasons = recommend.judge_asset(scores[symbol][0], sharpe, annual)
            stats[str(symbol)] = (
                verdict,
                reasons,
                annual,
                risk.annualized_volatility(column),
                sharpe,
            )

        profile = PROFILES[risk_level]
        included = [s for s, v in stats.items() if v[0] != "avoid"]
        weights = pd.Series(dtype=float)
        projection: ProjectionOut | None = None
        share = 0.0
        loss5 = 0.0
        if included:
            sub = returns[included]
            outlook = pd.Series({s: scores[s][0] for s in included})
            cap = max(profile.max_weight, min(1.0, 1.5 / len(included)))
            try:
                weights, _ = recommend.allocate(sub, outlook, profile, max_weight=cap)
            except OptimizationError as exc:
                raise UnprocessableError(str(exc), code="optimization_failed") from exc
            # Assets with a mixed verdict count for half as much as clearly viable ones.
            half = pd.Series({s: 0.5 if stats[s][0] == "mixed" else 1.0 for s in weights.index})
            weights = weights * half / (weights * half).sum()
            sim = simulation.simulate_portfolio(
                sub, weights, horizon=horizon_days, paths=paths, seed=seed
            )
            loss5 = max(0.0, 1.0 - sim.terminal_percentile(5))
            share = recommend.invested_share(risk_level, loss5)
            projection = _projection(sim, capital * share, horizon_days, paths)

        invest = capital * share
        viable = sum(1 for v in stats.values() if v[0] == "viable")
        if not included or share == 0.0:
            overall = "avoid"
        elif viable * 2 >= len(stats) and share >= 0.5:
            overall = "viable"
        else:
            overall = "mixed"
        money = f"{currency} {invest:,.0f}"
        headline = {
            "avoid": (
                "None of the chosen assets looks attractive on its recent record. Holding the "
                "money in cash, or choosing other assets, is the safer call."
            ),
            "viable": (
                f"Invest about {money} ({share:.0%} of your {currency} {capital:,.0f}) and keep "
                "the rest aside."
            ),
            "mixed": (
                f"Some of these look better than others. If you go ahead, about {money} "
                f"({share:.0%} of your {currency} {capital:,.0f}) fits your comfort level; keep "
                "the rest aside."
            ),
        }[overall]

        assets = []
        for symbol, (verdict, reasons, annual, vol, sharpe) in stats.items():
            weight = float(weights.get(symbol, 0.0))
            amount = weight * invest
            assets.append(
                AssetVerdictOut(
                    asset_id=refs[symbol].asset_id,
                    symbol=symbol,
                    name=refs[symbol].name,
                    asset_class=refs[symbol].asset_class,
                    verdict=verdict,
                    reasons=reasons,
                    outlook_score=scores[symbol][0],
                    outlook_label=scores[symbol][1],
                    annual_return=annual,
                    annual_volatility=vol,
                    sharpe=_num(sharpe),
                    weight=weight,
                    amount=amount,
                    price=market.last_price[symbol],
                    units=amount / market.last_price[symbol],
                )
            )
        assets.sort(key=lambda a: a.weight, reverse=True)
        tolerance = recommend.LOSS_TOLERANCE[risk_level]
        notes = market.notes + [
            f"Sizing rule: the amount is chosen so that a bad but plausible outcome (5th "
            f"percentile over {horizon_years} year{'s' if horizon_years != 1 else ''}) loses no "
            f"more than {tolerance:.0%} of your {currency} {capital:,.0f} for a "
            f"{profile.title.lower()} style.",
            "Verdicts use the outlook score and past return per unit of risk. Past behaviour does "
            "not guarantee future results; this is educational output, not financial advice.",
        ]
        if market.synthetic:
            notes.append("Prices come from a synthetic demo source: not real market behaviour.")
        return AssessmentOut(
            capital=capital,
            currency=currency,
            horizon_years=horizon_years,
            risk=risk_level,
            max_loss_accepted=tolerance,
            verdict=overall,
            headline=headline,
            invest_amount=invest,
            keep_amount=capital - invest,
            invested_share=share,
            worst_case_loss_total=share * loss5,
            synthetic_data=market.synthetic,
            observations=len(returns),
            assets=assets,
            projection=projection,
            notes=notes,
        )

    def _load(
        self, currency: str, window: int, *, only: set[UUID] | None, minimum: int
    ) -> "_Market":
        """Price history of the catalogue (or the chosen assets) in `currency`, on common dates."""
        notes: list[str] = []
        refs: dict[str, AssetRef] = {}
        prices: dict[str, pd.Series] = {}
        scores: dict[str, tuple[float, str]] = {}
        synthetic = False
        for ref in self._history.list_assets():
            if only is not None and ref.asset_id not in only:
                continue
            hist = self._history.history(ref.asset_id)
            native = hist.frame["adjusted_close"].dropna()
            if len(native) < max(window, MIN_HISTORY) + 1:
                if only is not None:
                    raise UnprocessableError(
                        f"{ref.symbol} does not have enough price history to assess",
                        code="insufficient_data",
                    )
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

        if only is not None and len(refs) < len(only):
            raise UnprocessableError("One or more chosen assets were not found", code="not_found")
        if len(prices) < minimum:
            raise UnprocessableError(
                f"At least {minimum} assets with enough history are needed",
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
        last_price = {str(c): float(aligned[c].iloc[-1]) for c in aligned.columns}
        return _Market(notes, refs, scores, returns.tail(window), last_price, synthetic)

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
        projection = _projection(sim, amount, horizon_days, paths)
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
