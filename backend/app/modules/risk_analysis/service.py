import math
from uuid import UUID

import pandas as pd

from app.core.exceptions import NotFoundError, UnprocessableError
from app.core.ports import PriceHistorySource
from app.modules.risk_analysis.schemas import MaxDrawdownOut, RiskMetricsOut
from app.quant import risk
from app.quant.returns import convert_prices, log_returns


def _finite(value: float) -> float | None:
    return None if math.isnan(value) else float(value)


class RiskAnalysisService:
    def __init__(self, history: PriceHistorySource) -> None:
        self._history = history

    def _fx_to_base(self, asset_currency: str, base_currency: str) -> pd.Series:
        """Rates giving `base_currency` per 1 unit of `asset_currency`.

        Uses the stored pair directly, or the inverse of the opposite pair.
        """
        direct = self._history.fx_series(asset_currency, base_currency)
        if not direct.empty:
            return direct
        inverse = self._history.fx_series(base_currency, asset_currency)
        if not inverse.empty:
            return 1.0 / inverse
        raise UnprocessableError(
            f"No {asset_currency}{base_currency} or {base_currency}{asset_currency} rates are "
            "stored, so returns cannot be converted",
            code="fx_rates_unavailable",
        )

    def analyze_asset(
        self,
        asset_id: UUID,
        *,
        window: int,
        confidence: float,
        risk_free_rate: float,
        base_currency: str | None,
    ) -> RiskMetricsOut:
        history = self._history.history(asset_id)
        if history.frame.empty:
            raise NotFoundError("No price data for this asset yet", code="no_price_data")

        prices = history.frame["adjusted_close"]
        currency = history.currency
        notes = [
            f"Historical simulation on {window} daily log returns of adjusted close prices.",
            "Value at risk and expected shortfall are one-day losses as a fraction of position "
            "value. They describe the past sample and do not bound future losses.",
        ]
        if base_currency and base_currency != currency:
            fx = self._fx_to_base(currency, base_currency)
            prices = convert_prices(prices, fx)
            notes.append(
                f"Prices converted from {currency} to {base_currency} on dates with both a price "
                "and an exchange rate, so currency movement is part of the returns."
            )
            currency = base_currency
        if history.synthetic:
            notes.append("Prices come from a synthetic demo source: not real market risk.")

        returns = log_returns(prices)
        try:
            risk.ensure_observations(returns, window)
        except risk.InsufficientDataError as exc:
            raise UnprocessableError(
                f"Not enough history: {exc.available} daily returns available, {exc.required} "
                "needed for this window",
                code="insufficient_data",
                details={"available": exc.available, "required": exc.required},
            ) from exc
        returns = returns.tail(window)

        drawdown = risk.max_drawdown(returns)
        return RiskMetricsOut(
            asset_id=history.asset_id,
            symbol=history.symbol,
            currency=currency,
            window=window,
            observations=len(returns),
            start_date=returns.index[0].date(),
            end_date=returns.index[-1].date(),
            synthetic_data=history.synthetic,
            confidence=confidence,
            risk_free_rate=risk_free_rate,
            annualized_return=risk.annualized_return(returns),
            annualized_volatility=risk.annualized_volatility(returns),
            sharpe_ratio=_finite(risk.sharpe_ratio(returns, risk_free_rate)),
            sortino_ratio=_finite(risk.sortino_ratio(returns, risk_free_rate)),
            max_drawdown=MaxDrawdownOut(
                depth=drawdown.depth,
                peak_date=drawdown.peak_date.date() if drawdown.peak_date is not None else None,
                trough_date=(
                    drawdown.trough_date.date() if drawdown.trough_date is not None else None
                ),
            ),
            value_at_risk_1d=risk.historical_var(returns, confidence),
            expected_shortfall_1d=risk.historical_cvar(returns, confidence),
            notes=notes,
        )
