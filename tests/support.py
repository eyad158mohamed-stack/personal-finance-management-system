"""Helpers shared by the test modules (plain functions; fixtures live in conftest.py)."""

import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import Connection, Engine, text

from alembic import command
from app.core.config import Settings

TEST_DATABASE_URL = os.environ.get("PFMS_TEST_DATABASE_URL")

# Port 1 has no listener: an app built with it starts without a database (T-CFG-2).
UNREACHABLE_DATABASE_URL = "postgresql+psycopg://pfms:unused_pw@127.0.0.1:1/pfms"


def make_settings(database_url: str = UNREACHABLE_DATABASE_URL, **values: Any) -> Settings:
    """Test-only settings with throw-away values (D8 §4 `settings`)."""
    values.setdefault("environment", "test")
    return Settings(database_url=SecretStr(database_url), **values)


ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"


def alembic_config(connection: Connection) -> Config:
    """An Alembic config that runs on `connection` (alembic/env.py reads it from attributes)."""
    config = Config(str(ALEMBIC_INI))
    config.attributes["connection"] = connection
    return config


def migrate(engine: Engine, revision: str = "head") -> None:
    with engine.begin() as connection:
        command.upgrade(alembic_config(connection), revision)


def count_rows(engine: Engine, table: str) -> int:
    with engine.connect() as connection:
        # The table name comes from scratch_table, never from input.
        statement = text(f"SELECT count(*) FROM {table}")  # noqa: S608
        return int(connection.execute(statement).scalar_one())


def wait_until(predicate: Callable[[], bool], timeout: float = 10.0) -> None:
    """Poll a condition (a pg_locks query, typically) instead of sleeping a fixed time."""
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() > deadline:
            raise TimeoutError("condition not reached")
        time.sleep(0.02)
