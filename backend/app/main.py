import hmac
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy.orm import Session

from app.api.router import api_router
from app.api.wiring import wire_dependencies
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import add_request_logging, configure_logging
from app.core.metrics import metrics
from app.core.security_headers import add_security_headers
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
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url="/redoc" if settings.docs_enabled else None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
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
    add_security_headers(app)
    add_request_logging(app, api_prefix=settings.API_V1_PREFIX)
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

    if settings.METRICS_ENABLED:

        @app.get("/metrics", tags=["health"], include_in_schema=False)
        def metrics_endpoint(request: Request) -> PlainTextResponse:
            """Request counts and latency per route, in Prometheus text format."""
            token = settings.METRICS_TOKEN
            if token:
                supplied = request.headers.get("Authorization", "")
                if not hmac.compare_digest(supplied, f"Bearer {token}"):
                    return PlainTextResponse("Unauthorized", status_code=401)
            return PlainTextResponse(
                metrics.render(), media_type="text/plain; version=0.0.4; charset=utf-8"
            )

    return app


app = create_app()
