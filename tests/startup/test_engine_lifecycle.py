"""Engine lifecycle against real PostgreSQL (ADR-0002, ADR-0020, D6 §2.3, §4.1, DR-33)."""

import uuid
from collections.abc import Iterator
from typing import Annotated, Any

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, event, text
from sqlalchemy import exc as sa_exc
from sqlalchemy.orm import Session

from app.core.db import create_db_engine, get_session
from app.main import create_app
from tests.support import UNREACHABLE_DATABASE_URL, make_settings, wait_until

pytestmark = pytest.mark.startup


def tag_connections(engine: Engine, name: str) -> None:
    """Name each new connection so pg_stat_activity shows which engine opened it."""

    @event.listens_for(engine, "connect")
    def set_name(dbapi_connection: Any, _record: Any) -> None:
        with dbapi_connection.cursor() as cursor:
            cursor.execute(f"SET application_name = '{name}'")
        dbapi_connection.commit()


def backends(db_engine: Engine, name: str) -> int:
    with db_engine.connect() as probe:
        return int(
            probe.execute(
                text("SELECT count(*) FROM pg_stat_activity WHERE application_name = :name"),
                {"name": name},
            ).scalar_one()
        )


def db_app(database_url: str, **settings: Any) -> FastAPI:
    router = APIRouter()

    @router.get("/db")
    def use_db(session: Annotated[Session, Depends(get_session)]) -> dict[str, str]:
        level = session.execute(text("SHOW transaction_isolation")).scalar_one()
        return {"isolation": str(level)}

    app = create_app(make_settings(database_url, **settings))
    app.include_router(router)
    return app


@pytest.fixture
def tag() -> str:
    return f"pfms_t3_{uuid.uuid4().hex[:10]}"


def test_create_app_opens_no_connection(database_url: str, db_engine: Engine, tag: str) -> None:
    app = db_app(database_url)
    tag_connections(app.state.engine, tag)
    tag_connections(app.state.health_engine, tag)

    assert app.state.engine.pool.checkedout() == 0
    assert backends(db_engine, tag) == 0
    app.state.engine.dispose()
    app.state.health_engine.dispose()


def test_engine_settings(database_url: str) -> None:
    engine = create_db_engine(make_settings(database_url, db_pool_size=7, db_max_overflow=3))
    try:
        assert engine.pool.size() == 7  # type: ignore[attr-defined]
        assert engine.pool._max_overflow == 3  # type: ignore[attr-defined]
        assert engine.pool._pre_ping is True
        assert engine.hide_parameters is True
        assert "pfms_dev_only" not in repr(engine)
        assert "pfms_dev_only" not in str(engine.url)
    finally:
        engine.dispose()


def test_requests_run_in_read_committed(database_url: str) -> None:
    with TestClient(db_app(database_url)) as client:
        assert client.get("/db").json() == {"isolation": "read committed"}


def test_shutdown_disposes_both_engines_and_leaves_no_backend(
    database_url: str, db_engine: Engine, tag: str
) -> None:
    app = db_app(database_url)
    tag_connections(app.state.engine, tag)
    tag_connections(app.state.health_engine, tag)

    with TestClient(app) as client:
        assert client.get("/db").status_code == 200
        assert client.get("/health/ready").status_code == 200
        assert backends(db_engine, tag) == 1  # the pooled one; NullPool closed the readiness one

    wait_until(lambda: backends(db_engine, tag) == 0)
    assert app.state.engine.pool.checkedin() == 0


def test_shutdown_disposes_the_health_engine_even_if_the_main_dispose_fails(
    database_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = db_app(database_url)
    disposed: list[str] = []

    def failing_dispose(*_args: Any, **_kwargs: Any) -> None:
        raise RuntimeError("dispose failed")

    monkeypatch.setattr(app.state.engine, "dispose", failing_dispose)
    monkeypatch.setattr(app.state.health_engine, "dispose", lambda: disposed.append("health"))

    with pytest.raises(RuntimeError), TestClient(app):
        pass

    assert disposed == ["health"]


def test_request_session_returns_its_connection(database_url: str) -> None:
    app = db_app(database_url)
    with TestClient(app) as client:
        for _ in range(5):
            assert client.get("/db").status_code == 200
        assert app.state.engine.pool.checkedout() == 0


def test_pre_ping_replaces_a_connection_the_server_closed(
    database_url: str, db_engine: Engine, tag: str
) -> None:
    app = db_app(database_url)
    tag_connections(app.state.engine, tag)
    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.get("/db").status_code == 200
        with db_engine.connect() as admin:
            admin.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE application_name = :name"
                ),
                {"name": tag},
            )
        wait_until(lambda: backends(db_engine, tag) == 0)

        assert client.get("/db").status_code == 200


def test_pool_limit_is_size_plus_overflow(database_url: str) -> None:
    engine = create_db_engine(make_settings(database_url, db_pool_size=2, db_max_overflow=1))
    engine.pool._timeout = 0.5  # type: ignore[attr-defined]  # test only: fail fast
    held: list[Connection] = []
    try:
        for _ in range(3):
            held.append(engine.connect())
        with pytest.raises(sa_exc.TimeoutError):
            engine.connect()
    finally:
        for connection in held:
            connection.close()
        engine.dispose()


@pytest.fixture
def unreachable_client() -> Iterator[TestClient]:
    with TestClient(db_app(UNREACHABLE_DATABASE_URL), raise_server_exceptions=False) as client:
        yield client


def test_database_outage_is_a_generic_500_without_details(unreachable_client: TestClient) -> None:
    response = unreachable_client.get("/db")

    assert response.status_code == 500
    assert response.json()["code"] == "internal_error"
    for leaked in ("127.0.0.1", "unused_pw", "psycopg", "onnection"):
        assert leaked not in response.text
