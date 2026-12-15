"""ADR-0021 S1 and S2 are committed before the error, the background task commits its token
before it sends (ADR-0028 item 2), and account deletion commits its counter cleanup with the
user delete (ADR-0023 item 10). Real commits, checked through a separate connection."""

import re
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.core.email import InMemoryEmailSender
from app.core.rate_limit import RateLimiter
from app.main import create_app
from tests.support import make_settings

pytestmark = pytest.mark.commit

PASSWORD = "a long and unusual passphrase"


@pytest.fixture
def signed_up(database_url: str, db_engine: Engine) -> Iterator[tuple[TestClient, str]]:
    email = f"{uuid.uuid4().hex}@example.com"
    settings = make_settings(database_url)
    limiter = RateLimiter.from_settings(settings)
    with TestClient(create_app(settings)) as test_client:
        response = test_client.post(
            "/api/v1/auth/register", json={"email": email, "password": PASSWORD, "full_name": "S"}
        )
        assert response.status_code == 201
        try:
            yield test_client, email
        finally:
            with db_engine.begin() as connection:
                connection.execute(text("DELETE FROM users WHERE email = :e"), {"e": email})
                for scope in ("sign_in", "reset_request", "reset_complete"):
                    connection.execute(
                        text("DELETE FROM rate_limit_counters WHERE subject = :s"),
                        {"s": limiter.subject(1, scope, email)},
                    )
                connection.execute(
                    text("DELETE FROM rate_limit_counters WHERE scope = 'reset_complete_ip'")
                )


def committed(db_engine: Engine, sql: str, email: str) -> int:
    with db_engine.connect() as connection:
        return int(connection.execute(text(sql), {"e": email}).scalar_one())


def subject_count(db_engine: Engine, scope: str, email: str) -> int:
    limiter = RateLimiter.from_settings(make_settings())
    with db_engine.connect() as connection:
        return int(
            connection.execute(
                text("SELECT coalesce(sum(count), 0) FROM rate_limit_counters WHERE subject = :s"),
                {"s": limiter.subject(1, scope, email)},
            ).scalar_one()
        )


def test_s1_failed_sign_in_is_committed_before_the_401(
    signed_up: tuple[TestClient, str], db_engine: Engine
) -> None:
    client, email = signed_up

    response = client.post("/api/v1/auth/sign-in", json={"email": email, "password": "x" * 20})

    assert response.status_code == 401
    assert subject_count(db_engine, "sign_in", email) == 1


def test_reset_token_committed_then_s2_then_success(
    signed_up: tuple[TestClient, str], db_engine: Engine
) -> None:
    client, email = signed_up
    outbox: InMemoryEmailSender = client.app.state.email_sender  # type: ignore[attr-defined]

    assert (
        client.post("/api/v1/auth/password-reset/request", json={"email": email}).status_code == 202
    )
    stored = committed(
        db_engine,
        "SELECT count(*) FROM password_reset_tokens t JOIN users u ON u.id = t.user_id "
        "WHERE u.email = :e",
        email,
    )
    assert stored == 1 and len(outbox.sent) == 1
    token = re.search(r"Reset token: (\S+)", outbox.sent[0].get_content()).group(1)  # type: ignore[union-attr]

    weak = client.post(
        "/api/v1/auth/password-reset/complete", json={"token": token, "new_password": "short"}
    )
    assert weak.status_code == 422
    assert subject_count(db_engine, "reset_complete", email) == 1  # S2 committed before the 422

    done = client.post(
        "/api/v1/auth/password-reset/complete",
        json={"token": token, "new_password": "a brand new long passphrase"},
    )
    assert done.status_code == 204
    assert subject_count(db_engine, "reset_complete", email) == 1  # success adds nothing


def test_deletion_commits_user_and_counter_removal(
    signed_up: tuple[TestClient, str], db_engine: Engine
) -> None:
    client, email = signed_up
    client.post("/api/v1/auth/sign-in", json={"email": email, "password": "x" * 20})
    access = client.post(
        "/api/v1/auth/sign-in", json={"email": email, "password": PASSWORD}
    ).json()["access_token"]

    response = client.post(
        "/api/v1/users/me/deletion",
        json={"password": PASSWORD},
        headers={"Authorization": f"Bearer {access}"},
    )

    assert response.status_code == 204
    assert committed(db_engine, "SELECT count(*) FROM users WHERE email = :e", email) == 0
    assert subject_count(db_engine, "sign_in", email) == 0
