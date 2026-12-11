import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.ports import PriceHistorySource, get_price_history_source
from app.modules.market_analysis.schemas import (
    ForecastOut,
    IndicatorsOut,
    OutlookOut,
    PatternsOut,
    ReturnsOut,
)
from app.modules.market_analysis.service import (
    SUPPORTED_HELP,
    MarketAnalysisService,
    parse_indicators,
)
from app.quant.forecast import Drift
from app.quant.returns import Period

router = APIRouter(prefix="/analysis", tags=["market analysis"])

HistorySource = Annotated[PriceHistorySource, Depends(get_price_history_source)]


@router.get("/{asset_id}/indicators", response_model=IndicatorsOut)
def get_indicators(
    asset_id: uuid.UUID,
    history: HistorySource,
    indicators: Annotated[
        str, Query(description=f"Comma-separated. Supported: {SUPPORTED_HELP}")
    ] = "sma_20,rsi_14",
    limit: Annotated[int, Query(ge=1, le=2000, description="Most recent N trading days")] = 250,
) -> IndicatorsOut:
    names = parse_indicators(indicators)
    return MarketAnalysisService(history).indicators(asset_id, names, limit=limit)


@router.get("/{asset_id}/returns", response_model=ReturnsOut)
def get_returns(
    asset_id: uuid.UUID,
    history: HistorySource,
    period: Period = "daily",
    start: date | None = None,
    end: date | None = None,
    limit: Annotated[int, Query(ge=1, le=2000)] = 250,
) -> ReturnsOut:
    return MarketAnalysisService(history).returns(
        asset_id, period, start=start, end=end, limit=limit
    )


@router.get("/{asset_id}/outlook", response_model=OutlookOut)
def get_outlook(asset_id: uuid.UUID, history: HistorySource) -> OutlookOut:
    return MarketAnalysisService(history).outlook(asset_id)


@router.get("/{asset_id}/patterns", response_model=PatternsOut)
def get_patterns(
    asset_id: uuid.UUID,
    history: HistorySource,
    days: Annotated[int, Query(ge=5, le=750, description="Look back this many trading days")] = 90,
) -> PatternsOut:
    return MarketAnalysisService(history).patterns(asset_id, days)


@router.get("/{asset_id}/forecast", response_model=ForecastOut)
def get_forecast(
    asset_id: uuid.UUID,
    history: HistorySource,
    horizon: Annotated[int, Query(ge=1, le=252, description="Trading days ahead")] = 21,
    drift: Annotated[Drift, Query(description="zero, or the historical mean return")] = "zero",
    lookback: Annotated[int, Query(ge=60, le=756, description="Days used to estimate")] = 252,
) -> ForecastOut:
    return MarketAnalysisService(history).forecast(
        asset_id, horizon=horizon, drift=drift, lookback=lookback
    )
