"""Application factory: `uvicorn app.main:create_app --factory` (D7 §2)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core import health
from app.core.config import Settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    app.state.health_engine.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    app = FastAPI(
        title="Personal Finance Management System API", version="0.1.0", lifespan=lifespan
    )
    app.state.settings = settings
    app.state.health_engine = health.create_health_engine(settings)
    app.include_router(health.router)
    return app
