from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.router import api_router
from app.api.wiring import wire_dependencies
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import add_request_logging, configure_logging
from app.database.health import check_database
from app.database.session import get_db


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.DEBUG)

    app = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        description="Multi-asset financial intelligence and portfolio optimization platform",
        debug=settings.DEBUG,
    )
    register_exception_handlers(app)
    if settings.cors_origins:
        # Bearer tokens travel in a header, so cookies (and credentialed CORS) are not needed.
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["GET", "POST", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
        )
    add_request_logging(app)
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)
    wire_dependencies(app)

    @app.get("/health", tags=["health"])
    def health() -> dict[str, str]:
        """Liveness: the process is up. Does not touch the database."""
        return {"status": "healthy", "application": settings.APP_NAME}

    @app.get("/health/ready", tags=["health"])
    def ready(db: Annotated[Session, Depends(get_db)]) -> JSONResponse:
        """Readiness: the database answers and its migrations match the code."""
        status = check_database(db)
        if not status.reachable:
            state, code = "database_unreachable", 503
        elif not status.migrations_applied:
            state, code = "migrations_pending", 503
        else:
            state, code = "ready", 200
        return JSONResponse(
            status_code=code,
            content={
                "status": state,
                "migration_revision": status.current_revision,
                "migration_head": status.head_revision,
            },
        )

    return app


app = create_app()
