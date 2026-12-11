import math
import re
from datetime import date
from uuid import UUID

import pandas as pd

from app.core.exceptions import AppError, NotFoundError, UnprocessableError
from app.core.ports import PriceHistory, PriceHistorySource
from app.modules.market_analysis.schemas import (
    CalibrationOut,
    ConePointOut,
    ForecastOut,
    IndicatorRow,
    IndicatorsOut,
    OutlookFactorOut,
    OutlookOut,
    PatternHitOut,
    PatternsOut,
    ReturnRow,
    ReturnsOut,
)
from app.quant import forecast as fc
from app.quant import indicators as ind
from app.quant.patterns import MIN_BARS as MIN_PATTERN_BARS
from app.quant.patterns import PATTERNS, detect_patterns
from app.quant.returns import Period, log_returns, period_prices, simple_returns
from app.quant.risk import InsufficientDataError
from app.quant.scorecard import MIN_HISTORY, score_prices

MAX_INDICATORS = 10
_WINDOWED = re.compile(r"^(sma|ema|rsi|atr)_(\d{1,3})$")
_UNWINDOWED = {"macd", "bollinger"}
SUPPORTED_HELP = "sma_N, ema_N, rsi_N, atr_N (N from 1 to 500), macd, bollinger"


def parse_indicators(raw: str) -> list[str]:
    """Split a comma-separated indicator list, validate it and drop duplicates."""
    names: list[str] = []
    for part in raw.split(","):
        name = part.strip().lower()
        if not name:
            continue
        match = _WINDOWED.match(name)
        valid = name in _UNWINDOWED or (match is not None and 1 <= int(match.group(2)) <= 500)
        if not valid:
            raise AppError(
                f"Unknown indicator {name!r}. Supported: {SUPPORTED_HELP}",
                code="unknown_indicator",
            )
        if name not in names:
            names.append(name)
    if not names:
        raise AppError("Name at least one indicator", code="unknown_indicator")
    if len(names) > MAX_INDICATORS:
        raise AppError(
            f"At most {MAX_INDICATORS} indicators per request", code="too_many_indicators"
        )
    return names


def _adjusted_ohlc(frame: pd.DataFrame) -> pd.DataFrame:
    """Scale high, low and close onto the adjusted-close basis, so ATR is comparable over time."""
    factor = frame["adjusted_close"] / frame["close"]
    return pd.DataFrame(
        {
            "high": frame["high"] * factor,
            "low": frame["low"] * factor,
            "close": frame["adjusted_close"],
        }
    )


def compute_indicators(frame: pd.DataFrame, names: list[str]) -> pd.DataFrame:
    close = frame["adjusted_close"]
    columns: dict[str, pd.Series] = {}
    for name in names:
        if name == "macd":
            result = ind.macd(close)
            columns["macd"] = result["macd"]
            columns["macd_signal"] = result["signal"]
            columns["macd_histogram"] = result["histogram"]
        elif name == "bollinger":
            bands = ind.bollinger_bands(close)
            columns["bollinger_middle"] = bands["middle"]
            columns["bollinger_upper"] = bands["upper"]
            columns["bollinger_lower"] = bands["lower"]
        else:
            kind, number = name.split("_")
            window = int(number)
            if kind == "sma":
                columns[name] = ind.sma(close, window)
            elif kind == "ema":
                columns[name] = ind.ema(close, window)
            elif kind == "rsi":
                columns[name] = ind.rsi(close, window)
            else:  # atr
                ohlc = _adjusted_ohlc(frame)
                columns[name] = ind.atr(ohlc["high"], ohlc["low"], ohlc["close"], window)
    return pd.DataFrame(columns, index=frame.index)


def _clean(value: float) -> float | None:
    return None if math.isnan(value) else round(float(value), 6)


class MarketAnalysisService:
    def __init__(self, history: PriceHistorySource) -> None:
        self._history = history

    def _load(self, asset_id: UUID, start: date | None, end: date | None) -> PriceHistory:
        history = self._history.history(asset_id, start=start, end=end)
        if history.frame.empty:
            raise NotFoundError("No price data for this asset yet", code="no_price_data")
        return history

    def indicators(self, asset_id: UUID, names: list[str], *, limit: int) -> IndicatorsOut:
        history = self._load(asset_id, None, None)
        # Computed over the whole history so the warm-up period never shows up in the answer.
        table = compute_indicators(history.frame, names).tail(limit)
        rows = [
            IndicatorRow(
                as_of=index.date(), values={col: _clean(value) for col, value in record.items()}
            )
            for index, record in zip(table.index, table.to_dict(orient="records"), strict=True)
        ]
        return IndicatorsOut(
            asset_id=history.asset_id,
            symbol=history.symbol,
            currency=history.currency,
            synthetic_data=history.synthetic,
            indicators=names,
            rows=rows,
        )

    def returns(
        self, asset_id: UUID, period: Period, *, start: date | None, end: date | None, limit: int
    ) -> ReturnsOut:
        history = self._load(asset_id, start, end)
        prices = period_prices(history.frame["adjusted_close"], period)
        log = log_returns(prices).tail(limit)
        simple = simple_returns(prices).loc[log.index]
        rows = [
            ReturnRow(as_of=index.date(), log_return=float(lr), simple_return=float(sr))
            for index, lr, sr in zip(log.index, log, simple, strict=True)
        ]
        return ReturnsOut(
            asset_id=history.asset_id,
            symbol=history.symbol,
            currency=history.currency,
            period=period,
            synthetic_data=history.synthetic,
            rows=rows,
        )

    def outlook(self, asset_id: UUID) -> OutlookOut:
        history = self._load(asset_id, None, None)
        prices = history.frame["adjusted_close"]
        try:
            card = score_prices(prices)
        except InsufficientDataError as exc:
            raise UnprocessableError(
                f"Not enough history: {exc.available} daily returns, {MIN_HISTORY} needed",
                code="insufficient_data",
                details={"available": exc.available, "required": MIN_HISTORY},
            ) from exc
        return OutlookOut(
            asset_id=history.asset_id,
            symbol=history.symbol,
            as_of=prices.index[-1].date(),
            score=card.score,
            label=card.label,
            factors=[OutlookFactorOut(**vars(f)) for f in card.factors],
            synthetic_data=history.synthetic,
            notes=[
                "A description of recent price behaviour, not a forecast or investment advice.",
                "Factors are weighted: momentum 30%, trend 25%, volatility 15%, "
                "drawdown 15%, RSI 15%.",
            ],
        )

    def patterns(self, asset_id: UUID, days: int) -> PatternsOut:
        history = self._load(asset_id, None, None)
        frame = history.frame
        if len(frame) < MIN_PATTERN_BARS:
            raise UnprocessableError(
                f"Not enough history: {len(frame)} bars, {MIN_PATTERN_BARS} needed",
                code="insufficient_data",
                details={"available": len(frame), "required": MIN_PATTERN_BARS},
            )
        factor = frame["adjusted_close"] / frame["close"]
        bars = pd.DataFrame(
            {
                "open": frame["open"] * factor,
                "high": frame["high"] * factor,
                "low": frame["low"] * factor,
                "close": frame["adjusted_close"],
            }
        )
        hits = detect_patterns(bars, last_n=days)
        counts: dict[str, int] = {}
        for hit in hits:
            counts[hit.pattern] = counts.get(hit.pattern, 0) + 1
        return PatternsOut(
            asset_id=history.asset_id,
            symbol=history.symbol,
            as_of=frame.index[-1].date(),
            days=days,
            counts=counts,
            patterns=[
                PatternHitOut(
                    date=h.date.date(),
                    pattern=h.pattern,
                    label=PATTERNS[h.pattern].label,
                    kind=PATTERNS[h.pattern].kind,
                    direction=PATTERNS[h.pattern].direction,
                    description=PATTERNS[h.pattern].description,
                    close=h.close,
                )
                for h in hits
            ],
            synthetic_data=history.synthetic,
            notes=[
                "Rule-based descriptions of past price action, not forecasts or advice.",
                "Prices are adjusted for splits and dividends; each rule uses only that day "
                "and earlier days.",
            ],
        )

    def forecast(
        self, asset_id: UUID, *, horizon: int, drift: fc.Drift, lookback: int
    ) -> ForecastOut:
        history = self._load(asset_id, None, None)
        prices = history.frame["adjusted_close"]
        needed = lookback + 1
        if len(prices) < needed:
            raise UnprocessableError(
                f"Not enough history: {len(prices)} prices, {needed} needed for a "
                f"{lookback}-day look-back",
                code="insufficient_data",
                details={"available": len(prices), "required": needed},
            )
        cone = fc.build_cone(prices, horizon, lookback=lookback, drift=drift)
        calibration = fc.backtest_cone(prices, horizon, lookback=lookback, drift=drift)
        recent = log_returns(prices).tail(lookback)
        annual = 252**0.5
        notes = [
            "A range of plausible prices, not a prediction: returns are assumed normal with "
            "volatility from an exponentially weighted average (lambda 0.94) and "
            + ("zero" if drift == "zero" else "the historical average")
            + " drift.",
            "Real markets have fatter tails than this model assumes, so extreme moves are "
            "more likely than the outer band suggests.",
        ]
        if calibration is None:
            notes.append("Too little history to check the cone against past outcomes.")
        else:
            notes.append(
                f"Checked against {calibration.forecasts} past forecasts: the 5-95 band held "
                f"{calibration.coverage_90:.0%} of outcomes (ideal 90%) and the 25-75 band "
                f"{calibration.coverage_50:.0%} (ideal 50%). Forecast dates overlap."
            )
        return ForecastOut(
            asset_id=history.asset_id,
            symbol=history.symbol,
            currency=history.currency,
            as_of=prices.index[-1].date(),
            last_price=cone.last_price,
            horizon=horizon,
            drift=drift,
            daily_volatility=cone.daily_volatility,
            annualized_volatility=cone.daily_volatility * annual,
            historical_annualized_volatility=float(recent.std(ddof=1) * annual),
            cone=[
                ConePointOut(
                    day=p.day,
                    p5=p.bands[5],
                    p25=p.bands[25],
                    p50=p.bands[50],
                    p75=p.bands[75],
                    p95=p.bands[95],
                )
                for p in cone.points
            ],
            calibration=(
                None
                if calibration is None
                else CalibrationOut(
                    forecasts=calibration.forecasts,
                    coverage_90=calibration.coverage_90,
                    coverage_50=calibration.coverage_50,
                    median_abs_error=calibration.median_abs_error,
                )
            ),
            synthetic_data=history.synthetic,
            notes=notes,
        )
