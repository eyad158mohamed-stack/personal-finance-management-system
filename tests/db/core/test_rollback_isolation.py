"""D8 §3.1 rollback isolation: the fixture later feature tests rely on keeps every write,
including the helper's commit, inside one outer transaction that is rolled back."""

import uuid
from collections.abc import Iterator
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, text
from sqlalchemy.orm import Session

from app.core.db import get_session, transaction

pytestmark = pytest.mark.db


@pytest.fixture
def temp_table(db_connection: Connection) -> str:
    """Created inside the outer transaction, so it disappears with it."""
    name = f"t3_iso_{uuid.uuid4().hex[:10]}"
    db_connection.execute(text(f"CREATE TABLE {name} (id integer PRIMARY KEY)"))
    return name


@pytest.fixture
def client(rollback_app: FastAPI, temp_table: str) -> Iterator[TestClient]:
    @rollback_app.post("/iso/{row_id}")
    def write(row_id: int, session: Annotated[Session, Depends(get_session)]) -> None:
        with transaction(session):
            session.execute(text(f"INSERT INTO {temp_table} VALUES (:id)"), {"id": row_id})  # noqa: S608

    with TestClient(rollback_app) as test_client:
        yield test_client


def test_committed_request_is_visible_inside_the_test(
    client: TestClient, db_connection: Connection, temp_table: str
) -> None:
    assert client.post("/iso/1").status_code == 200
    assert client.post("/iso/2").status_code == 200

    rows = db_connection.execute(text(f"SELECT id FROM {temp_table} ORDER BY id")).scalars()  # noqa: S608
    assert list(rows) == [1, 2]


def test_nothing_is_visible_outside_the_outer_transaction(
    client: TestClient, db_engine: Engine, temp_table: str
) -> None:
    assert client.post("/iso/1").status_code == 200

    with db_engine.connect() as other:
        exists = other.execute(text("SELECT to_regclass(:name)"), {"name": temp_table}).scalar()
    assert exists is None  # neither the table nor the row was ever committed
