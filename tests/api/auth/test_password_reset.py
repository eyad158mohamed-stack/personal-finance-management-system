"""E-06 reset request, E-07 reset completion, E-11 account deletion (FR-AUTH-08, 09, AC-13,
SEC-AUTH-04, 06, 07; ADR-0011, ADR-0017, ADR-0023 items 10 to 12, ADR-0028)."""

import re
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.auth.reset_service import deliver_reset
from app.core.clock import FixedClock
from app.core.db import get_background_sessions
from app.core.email import InMemoryEmailSender
from tests.conftest import CapturedLogs

pytestmark = pytest.mark.api

EMAIL = "eyad@example.com"
PASSWORD = "a long and unusual passphrase"
NEW_PASSWORD = "another long passphrase entirely"
START = datetime.now(UTC)
ACCEPTED = {"detail": "If the email is registered, a reset message will be sent."}


@pytest.fixture
def clock(rollback_app: FastAPI) -> FixedClock:
    fixed = FixedClock(START)
    rollback_app.state.clock = fixed
    return fixed


@pytest.fixture
def outbox(rollback_app: FastAPI) -> InMemoryEmailSender:
    sender: InMemoryEmailSender = rollback_app.state.email_sender
    return sender


@pytest.fixture
def anon(rollback_app: FastAPI, clock: FixedClock) -> Iterator[TestClient]:
    with TestClient(rollback_app, raise_server_exceptions=False) as client:
        response = client.post(
            "/api/v1/auth/register",
            json={"email": EMAIL, "password": PASSWORD, "full_name": "Eyad"},
        )
        assert response.status_code == 201
        yield client


def request_reset(client: TestClient, email: str = EMAIL) -> Any:
    return client.post("/api/v1/auth/password-reset/request", json={"email": email})


def complete(client: TestClient, token: str, password: str = NEW_PASSWORD) -> Any:
    return client.post(
        "/api/v1/auth/password-reset/complete", json={"token": token, "new_password": password}
    )


def sign_in(client: TestClient, password: str) -> Any:
    return client.post("/api/v1/auth/sign-in", json={"email": EMAIL, "password": password})


def sent_token(outbox: InMemoryEmailSender) -> str:
    match = re.search(r"Reset token: (\S+)", outbox.sent[-1].get_content())
    assert match is not None
    return match.group(1)


def counters(connection: Connection) -> dict[str, int]:
    rows = connection.execute(text("SELECT scope, sum(count) FROM rate_limit_counters GROUP BY 1"))
    return {scope: int(total) for scope, total in rows}


# E-06


def test_request_sends_a_token_and_answers_the_same_for_everyone(
    anon: TestClient, outbox: InMemoryEmailSender, db_connection: Connection
) -> None:
    known = request_reset(anon)
    unknown = request_reset(anon, "nobody@example.com")

    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json() == ACCEPTED
    assert known.headers["cache-control"] == "no-store"
    assert len(outbox.sent) == 1  # only the registered email gets a message
    message = outbox.sent[0]
    assert message["To"] == EMAIL
    assert message["Subject"] == "Reset your PFMS password"
    token = sent_token(outbox)
    assert len(token) == 43
    assert token not in known.text
    stored = db_connection.execute(text("SELECT token_hash FROM password_reset_tokens")).scalar()
    assert stored is not None and len(stored) == 32
    assert counters(db_connection) == {"reset_request": 2}


def test_link_puts_the_token_in_the_fragment(
    rollback_app: FastAPI, anon: TestClient, outbox: InMemoryEmailSender
) -> None:
    """DR-32: a fragment never reaches servers or proxy logs."""
    rollback_app.state.settings = rollback_app.state.settings.model_copy(
        update={"password_reset_url": "https://app.example.com/reset"}
    )
    request_reset(anon)

    token = sent_token(outbox)
    assert f"https://app.example.com/reset#token={token}" in outbox.sent[-1].get_content()


def test_a_new_request_replaces_the_previous_token(
    anon: TestClient, outbox: InMemoryEmailSender, db_connection: Connection
) -> None:
    request_reset(anon)
    first = sent_token(outbox)
    request_reset(anon)
    second = sent_token(outbox)

    assert db_connection.execute(text("SELECT count(*) FROM password_reset_tokens")).scalar() == 1
    assert complete(anon, first).status_code == 422
    assert complete(anon, second).status_code == 204


def test_request_is_limited_per_email(anon: TestClient, db_connection: Connection) -> None:
    for _ in range(3):
        assert request_reset(anon, "nobody@example.com").status_code == 202

    blocked = request_reset(anon, " Nobody@Example.com")

    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) >= 1
    assert counters(db_connection) == {"reset_request": 3}  # the 429 wrote nothing
    assert request_reset(anon).status_code == 202


def test_delivery_failure_is_logged_without_secrets(
    rollback_app: FastAPI, anon: TestClient, captured_logs: CapturedLogs
) -> None:
    class Broken:
        def send(self, to: str, subject: str, body: str) -> None:
            raise ConnectionError(body)

    rollback_app.state.email_sender = Broken()

    assert request_reset(anon).status_code == 202

    (failure,) = captured_logs.events("auth.reset_delivery_failed")
    assert failure["error_type"] == "ConnectionError"
    assert EMAIL not in captured_logs.text() and "Reset token" not in captured_logs.text()


def test_delivery_to_a_deleted_user_does_nothing(
    rollback_app: FastAPI, anon: TestClient, outbox: InMemoryEmailSender, db_connection: Connection
) -> None:
    """ADR-0028 item 2: the user is gone by the time the task runs."""
    opener = rollback_app.dependency_overrides[get_background_sessions]()

    deliver_reset(opener, outbox, None, uuid.uuid4(), START)

    assert outbox.sent == []
    assert db_connection.execute(text("SELECT count(*) FROM password_reset_tokens")).scalar() == 0


# E-07


def test_completion_sets_the_password_and_ends_every_session(
    anon: TestClient, outbox: InMemoryEmailSender, db_connection: Connection
) -> None:
    refresh_token = sign_in(anon, PASSWORD).json()["refresh_token"]
    request_reset(anon)

    response = complete(anon, sent_token(outbox))

    assert response.status_code == 204
    assert response.headers["cache-control"] == "no-store"
    assert sign_in(anon, PASSWORD).status_code == 401
    assert sign_in(anon, NEW_PASSWORD).status_code == 200
    refreshed = anon.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
    assert refreshed.status_code == 401  # SEC-AUTH-06: every family revoked
    assert db_connection.execute(text("SELECT count(*) FROM password_reset_tokens")).scalar() == 0
    assert counters(db_connection) == {"reset_request": 1, "sign_in": 1}  # (e) success: none


def test_a_token_is_single_use(anon: TestClient, outbox: InMemoryEmailSender) -> None:
    request_reset(anon)
    token = sent_token(outbox)
    assert complete(anon, token).status_code == 204

    again = complete(anon, token, "a third quite long passphrase")

    assert again.status_code == 422
    assert again.json()["code"] == "reset_token_invalid"


def test_unknown_token_counts_only_the_ip(anon: TestClient, db_connection: Connection) -> None:
    """ADR-0023 item 12: no row, no account; only reset_complete_ip applies."""
    response = complete(anon, "not-a-real-token")

    assert response.status_code == 422
    assert response.json()["code"] == "reset_token_invalid"
    assert counters(db_connection) == {"reset_complete_ip": 1}


def test_expired_token_counts_both(
    anon: TestClient, clock: FixedClock, outbox: InMemoryEmailSender, db_connection: Connection
) -> None:
    """An expired row still identifies its account (ADR-0023 item 12)."""
    request_reset(anon)
    clock.advance(timedelta(minutes=30))

    response = complete(anon, sent_token(outbox))

    assert response.json()["code"] == "reset_token_invalid"
    found = counters(db_connection)  # the reset_request row may have been swept meanwhile
    assert (found["reset_complete"], found["reset_complete_ip"]) == (1, 1)


def test_policy_failure_is_a_failed_completion(
    anon: TestClient, outbox: InMemoryEmailSender, db_connection: Connection
) -> None:
    request_reset(anon)
    token = sent_token(outbox)

    response = complete(anon, token, EMAIL.upper())  # PWD-06 uses the account's email

    assert response.status_code == 422
    assert response.json()["code"] == "password_policy_violation"
    assert counters(db_connection)["reset_complete"] == 1
    assert complete(anon, token).status_code == 204  # the token is still usable


def test_completion_limits_per_account(
    anon: TestClient, outbox: InMemoryEmailSender, db_connection: Connection
) -> None:
    request_reset(anon)
    token = sent_token(outbox)
    for _ in range(5):
        assert complete(anon, token, "short").status_code == 422

    blocked = complete(anon, token)  # the right password, but the account is limited

    assert blocked.status_code == 429
    assert counters(db_connection)["reset_complete"] == 5  # the 429 wrote nothing


def test_completion_limits_per_address(anon: TestClient, db_connection: Connection) -> None:
    for n in range(20):
        assert complete(anon, f"guess-{n}").status_code == 422

    assert complete(anon, "guess-20").status_code == 429
    assert counters(db_connection) == {"reset_complete_ip": 20}


@pytest.mark.parametrize(
    "body",
    [
        {"token": "x"},
        {"token": "", "new_password": NEW_PASSWORD},
        {"token": "x" * 257, "new_password": NEW_PASSWORD},
    ],
)
def test_completion_shape_errors_count_nothing(
    anon: TestClient, db_connection: Connection, body: dict[str, Any]
) -> None:
    response = anon.post("/api/v1/auth/password-reset/complete", json=body)

    assert response.status_code == 422
    assert counters(db_connection) == {}


# E-11


def bearer_for(client: TestClient) -> dict[str, str]:
    token = sign_in(client, PASSWORD).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_deletion_removes_the_user_and_its_email_counters(
    anon: TestClient, db_connection: Connection
) -> None:
    headers = bearer_for(anon)
    sign_in(anon, "wrong " * 5)
    request_reset(anon)
    complete(anon, "unknown-token")
    anon.post(
        "/api/v1/accounts",
        json={"name": "Cash", "type": "cash", "currency": "EGP"},
        headers=headers,
    )

    response = anon.post("/api/v1/users/me/deletion", json={"password": PASSWORD}, headers=headers)

    assert response.status_code == 204
    assert db_connection.execute(text("SELECT count(*) FROM users")).scalar() == 0
    assert db_connection.execute(text("SELECT count(*) FROM accounts")).scalar() == 0
    assert db_connection.execute(text("SELECT count(*) FROM token_families")).scalar() == 0
    assert counters(db_connection) == {"reset_complete_ip": 1}  # not linked to a user
    assert anon.get("/api/v1/users/me", headers=headers).status_code == 401


def test_deletion_erases_every_financial_row(anon: TestClient, db_connection: Connection) -> None:
    """SEC-DATA-07: accounts, categories, transactions, transfers, legs and budgets go too."""
    headers = bearer_for(anon)

    def post(path: str, body: dict[str, str]) -> str:
        response = anon.post(f"/api/v1/{path}", json=body, headers=headers)
        assert response.status_code == 201, response.text
        return str(response.json()["id"])

    a = post("accounts", {"name": "A", "type": "cash", "currency": "EGP"})
    b = post("accounts", {"name": "B", "type": "cash", "currency": "EGP"})
    books = post("categories", {"name": "Books", "type": "expense"})
    post("transactions", {"account_id": a, "type": "expense", "amount": "5.00",
                          "date": "2026-01-02", "category_id": books})  # fmt: skip
    post("transfers", {"from_account_id": a, "to_account_id": b, "amount": "1.00",
                       "date": "2026-01-02"})  # fmt: skip
    post("budgets", {"category_id": books, "currency": "EGP", "month": "2026-01",
                     "amount": "9.00"})  # fmt: skip
    request_reset(anon)

    response = anon.post("/api/v1/users/me/deletion", json={"password": PASSWORD}, headers=headers)

    assert response.status_code == 204
    remaining = db_connection.execute(
        text(
            "SELECT (SELECT count(*) FROM users) + (SELECT count(*) FROM accounts)"
            " + (SELECT count(*) FROM ledger_entries) + (SELECT count(*) FROM transfers)"
            " + (SELECT count(*) FROM budgets) + (SELECT count(*) FROM password_reset_tokens)"
            " + (SELECT count(*) FROM refresh_tokens) + (SELECT count(*) FROM token_families)"
        )
    ).scalar()
    assert remaining == 0
    assert (
        db_connection.execute(
            text("SELECT count(*) FROM categories WHERE user_id IS NOT NULL")
        ).scalar()
        == 0
    )


def test_deletion_needs_the_password(anon: TestClient, db_connection: Connection) -> None:
    headers = bearer_for(anon)

    response = anon.post(
        "/api/v1/users/me/deletion", json={"password": "wrong " * 5}, headers=headers
    )

    assert response.status_code == 422
    assert response.json()["code"] == "current_password_incorrect"
    assert db_connection.execute(text("SELECT count(*) FROM users")).scalar() == 1
    assert counters(db_connection) == {}  # not rate-limited (L-1)


def test_deletion_needs_a_token(anon: TestClient) -> None:
    response = anon.post("/api/v1/users/me/deletion", json={"password": PASSWORD})

    assert response.status_code == 401
