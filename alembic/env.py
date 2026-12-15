"""Alembic environment (ADR-0012, D6 §4.7).

The URL is read from PFMS_DATABASE_URL only; the full application Settings are not loaded,
so the migration job needs no application secrets. Tests pass an open connection in
`config.attributes["connection"]` instead.

Importing every model module here is the model registry that `alembic check` compares the
migrations against (D7 §6; ADR-0019 exception E5).
"""

import os
from logging.config import fileConfig

from sqlalchemy import Connection, create_engine, pool

import app.accounts.models
import app.auth.models
import app.budgets.models
import app.categories.models
import app.core.rate_limit
import app.ledger.models
import app.transfers.models  # noqa: F401
from alembic import context
from app.core.config import psycopg_url
from app.core.db import Base

target_metadata = Base.metadata


def _run(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connection = context.config.attributes.get("connection")
    if connection is not None:
        _run(connection)
        return
    if context.config.config_file_name:
        # CLI run: show progress on stderr. Never in tests, whose logging is captured.
        fileConfig(context.config.config_file_name, disable_existing_loggers=False)
    url = os.environ.get("PFMS_DATABASE_URL")
    if not url:
        raise SystemExit("PFMS_DATABASE_URL is not set")
    engine = create_engine(psycopg_url(url), poolclass=pool.NullPool, hide_parameters=True)
    try:
        with engine.connect() as conn:
            _run(conn)
    finally:
        engine.dispose()


if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported; run against a database.")
run_migrations_online()
