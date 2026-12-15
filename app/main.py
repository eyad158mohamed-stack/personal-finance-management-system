"""Application factory: `uvicorn app.main:create_app --factory` (D7 §2).

Startup (D6 §2.3): load and validate settings (a failure stops the process), configure JSON
logging, build the middleware stack and error handlers, and create both engines without
connecting (T-CFG-2). Shutdown disposes both engines.
"""

import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI

from app.accounts.router import router as accounts_router
from app.auth import password_policy
from app.auth.router import auth_router, users_router
from app.auth.service import Credentials
from app.budgets import service as budgets
from app.budgets.router import router as budgets_router
from app.categories.router import router as categories_router
from app.core import health
from app.core.clock import SystemClock
from app.core.config import Settings, load_settings
from app.core.currency import configure_currencies
from app.core.db import create_db_engine
from app.core.email import build_email_sender
from app.core.errors import install_error_handlers
from app.core.http import build_middleware, reject_unknown_query_parameters, require_json_body
from app.core.logging import configure_logging
from app.core.rate_limit import RateLimiter
from app.core.security import KeyRing, make_password_hasher
from app.ledger import service as ledger
from app.reports.router import router as reports_router
from app.transactions.router import router as transactions_router
from app.transfers.router import router as transfers_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    try:
        yield
    finally:
        try:
            app.state.engine.dispose()
        finally:
            app.state.health_engine.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    configure_logging(settings.log_level)
    configure_currencies(settings.currencies)  # D6 §2.3 step 2
    app = FastAPI(
        title="Personal Finance Management System API",
        version="0.1.0",
        lifespan=lifespan,
        middleware=build_middleware(settings),
        dependencies=[Depends(require_json_body), Depends(reject_unknown_query_parameters)],
    )
    install_error_handlers(app)
    app.state.settings = settings
    app.state.key_ring = KeyRing.from_settings(settings)  # D6 §2.3 step 4
    app.state.rate_limiter = RateLimiter.from_settings(settings)
    app.state.email_sender = build_email_sender(settings)
    # ADR-0018 item 3: the category reference holders, entries first, then budgets.
    app.state.category_references = (ledger.CategoryReferences(), budgets.CategoryReferences())
    hasher = make_password_hasher(settings)
    app.state.credentials = Credentials(  # D6 §3.2; ADR-0029 item 7: a bad file stops startup
        hasher=hasher,
        blocklist=password_policy.load_blocklist(settings.blocklist_path),
        dummy_hash=hasher.hash(secrets.token_urlsafe(32)),
    )
    app.state.clock = SystemClock()  # tests replace it with a FixedClock (NFR-TST-06)
    app.state.engine = create_db_engine(settings)
    app.state.health_engine = health.create_health_engine(settings)
    app.include_router(health.router)
    app.include_router(auth_router)
    app.include_router(users_router)
    app.include_router(accounts_router)
    app.include_router(categories_router)
    app.include_router(transactions_router)
    app.include_router(transfers_router)
    app.include_router(budgets_router)
    app.include_router(reports_router)
    return app
