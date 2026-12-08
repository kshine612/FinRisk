import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.ports import PriceHistorySource, get_price_history_source
from app.modules.risk_analysis.schemas import RiskMetricsOut
from app.modules.risk_analysis.service import RiskAnalysisService

router = APIRouter(prefix="/risk", tags=["risk analysis"])

HistorySource = Annotated[PriceHistorySource, Depends(get_price_history_source)]


@router.get("/assets/{asset_id}", response_model=RiskMetricsOut)
def get_asset_risk(
    asset_id: uuid.UUID,
    history: HistorySource,
    window: Annotated[
        int, Query(ge=250, le=2520, description="Most recent N daily returns (at least 250)")
    ] = 252,
    confidence: Annotated[float, Query(gt=0.5, lt=1.0)] = 0.95,
    risk_free_rate: Annotated[
        float, Query(ge=0.0, le=1.0, description="Annual simple rate, e.g. 0.065")
    ] = 0.0,
    base_currency: Annotated[
        str | None,
        Query(
            pattern="^[A-Z]{3}$",
            description="Measure returns in this currency, e.g. INR. Needs stored FX rates.",
        ),
    ] = None,
) -> RiskMetricsOut:
    return RiskAnalysisService(history).analyze_asset(
        asset_id,
        window=window,
        confidence=confidence,
        risk_free_rate=risk_free_rate,
        base_currency=base_currency,
    )
