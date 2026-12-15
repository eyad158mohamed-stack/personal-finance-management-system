"""E-01 registration (AC-01, AC-14, RC-02.1, ADR-0025 item 5, ADR-0029, ADR-0034)."""

from collections.abc import Iterator
from typing import Any

import pytest
from argon2 import PasswordHasher
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from tests.conftest import CapturedLogs, StatementLog

pytestmark = pytest.mark.api

URL = "/api/v1/auth/register"
PASSWORD = "a long and unusual passphrase"


@pytest.fixture
def anon(rollback_app: FastAPI) -> Iterator[TestClient]:
    with TestClient(rollback_app, raise_server_exceptions=False) as client:
        yield client


def body(**overrides: Any) -> dict[str, Any]:
    return {"email": "Eyad@Example.com", "password": PASSWORD, "full_name": "Eyad", **overrides}


def stored(connection: Connection, email: str = "eyad@example.com") -> dict[str, Any]:
    row = (
        connection.execute(text("SELECT * FROM users WHERE email = :e"), {"e": email})
        .mappings()
        .one()
    )
    return dict(row)


def rule_codes(response: Any) -> list[str]:
    assert response.status_code == 422, response.text
    payload = response.json()
    assert payload["code"] == "password_policy_violation"
    assert all(e["field"] == "password" for e in payload["errors"])
    return [e["code"] for e in payload["errors"]]


def test_registers_and_returns_the_profile(anon: TestClient, db_connection: Connection) -> None:
    response = anon.post(URL, json=body(full_name="  Eyad Mohamed  "))

    assert response.status_code == 201
    profile = response.json()
    assert set(profile) == {
        "id",
        "email",
        "full_name",
        "default_currency",
        "time_zone",
        "created_at",
        "updated_at",
    }
    assert profile["email"] == "eyad@example.com"  # normalised (D6 §3.3)
    assert profile["full_name"] == "Eyad Mohamed"
    assert (profile["default_currency"], profile["time_zone"]) == ("EGP", "UTC")
    assert response.headers["location"] == "/api/v1/users/me"
    assert response.headers["cache-control"] == "no-store"
    row = stored(db_connection)
    assert (row["role"], row["status"]) == ("user", "active")
    assert row["password_hash"].startswith("$argon2id$")
    assert PasswordHasher().verify(row["password_hash"], PASSWORD)


def test_registration_does_not_sign_in(anon: TestClient) -> None:
    profile = anon.post(URL, json=body()).json()

    assert not {"access_token", "refresh_token"} & set(profile)


def test_email_is_unique_case_insensitively(anon: TestClient) -> None:
    anon.post(URL, json=body())

    response = anon.post(URL, json=body(email="  EYAD@example.COM "))

    assert response.status_code == 409
    assert response.json()["code"] == "email_already_registered"


# AC-01 password policy


def test_ac_01_length_rules(anon: TestClient) -> None:
    assert rule_codes(anon.post(URL, json=body(password="x" * 14))) == ["pwd_min_length"]
    assert anon.post(URL, json=body(password="abc def ghi jkl", email="a@x.eg")).status_code == 201
    assert anon.post(URL, json=body(password="y" * 128, email="b@x.eg")).status_code == 201
    assert rule_codes(anon.post(URL, json=body(password="z" * 129))) == ["pwd_max_length"]


def test_ac_01_breached_list_case_insensitive(anon: TestClient) -> None:
    assert rule_codes(anon.post(URL, json=body(password="CorrectHorseBatteryStaple"))) == [
        "pwd_breached"
    ]


def test_ac_01_password_equal_to_email(anon: TestClient) -> None:
    response = anon.post(URL, json=body(email="eyad@example.com", password="EYAD@example.com"))
    assert rule_codes(response) == ["pwd_equals_email"]
    # PWD-07: every failed rule is reported together.
    assert rule_codes(anon.post(URL, json=body(email="a@b.eg", password="A@B.EG"))) == [
        "pwd_min_length",
        "pwd_equals_email",
    ]
    contains = body(email="eyad@example.com", password="eyad loves long walks by the nile")
    assert anon.post(URL, json=contains).status_code == 201


def test_pwd_03_nfkc_and_no_trimming(anon: TestClient, db_connection: Connection) -> None:
    # Fullwidth letters normalise to ASCII (NFKC), so this is on the breached list.
    assert rule_codes(anon.post(URL, json=body(password="ｃｏｒｒｅｃｔhorsebatterystaple"))) == [
        "pwd_breached"
    ]
    spaced = "  fourteen chars"  # 16 with the leading spaces, which are kept
    assert anon.post(URL, json=body(password=spaced)).status_code == 201
    assert PasswordHasher().verify(stored(db_connection)["password_hash"], spaced)


def test_ac_01_role_and_status_are_discarded(anon: TestClient, db_connection: Connection) -> None:
    response = anon.post(URL, json=body(role="admin", status="inactive"))

    assert response.status_code == 201
    assert not {"role", "status"} & set(response.json())
    row = stored(db_connection)
    assert (row["role"], row["status"]) == ("user", "active")


@pytest.mark.parametrize(
    "overrides",
    [
        {"is_admin": True},
        {"id": "00000000-0000-4000-8000-000000000001"},
        {"time_zone": "Africa/Cairo"},
        {"email": "not-an-email"},
        {"email": "a@" + "x" * 250 + ".eg"},
        {"full_name": "   "},
        {"full_name": "x" * 101},
        {"password": ""},
        {"password": None},
    ],
)
def test_validation_errors(anon: TestClient, overrides: dict[str, Any]) -> None:
    response = anon.post(URL, json=body(**overrides))

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


# RC-02.1 currency resolution (ADR-0029)


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"country": "us"}, "USD"),
        ({"country": " gb "}, "GBP"),
        ({"country": "FR"}, "EGP"),  # assigned but unmapped: fallback
        ({"country": "ZZ"}, "EGP"),  # unassigned: fallback, not an error
        ({"country": "not a country"}, "EGP"),
        ({"country": "US", "default_currency": "eur"}, "EUR"),  # explicit wins
        ({}, "EGP"),
    ],
)
def test_currency_resolution(anon: TestClient, overrides: dict[str, Any], expected: str) -> None:
    response = anon.post(URL, json=body(**overrides))

    assert response.status_code == 201, response.text
    assert response.json()["default_currency"] == expected


def test_unsupported_explicit_currency_never_falls_back(
    anon: TestClient, db_connection: Connection
) -> None:
    response = anon.post(URL, json=body(default_currency="JPY", country="EG"))

    assert response.status_code == 422
    assert response.json()["code"] == "unsupported_currency"
    assert db_connection.execute(text("SELECT count(*) FROM users")).scalar_one() == 0


def test_adr_0025_item_5_only_the_insert_runs(
    anon: TestClient, statement_log: StatementLog
) -> None:
    """No uniqueness pre-check and no SQL before hashing: the INSERT is the only statement."""
    anon.post(URL, json=body())

    assert [s.split()[0] for s in statement_log] == ["INSERT"]


def test_a_policy_failure_runs_no_sql(anon: TestClient, statement_log: StatementLog) -> None:
    anon.post(URL, json=body(password="short"))

    assert statement_log == []


def test_passwords_and_hashes_are_never_logged(
    anon: TestClient, captured_logs: CapturedLogs, db_connection: Connection
) -> None:
    anon.post(URL, json=body())
    anon.post(URL, json=body())  # the 409 path too

    logged = captured_logs.text()
    assert PASSWORD not in logged
    assert stored(db_connection)["password_hash"] not in logged


def test_ac_14_openapi_has_no_role_status_or_password_in_responses(anon: TestClient) -> None:
    schemas = anon.get("/openapi.json").json()["components"]["schemas"]

    for name in ("RegisterRequest", "ProfileUpdate"):
        assert not {"role", "status"} & set(schemas[name]["properties"])
    assert not {"role", "status", "password", "password_hash"} & set(
        schemas["UserProfile"]["properties"]
    )


def test_a_non_object_body_is_a_validation_error(anon: TestClient) -> None:
    response = anon.post(URL, json=["role", "status"])

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
