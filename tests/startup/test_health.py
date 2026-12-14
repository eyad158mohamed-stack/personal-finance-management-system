import os
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.main import create_app

pytestmark = pytest.mark.startup

# Port 1 has no listener: the app must start and stay live with no database (T-CFG-2).
UNREACHABLE_DATABASE_URL = "postgresql+psycopg://pfms:unused@127.0.0.1:1/pfms"

# Real PostgreSQL for the readiness success path; no stub (ADR-0013 allows only clock and
# email doubles). Skipped when unset; CI job 3 (later task) provides it.
TEST_DATABASE_URL = os.environ.get("PFMS_TEST_DATABASE_URL")


def make_settings(database_url: str) -> Settings:
    return Settings(environment="test", database_url=SecretStr(database_url))


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(make_settings(UNREACHABLE_DATABASE_URL)))


def test_e45_health_live_returns_ok_without_database(client: TestClient) -> None:
    response = client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_t_cfg_2_health_ready_returns_503_when_database_unreachable(client: TestClient) -> None:
    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "database": "unavailable"}


@pytest.mark.skipif(TEST_DATABASE_URL is None, reason="PFMS_TEST_DATABASE_URL not set")
def test_e46_health_ready_returns_200_when_postgresql_responds() -> None:
    assert TEST_DATABASE_URL is not None
    with TestClient(create_app(make_settings(TEST_DATABASE_URL))) as client:
        response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_e46_health_ready_failure_exposes_no_connection_details() -> None:
    url = "postgresql+psycopg://leak_user:leak_s3cret@127.0.0.1:1/leak_db"
    client = TestClient(create_app(make_settings(url)))

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "database": "unavailable"}
    for detail in ("leak_user", "leak_s3cret", "leak_db", "127.0.0.1", "psycopg", "postgresql"):
        assert detail not in response.text


def test_health_engine_is_disposed_on_shutdown(monkeypatch: pytest.MonkeyPatch) -> None:
    app = create_app(make_settings(UNREACHABLE_DATABASE_URL))
    engine = app.state.health_engine
    dispose = engine.dispose
    calls: list[int] = []

    def spy(*args: Any, **kwargs: Any) -> None:
        calls.append(1)
        dispose(*args, **kwargs)

    monkeypatch.setattr(engine, "dispose", spy)

    with TestClient(app) as client:
        assert client.get("/health/live").status_code == 200
        assert calls == []

    assert calls == [1]
    assert app.state.health_engine is engine
