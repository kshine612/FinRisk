import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.ports import PriceHistorySource, get_price_history_source
from app.modules.advisor.schemas import AssessmentOut, RecommendationOut
from app.modules.advisor.service import AdvisorService
from app.quant.recommend import Risk

router = APIRouter(prefix="/advisor", tags=["advisor"])


def get_service(
    history: Annotated[PriceHistorySource, Depends(get_price_history_source)],
) -> AdvisorService:
    return AdvisorService(history)


@router.get("/recommendation", response_model=RecommendationOut)
def get_recommendation(
    service: Annotated[AdvisorService, Depends(get_service)],
    amount: Annotated[float, Query(gt=0, le=1e12, description="Amount to invest")],
    currency: Annotated[str, Query(pattern="^[A-Z]{3}$")] = "INR",
    horizon_years: Annotated[int, Query(ge=1, le=10)] = 3,
    risk: Risk = "balanced",
    window: Annotated[int, Query(ge=250, le=2520)] = 504,
    paths: Annotated[int, Query(ge=200, le=5000)] = 2000,
    seed: Annotated[int, Query(ge=0)] = 0,
) -> RecommendationOut:
    return service.recommend(
        amount=amount,
        currency=currency,
        horizon_years=horizon_years,
        risk_level=risk,
        window=window,
        paths=paths,
        seed=seed,
    )


@router.get("/assessment", response_model=AssessmentOut)
def get_assessment(
    service: Annotated[AdvisorService, Depends(get_service)],
    asset_ids: Annotated[list[uuid.UUID], Query(min_length=1, max_length=20)],
    capital: Annotated[float, Query(gt=0, le=1e12, description="Money available to invest")],
    currency: Annotated[str, Query(pattern="^[A-Z]{3}$")] = "INR",
    horizon_years: Annotated[int, Query(ge=1, le=10)] = 3,
    risk: Risk = "balanced",
    window: Annotated[int, Query(ge=250, le=2520)] = 504,
    paths: Annotated[int, Query(ge=200, le=5000)] = 2000,
    seed: Annotated[int, Query(ge=0)] = 0,
) -> AssessmentOut:
    return service.assess(
        asset_ids=list(dict.fromkeys(asset_ids)),
        capital=capital,
        currency=currency,
        horizon_years=horizon_years,
        risk_level=risk,
        window=window,
        paths=paths,
        seed=seed,
    )
