"""Liveness and readiness endpoints (D5 E-45, E-46; D6 §10; DR-13)."""

import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

from app.core.config import Settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/health", tags=["health"])

_UNAVAILABLE = {"status": "unavailable", "database": "unavailable"}


def create_health_engine(settings: Settings) -> Engine:
    """Build the readiness engine once per app; it does not connect until a probe runs.

    NullPool: every probe opens and closes its own short connection (D6 §10), so a probe
    checks real reachability and never holds a pooled connection between probes.
    """
    return create_engine(
        settings.database_url.get_secret_value(),
        poolclass=NullPool,
        connect_args={"connect_timeout": 2, "options": "-c statement_timeout=2000"},
    )


@router.get("/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready", responses={503: {"description": "Database unavailable"}})
def ready(request: Request) -> JSONResponse:
    engine: Engine = request.app.state.health_engine
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        logger.warning("health.db_unavailable")
        return JSONResponse(status_code=503, content=_UNAVAILABLE)
    return JSONResponse({"status": "ok", "database": "ok"})
