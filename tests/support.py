"""Helpers shared by the test modules (plain functions; fixtures live in conftest.py)."""

import os
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import Connection, Engine, text

from alembic import command
from app.core.config import Settings
from app.core.security import KeyRing, issue_access_token

TEST_DATABASE_URL = os.environ.get("PFMS_TEST_DATABASE_URL")

# Port 1 has no listener: an app built with it starts without a database (T-CFG-2).
UNREACHABLE_DATABASE_URL = "postgresql+psycopg://pfms:unused_pw@127.0.0.1:1/pfms"


TEST_BLOCKLIST = Path(__file__).parent / "fixtures" / "breached-passwords.txt"
TEST_RL_KEY = "test-only-rate-limit-hmac-key-of-32-bytes"
TEST_JWT_KID = "test1"
TEST_JWT_KEY = "test-only-jwt-signing-key-of-32-bytes-or-more"


def make_settings(database_url: str = UNREACHABLE_DATABASE_URL, **values: Any) -> Settings:
    """Test-only settings with throw-away values (D8 §4 `settings`)."""
    values.setdefault("environment", "test")
    values.setdefault("jwt_current_kid", TEST_JWT_KID)
    values.setdefault("jwt_current_key", SecretStr(TEST_JWT_KEY))
    values.setdefault("blocklist_path", TEST_BLOCKLIST)
    values.setdefault("rl_key_current", SecretStr(TEST_RL_KEY))
    # Cheap Argon2 for speed; the production floor (DR-35) is tested in test_config.
    if values["environment"] != "production":
        values.setdefault("argon2_memory_kib", 1024)
        values.setdefault("argon2_time_cost", 1)
    else:  # production refuses the in-memory sender; nothing is sent in these tests
        values.setdefault("email_backend", "smtp")
        values.setdefault("smtp_host", "smtp.example.com")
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


def insert_user(
    connection: Connection, *, default_currency: str = "EGP", time_zone: str = "UTC"
) -> uuid.UUID:
    """A user row written directly (the registration endpoint comes later)."""
    user_id = connection.execute(
        text(
            "INSERT INTO users (email, password_hash, full_name, default_currency, time_zone) "
            "VALUES (:email, 'not-a-real-hash', 'Test User', :currency, :tz) RETURNING id"
        ),
        {
            "email": f"{uuid.uuid4().hex}@example.test",
            "currency": default_currency,
            "tz": time_zone,
        },
    ).scalar_one()
    assert isinstance(user_id, uuid.UUID)
    return user_id


def access_token(user_id: uuid.UUID, now: datetime | None = None) -> str:
    """A valid access token signed with the test key ring of `make_settings()`."""
    ring = KeyRing.from_settings(make_settings())
    return issue_access_token(ring, user_id, now or datetime.now(UTC))


def bearer(user_id: uuid.UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {access_token(user_id)}"}
