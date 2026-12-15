"""E-02 currency suggestion (FR-AUTH-12; RC-02-AC4, RC-02-AC9; ADR-0029 item 4)."""

import uuid
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.conftest import StatementLog

pytestmark = pytest.mark.api

URL = "/api/v1/auth/currency-suggestion"
PASSWORD = "a long and unusual passphrase"
COUNTRIES = ["us", " gb ", "EG", "FR", "ZZ", "not a country", ""]


@pytest.fixture
def anon(rollback_app: FastAPI) -> Iterator[TestClient]:
    with TestClient(rollback_app, raise_server_exceptions=False) as client:
        yield client


def registered_currency(client: TestClient, country: str | None) -> str:
    body = {"email": f"{uuid.uuid4().hex}@example.com", "password": PASSWORD, "full_name": "A"}
    if country is not None:
        body["country"] = country
    response = client.post("/api/v1/auth/register", json=body)
    assert response.status_code == 201, response.text
    return str(response.json()["default_currency"])


def suggested(client: TestClient, country: str | None) -> str:
    response = client.get(URL, params={} if country is None else {"country": country})
    assert response.status_code == 200, response.text
    assert set(response.json()) == {"currency"}
    return str(response.json()["currency"])


@pytest.mark.parametrize("country", [*COUNTRIES, None])
def test_rc_02_ac4_suggestion_matches_registration(anon: TestClient, country: str | None) -> None:
    assert suggested(anon, country) == registered_currency(anon, country)


def test_mapped_and_fallback_values(anon: TestClient) -> None:
    assert [suggested(anon, c) for c in ("US", "ZZ", None)] == ["USD", "EGP", "EGP"]


def test_rc_02_ac9_a_new_fallback_is_used_by_both(rollback_app: FastAPI, anon: TestClient) -> None:
    settings = rollback_app.state.settings
    rollback_app.state.settings = settings.model_copy(update={"fallback_currency": "USD"})

    assert suggested(anon, "ZZ") == registered_currency(anon, "ZZ") == "USD"


def test_is_public_and_runs_no_sql(anon: TestClient, statement_log: StatementLog) -> None:
    suggested(anon, "GB")

    assert statement_log == []


def test_unknown_query_parameters_are_refused(anon: TestClient) -> None:
    assert anon.get(URL, params={"currency": "USD"}).status_code == 422
