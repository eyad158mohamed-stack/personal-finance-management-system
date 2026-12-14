"""ADR-0021 item 8 and C6: the reuse revocation (S3) is committed before the 401, so a
separate connection sees it. Real commits; the user is deleted afterwards (cascade)."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.main import create_app
from tests.support import make_settings

pytestmark = pytest.mark.commit

PASSWORD = "a long and unusual passphrase"


@pytest.fixture
def signed_up(database_url: str, db_engine: Engine) -> Iterator[tuple[TestClient, str]]:
    email = f"{uuid.uuid4().hex}@example.com"
    with TestClient(create_app(make_settings(database_url))) as test_client:
        assert (
            test_client.post(
                "/api/v1/auth/register",
                json={"email": email, "password": PASSWORD, "full_name": "S3"},
            ).status_code
            == 201
        )
        try:
            yield test_client, email
        finally:
            with db_engine.begin() as connection:
                connection.execute(text("DELETE FROM users WHERE email = :e"), {"e": email})


def test_s3_revocation_is_committed_before_the_401(
    signed_up: tuple[TestClient, str], db_engine: Engine
) -> None:
    client, email = signed_up
    pair = client.post("/api/v1/auth/sign-in", json={"email": email, "password": PASSWORD}).json()
    successor = client.post("/api/v1/auth/refresh", json={"refresh_token": pair["refresh_token"]})
    assert successor.status_code == 200

    replay = client.post("/api/v1/auth/refresh", json={"refresh_token": pair["refresh_token"]})

    assert replay.status_code == 401
    with db_engine.connect() as connection:
        revoked = connection.execute(
            text(
                "SELECT f.revoked_at FROM token_families f JOIN users u ON u.id = f.user_id "
                "WHERE u.email = :e"
            ),
            {"e": email},
        ).scalar_one()
        unused = connection.execute(
            text(
                "SELECT count(*) FROM refresh_tokens t JOIN token_families f ON f.id = t.family_id "
                "JOIN users u ON u.id = f.user_id WHERE u.email = :e AND t.used_at IS NULL"
            ),
            {"e": email},
        ).scalar_one()
    assert revoked is not None
    assert unused == 1  # the successor exists but is unusable through its revoked family
    assert (
        client.post(
            "/api/v1/auth/refresh", json={"refresh_token": successor.json()["refresh_token"]}
        ).status_code
        == 401
    )
