"""E-08 and E-09: the signed-in user's profile (FR-AUTH-06, ADR-0034, ADR-0033 r2)."""

import uuid
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from tests.conftest import StatementLog
from tests.support import bearer

pytestmark = pytest.mark.api

URL = "/api/v1/users/me"


def test_get_profile(user_client: TestClient, user_id: uuid.UUID) -> None:
    response = user_client.get(URL)

    assert response.status_code == 200
    assert response.json()["id"] == str(user_id)
    assert response.headers["cache-control"] == "no-store"
    assert "password_hash" not in response.json()


def test_update_profile(user_client: TestClient) -> None:
    response = user_client.patch(
        URL,
        json={"full_name": " New Name ", "default_currency": "usd", "time_zone": "Africa/Cairo"},
    )

    assert response.status_code == 200
    profile = response.json()
    assert (profile["full_name"], profile["default_currency"], profile["time_zone"]) == (
        "New Name",
        "USD",
        "Africa/Cairo",
    )
    assert user_client.get(URL).json() == profile


def test_role_and_status_are_discarded(
    user_client: TestClient, db_connection: Connection, user_id: uuid.UUID
) -> None:
    response = user_client.patch(
        URL, json={"role": "admin", "status": "inactive", "full_name": "X"}
    )

    assert response.status_code == 200
    row = db_connection.execute(
        text("SELECT role, status FROM users WHERE id = :i"), {"i": user_id}
    ).one()
    assert tuple(row) == ("user", "active")


@pytest.mark.parametrize(
    ("patch", "code"),
    [
        ({"default_currency": "JPY"}, "unsupported_currency"),
        ({"time_zone": "Mars/Base"}, "validation_error"),
        ({"full_name": ""}, "validation_error"),
        ({"full_name": None}, "validation_error"),
        ({"time_zone": None}, "validation_error"),
        ({"email": "new@example.com"}, "validation_error"),  # email cannot change (D5 note)
        ({"password": "whatever whatever"}, "validation_error"),
    ],
)
def test_update_validation(user_client: TestClient, patch: dict[str, Any], code: str) -> None:
    response = user_client.patch(URL, json=patch)

    assert response.status_code == 422
    assert response.json()["code"] == code


def test_t_upd_1_profile_statements(
    user_client: TestClient,
    db_connection: Connection,
    user_id: uuid.UUID,
    statement_log: StatementLog,
) -> None:
    """(a) changed value, (b) same value: one UPDATE with only that column plus updated_at;
    (c) empty body: no UPDATE and updated_at unchanged (DR-05). E-09 is A-R: no user lock
    before the UPDATE (ADR-0024 item 2)."""
    for _ in range(2):
        statement_log.clear()
        assert user_client.patch(URL, json={"time_zone": "Africa/Cairo"}).status_code == 200
        (update,) = statement_log.matching("UPDATE users")
        assert "SET time_zone=" in update and "updated_at=now()" in update
        assert "full_name" not in update.split("RETURNING")[0]
        assert not any("FOR " in s for s in statement_log.matching("FROM users"))

    def updated_at() -> object:
        return db_connection.execute(
            text("SELECT updated_at FROM users WHERE id = :i"), {"i": user_id}
        ).scalar_one()

    before = updated_at()
    statement_log.clear()
    assert user_client.patch(URL, json={}).json()["time_zone"] == "Africa/Cairo"
    assert statement_log.matching("UPDATE") == []
    assert updated_at() == before


def test_profile_needs_a_valid_token_for_a_live_user(rollback_app: FastAPI) -> None:
    with TestClient(rollback_app, raise_server_exceptions=False) as anon:
        assert anon.get(URL).status_code == 401
    with TestClient(rollback_app, headers=bearer(uuid.uuid4())) as ghost:
        for response in (ghost.get(URL), ghost.patch(URL, json={"full_name": "X"})):
            assert response.status_code == 401
            assert response.json()["code"] == "authentication_failed"
