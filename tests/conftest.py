"""Shared fixtures (D8 §4) for the infrastructure tests and every later feature task.

Database: real PostgreSQL 16 through PFMS_TEST_DATABASE_URL (ADR-0013). Without it, database
tests skip locally with a clear reason; in CI (CI=true) the run stops instead, so a database
test can never be skipped there (D8 §7).
"""

import json
import logging
import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, create_engine, event, text
from sqlalchemy.orm import Session

from app.core.db import get_background_sessions, get_session
from app.core.logging import JsonFormatter
from app.main import create_app
from tests.support import TEST_DATABASE_URL, bearer, insert_user, make_settings, migrate


def pytest_configure(config: pytest.Config) -> None:
    if os.environ.get("CI") and not TEST_DATABASE_URL:
        raise pytest.UsageError(
            "PFMS_TEST_DATABASE_URL is not set: database tests must run in CI, never skip"
        )


@pytest.fixture(scope="session")
def migrated_database_url() -> str:
    """D8 §3.1 item 1: `alembic upgrade head` once per session, seed included."""
    if TEST_DATABASE_URL is None:
        pytest.skip("PFMS_TEST_DATABASE_URL not set (start the Compose db service)")
    engine = create_engine(TEST_DATABASE_URL)
    try:
        migrate(engine)
    finally:
        engine.dispose()
    return TEST_DATABASE_URL


@pytest.fixture
def database_url(migrated_database_url: str) -> str:
    return migrated_database_url


@pytest.fixture
def app() -> FastAPI:
    """An app with no reachable database, for HTTP behaviour that never touches it."""
    return create_app(make_settings())


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


class CapturedLogs(list[dict[str, Any]]):
    """Every record emitted during the test, as the JSON object the app would print."""

    def events(self, event: str) -> list[dict[str, Any]]:
        return [entry for entry in self if entry["event"] == event]

    def text(self) -> str:
        return "\n".join(json.dumps(entry) for entry in self)


_TEST_CLIENT_LOGGERS = {"httpx2", "httpcore"}


class _CaptureHandler(logging.Handler):
    def __init__(self, sink: CapturedLogs) -> None:
        super().__init__(level=logging.DEBUG)
        self.sink = sink
        self.setFormatter(JsonFormatter())

    def emit(self, record: logging.LogRecord) -> None:
        if record.name.split(".")[0] in _TEST_CLIENT_LOGGERS:
            return  # the test client's own request lines are not application output
        self.sink.append(json.loads(self.format(record)))


@pytest.fixture
def captured_logs() -> Iterator[CapturedLogs]:
    """D8 §4 `captured_logs`: the formatted output of every logger.

    `create_app` sets the root level from PFMS_LOG_LEVEL; a test that needs DEBUG records
    builds its app with log_level="DEBUG".
    """
    sink = CapturedLogs()
    handler = _CaptureHandler(sink)
    root = logging.getLogger()
    root.addHandler(handler)
    try:
        yield sink
    finally:
        root.removeHandler(handler)


# Database fixtures.


@pytest.fixture
def db_engine(database_url: str) -> Iterator[Engine]:
    """A plain engine for test set-up and checks, separate from the app's engine."""
    engine = create_engine(database_url)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def db_connection(db_engine: Engine) -> Iterator[Connection]:
    """D8 §3.1: one connection and an outer transaction, rolled back at teardown."""
    with db_engine.connect() as connection:
        outer = connection.begin()
        try:
            yield connection
        finally:
            outer.rollback()


@pytest.fixture
def rollback_session(db_connection: Connection) -> Iterator[Session]:
    """A Session joined to the outer transaction: the helper's commit() only releases a
    savepoint (join_transaction_mode="create_savepoint"), so nothing persists."""
    with Session(
        bind=db_connection, join_transaction_mode="create_savepoint", expire_on_commit=False
    ) as session:
        yield session


@pytest.fixture
def rollback_app(database_url: str, rollback_session: Session) -> FastAPI:
    """An app whose request Session is `rollback_session` (D8 §3.1 `api` and `db` groups)."""
    app = create_app(make_settings(database_url))

    def session_override() -> Iterator[Session]:
        try:
            yield rollback_session
        finally:
            # Like get_session closing at request end: whatever the request left uncommitted
            # (a read after its commit, say) is rolled back, here only to its savepoint.
            rollback_session.rollback()

    @contextmanager
    def background_override() -> Iterator[Session]:
        yield rollback_session  # background tasks join the same rolled-back transaction

    app.dependency_overrides[get_session] = session_override
    app.dependency_overrides[get_background_sessions] = lambda: background_override
    return app


@pytest.fixture
def user_id(db_connection: Connection) -> uuid.UUID:
    """A user inside the rolled-back test transaction."""
    return insert_user(db_connection)


@pytest.fixture
def user_client(rollback_app: FastAPI, user_id: uuid.UUID) -> Iterator[TestClient]:
    """A client authenticated as `user_id`, on the rollback-isolated app."""
    with TestClient(rollback_app, raise_server_exceptions=False, headers=bearer(user_id)) as c:
        yield c


class StatementLog(list[str]):
    """D8 §3.2: SQL statements in execution order (parameter values are never recorded)."""

    def matching(self, fragment: str) -> list[str]:
        return [statement for statement in self if fragment in statement]


@pytest.fixture
def statement_log(db_connection: Connection) -> Iterator[StatementLog]:
    log = StatementLog()

    def record(_conn: Any, _cursor: Any, statement: str, *_: Any) -> None:
        if "SAVEPOINT" not in statement:  # the rollback fixture's own mechanics
            log.append(" ".join(statement.split()))

    event.listen(db_connection, "before_cursor_execute", record)
    try:
        yield log
    finally:
        event.remove(db_connection, "before_cursor_execute", record)


@pytest.fixture
def scratch_table(db_engine: Engine) -> Iterator[str]:
    """A committed table unique to the test, with a named unique constraint, dropped
    afterwards: infrastructure tests use it so they never depend on a feature table."""
    name = f"t3_scratch_{uuid.uuid4().hex[:12]}"
    with db_engine.begin() as connection:
        connection.execute(
            text(
                f"CREATE TABLE {name} (id integer PRIMARY KEY, label text NOT NULL, "
                f"CONSTRAINT uq_{name}_label UNIQUE (label))"
            )
        )
    try:
        yield name
    finally:
        with db_engine.begin() as connection:
            connection.execute(text(f"DROP TABLE IF EXISTS {name}"))
