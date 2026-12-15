"""E-03 sign-in, E-04 refresh, E-05 sign-out, E-10 password change (AC-02, FR-AUTH-03 to 07,
ADR-0005, ADR-0021 S3, ADR-0025). Rollback-isolated; persistence is in tests/commit/auth."""

import dataclasses
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import jwt
import pytest
from argon2 import PasswordHasher
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.core.clock import FixedClock
from tests.conftest import CapturedLogs, StatementLog

pytestmark = pytest.mark.api

EMAIL = "eyad@example.com"
PASSWORD = "a long and unusual passphrase"
NEW_PASSWORD = "another long passphrase entirely"
# Access tokens are verified against the real time (PyJWT), so the fixed clock starts now.
START = datetime.now(UTC)


@pytest.fixture
def clock(rollback_app: FastAPI) -> FixedClock:
    fixed = FixedClock(START)
    rollback_app.state.clock = fixed
    return fixed


@pytest.fixture
def anon(rollback_app: FastAPI, clock: FixedClock) -> Iterator[TestClient]:
    with TestClient(rollback_app, raise_server_exceptions=False) as client:
        response = client.post(
            "/api/v1/auth/register",
            json={"email": EMAIL, "password": PASSWORD, "full_name": "Eyad"},
        )
        assert response.status_code == 201
        yield client


def sign_in(client: TestClient, email: str = EMAIL, password: str = PASSWORD) -> Any:
    return client.post("/api/v1/auth/sign-in", json={"email": email, "password": password})


def tokens(client: TestClient) -> dict[str, Any]:
    response = sign_in(client)
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def refresh(client: TestClient, token: str) -> Any:
    return client.post("/api/v1/auth/refresh", json={"refresh_token": token})


def families(connection: Connection) -> list[Any]:
    return list(
        connection.execute(text("SELECT id, revoked_at FROM token_families ORDER BY created_at"))
    )


# E-03 sign-in


def test_sign_in_returns_a_token_pair(anon: TestClient, db_connection: Connection) -> None:
    response = sign_in(anon, email="  EYAD@Example.com ")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert set(body) == {"access_token", "token_type", "expires_in", "refresh_token"}
    assert (body["token_type"], body["expires_in"]) == ("bearer", 900)
    assert len(body["refresh_token"]) == 43  # 256 bits, base64url, no padding
    claims = jwt.decode(body["access_token"], options={"verify_signature": False})
    assert claims["exp"] - claims["iat"] == 900
    me = anon.get("/api/v1/users/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.json()["email"] == EMAIL
    stored = db_connection.execute(text("SELECT token_hash FROM refresh_tokens")).scalar_one()
    assert len(stored) == 32 and body["refresh_token"].encode() not in stored


@pytest.mark.parametrize(
    ("email", "password"),
    [
        (EMAIL, "the wrong passphrase entirely"),
        ("nobody@example.com", PASSWORD),
        ("not an email", PASSWORD),
        (EMAIL, PASSWORD.upper()),
    ],
)
def test_sec_auth_05_every_failure_is_the_same_401(
    anon: TestClient, db_connection: Connection, email: str, password: str
) -> None:
    response = sign_in(anon, email=email, password=password)

    assert response.status_code == 401
    assert response.json() == {
        "type": "about:blank",
        "title": "Unauthorized",
        "status": 401,
        "detail": "Authentication failed.",
        "code": "authentication_failed",
    }
    assert families(db_connection) == []


def test_sign_in_verifies_without_a_transaction_open(
    anon: TestClient, statement_log: StatementLog
) -> None:
    """SD-04 and ADR-0020 rule 9: rate-limit check first, read, end the read transaction,
    verify, then a second transaction that takes the user FOR SHARE before the family."""
    statement_log.clear()
    tokens(anon)

    kinds = [s.split()[0] for s in statement_log]
    assert kinds[:3] == ["SELECT", "SELECT", "SELECT"]
    assert "rate_limit_counters" in statement_log[0]
    assert "FOR SHARE" not in statement_log[1]
    assert statement_log[2].endswith("FOR SHARE")
    assert kinds[3:] == ["INSERT", "INSERT"]


@pytest.mark.parametrize("body", [{"email": EMAIL}, {"email": EMAIL, "password": "x" * 129}])
def test_sign_in_shape_errors_are_422(anon: TestClient, body: dict[str, Any]) -> None:
    assert anon.post("/api/v1/auth/sign-in", json=body).status_code == 422


# E-04 refresh


def test_refresh_rotates(anon: TestClient, db_connection: Connection) -> None:
    first = tokens(anon)

    response = refresh(anon, first["refresh_token"])

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    second = response.json()
    assert second["refresh_token"] != first["refresh_token"]
    assert refresh(anon, second["refresh_token"]).status_code == 200
    assert len(families(db_connection)) == 1  # same family


def test_reuse_revokes_the_whole_family(anon: TestClient, db_connection: Connection) -> None:
    """ADR-0005 rule 15 case 3 and ADR-0021 item 8: replaying a rotated token fails, and so
    does the successor issued before the replay."""
    first = tokens(anon)
    successor = refresh(anon, first["refresh_token"]).json()

    assert refresh(anon, first["refresh_token"]).status_code == 401
    assert refresh(anon, successor["refresh_token"]).status_code == 401
    ((_, revoked_at),) = families(db_connection)
    assert revoked_at is not None


def test_reuse_leaves_other_families_alone(anon: TestClient, db_connection: Connection) -> None:
    phone, laptop = tokens(anon), tokens(anon)
    refresh(anon, phone["refresh_token"])
    refresh(anon, phone["refresh_token"])

    assert refresh(anon, laptop["refresh_token"]).status_code == 200


def test_expired_refresh_token_is_401_without_revocation(
    anon: TestClient, clock: FixedClock, db_connection: Connection
) -> None:
    first = tokens(anon)
    clock.advance(timedelta(days=7))  # expires_at <= now

    assert refresh(anon, first["refresh_token"]).status_code == 401
    ((_, revoked_at),) = families(db_connection)
    assert revoked_at is None  # rule 16: only reuse revokes


@pytest.mark.parametrize("token", ["unknown-token", "x" * 256])
def test_unknown_refresh_token_is_401(anon: TestClient, token: str) -> None:
    response = refresh(anon, token)

    assert response.status_code == 401
    assert response.json()["code"] == "authentication_failed"


def test_an_access_token_is_not_a_refresh_token(anon: TestClient) -> None:
    assert refresh(anon, tokens(anon)["access_token"][:256]).status_code == 401


# E-05 sign-out


def test_sign_out_revokes_the_family(anon: TestClient, db_connection: Connection) -> None:
    pair = tokens(anon)

    response = anon.post("/api/v1/auth/sign-out", json={"refresh_token": pair["refresh_token"]})

    assert response.status_code == 204
    assert refresh(anon, pair["refresh_token"]).status_code == 401
    ((_, revoked_at),) = families(db_connection)
    assert revoked_at is not None


def test_sign_out_with_an_unknown_or_used_token_is_204(anon: TestClient) -> None:
    pair = tokens(anon)
    refresh(anon, pair["refresh_token"])

    for token in ("unknown", pair["refresh_token"]):
        assert anon.post("/api/v1/auth/sign-out", json={"refresh_token": token}).status_code == 204


# E-10 password change


def change(client: TestClient, access: str, current: str, new: str) -> Any:
    return client.post(
        "/api/v1/users/me/password",
        json={"current_password": current, "new_password": new},
        headers={"Authorization": f"Bearer {access}"},
    )


def test_password_change_revokes_every_session(anon: TestClient, db_connection: Connection) -> None:
    phone, laptop = tokens(anon), tokens(anon)
    user_id = db_connection.execute(text("SELECT id FROM users")).scalar_one()
    db_connection.execute(
        text(
            "INSERT INTO password_reset_tokens (user_id, token_hash, expires_at) "
            "VALUES (:u, :h, now() + interval '30 minutes')"
        ),
        {"u": user_id, "h": b"\x01" * 32},
    )

    response = change(anon, phone["access_token"], PASSWORD, NEW_PASSWORD)

    assert response.status_code == 204
    for pair in (phone, laptop):
        assert refresh(anon, pair["refresh_token"]).status_code == 401
    assert all(revoked is not None for _, revoked in families(db_connection))
    assert db_connection.execute(text("SELECT count(*) FROM password_reset_tokens")).scalar() == 0
    assert sign_in(anon).status_code == 401
    assert sign_in(anon, password=NEW_PASSWORD).status_code == 200


def test_wrong_current_password_writes_nothing(
    anon: TestClient, statement_log: StatementLog
) -> None:
    access = tokens(anon)["access_token"]
    statement_log.clear()

    response = change(anon, access, "not the current passphrase", NEW_PASSWORD)

    assert response.status_code == 422
    assert response.json()["code"] == "current_password_incorrect"
    assert not [s for s in statement_log if not s.startswith("SELECT")]


def test_new_password_must_meet_the_policy(anon: TestClient) -> None:
    access = tokens(anon)["access_token"]

    response = change(anon, access, PASSWORD, EMAIL.upper())

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "password_policy_violation"
    assert [(e["field"], e["code"]) for e in body["errors"]] == [
        ("new_password", "pwd_equals_email")
    ]


def test_password_change_needs_a_token(anon: TestClient) -> None:
    response = anon.post(
        "/api/v1/users/me/password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
    )

    assert response.status_code == 401


def test_password_change_revalidates_the_hash_under_the_lock(
    anon: TestClient, rollback_app: FastAPI, db_connection: Connection
) -> None:
    """ADR-0025 item 3: the hash changed between the read and the lock (T-CRED-1 shape):
    409 and nothing written. The change is injected while the hash is being computed."""
    access = tokens(anon)["access_token"]
    credentials = rollback_app.state.credentials

    class InterferingHasher(PasswordHasher):
        def hash(self, password: str | bytes, *, salt: bytes | None = None) -> str:
            db_connection.execute(text("UPDATE users SET password_hash = 'changed-elsewhere'"))
            return super().hash(password, salt=salt)

    rollback_app.state.credentials = dataclasses.replace(
        credentials, hasher=InterferingHasher(memory_cost=1024, time_cost=1)
    )
    response = change(anon, access, PASSWORD, NEW_PASSWORD)

    assert response.status_code == 409
    assert response.json()["code"] == "concurrent_modification"
    assert all(revoked is None for _, revoked in families(db_connection))
    stored = db_connection.execute(text("SELECT password_hash FROM users")).scalar_one()
    assert stored == "changed-elsewhere"


def test_user_id_is_the_token_subject(anon: TestClient, db_connection: Connection) -> None:
    claims = jwt.decode(tokens(anon)["access_token"], options={"verify_signature": False})

    assert (
        uuid.UUID(claims["sub"]) == db_connection.execute(text("SELECT id FROM users")).scalar_one()
    )


def test_an_unreadable_stored_hash_is_a_401_not_a_500(
    anon: TestClient, db_connection: Connection
) -> None:
    db_connection.execute(text("UPDATE users SET password_hash = 'not-a-phc-string'"))

    assert sign_in(anon).status_code == 401


def test_sign_in_racing_a_password_change_creates_no_family(
    anon: TestClient, rollback_app: FastAPI, db_connection: Connection
) -> None:
    """ADR-0005 rule 25 (b): the hash verified outside the lock changed before the FOR SHARE
    lock, so sign-in fails and no family exists (SD-05)."""

    class InterferingHasher(PasswordHasher):
        def verify(self, hash: str | bytes, password: str | bytes) -> Literal[True]:  # noqa: A002
            result = super().verify(hash, password)
            db_connection.execute(text("UPDATE users SET password_hash = 'changed-elsewhere'"))
            return result

    credentials = rollback_app.state.credentials
    rollback_app.state.credentials = dataclasses.replace(
        credentials, hasher=InterferingHasher(memory_cost=1024, time_cost=1)
    )

    assert sign_in(anon).status_code == 401
    assert families(db_connection) == []


def test_tokens_and_passwords_are_never_logged(
    anon: TestClient, captured_logs: CapturedLogs
) -> None:
    pair = tokens(anon)
    rotated = refresh(anon, pair["refresh_token"]).json()
    refresh(anon, pair["refresh_token"])  # reuse path
    anon.post("/api/v1/auth/sign-out", json={"refresh_token": rotated["refresh_token"]})
    sign_in(anon, password="the wrong passphrase entirely")

    logged = captured_logs.text()
    for secret in (PASSWORD, pair["refresh_token"], pair["access_token"], rotated["access_token"]):
        assert secret not in logged


# ADR-0021 S1 and ADR-0023: the sign_in counter (SEC-AUTH-04, 05)


def counter_rows(connection: Connection) -> list[Any]:
    return list(
        connection.execute(text("SELECT scope, key_version, count FROM rate_limit_counters"))
    )


def test_failed_sign_ins_count_and_then_429(
    anon: TestClient, clock: FixedClock, db_connection: Connection
) -> None:
    for _ in range(5):
        assert sign_in(anon, password="wrong " * 5).status_code == 401

    blocked = sign_in(anon)  # even the right password: no Argon2 work once limited

    assert blocked.status_code == 429
    assert blocked.json()["code"] == "rate_limited"
    assert 1 <= int(blocked.headers["retry-after"]) <= 900
    assert counter_rows(db_connection) == [("sign_in", 1, 5)]  # the 429 wrote nothing

    clock.advance(timedelta(seconds=int(blocked.headers["retry-after"])))
    assert sign_in(anon).status_code == 200  # a new window


def test_unknown_emails_count_under_the_same_rule(
    anon: TestClient, db_connection: Connection
) -> None:
    """ADR-0023 item 11: no user lookup influences the key or the response."""
    for _ in range(5):
        assert sign_in(anon, email="nobody@example.com").status_code == 401

    assert sign_in(anon, email=" NOBODY@example.com").status_code == 429
    assert sign_in(anon).status_code == 200  # another subject is unaffected
    assert counter_rows(db_connection) == [("sign_in", 1, 5)]


def test_successful_sign_in_does_not_count(anon: TestClient, db_connection: Connection) -> None:
    tokens(anon)

    assert counter_rows(db_connection) == []


def test_counter_rows_hold_only_the_hmac(anon: TestClient, db_connection: Connection) -> None:
    sign_in(anon, password="wrong " * 5)

    (subject,) = db_connection.execute(text("SELECT subject FROM rate_limit_counters")).one()
    assert len(subject) == 32
    assert EMAIL.encode() not in bytes(subject)
