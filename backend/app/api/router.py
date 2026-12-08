from fastapi import APIRouter, Depends

from app.modules.auth.dependencies import get_current_user
from app.modules.auth.router import router as auth_router
from app.modules.market_data.router import router as market_data_router

api_router = APIRouter()

# Authentication itself is public (register, login); /auth/me guards itself.
api_router.include_router(auth_router)

# Authentication is applied here so feature modules never import the auth module.
api_router.include_router(market_data_router, dependencies=[Depends(get_current_user)])

# Add module routers here as they are implemented.
