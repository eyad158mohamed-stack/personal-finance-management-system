"""Budgets E-34 to E-38 (D5 §6.6; FR-BUD-01 to 05, AC-08; ADR-0010, ADR-0024 items 5 and 10,
ADR-0027) through the real app, rollback-isolated."""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.core.clock import FixedClock
from tests.conftest import StatementLog
from tests.support import bearer, insert_user

pytestmark = pytest.mark.api

URL = "/api/v1/budgets"
SALARY = "00000000-0000-4000-8000-000000000001"
GROCERIES = "00000000-0000-4000-8000-000000000101"
RENT = "00000000-0000-4000-8000-000000000102"


@pytest.fixture(autouse=True)
def clock(rollback_app: FastAPI) -> FixedClock:
    fixed = FixedClock(datetime(2026, 12, 15, 12, 0, tzinfo=UTC))
    rollback_app.state.clock = fixed
    return fixed


def create(client: TestClient, **body: Any) -> dict[str, Any]:
    payload = {"category_id": GROCERIES, "currency": "EGP", "month": "2026-12",
               "amount": "400.00", **body}  # fmt: skip
    response = client.post(URL, json=payload)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def spend(client: TestClient, account_id: str, amount: str, day: str, **body: Any) -> None:
    response = client.post(
        "/api/v1/transactions",
        json={"account_id": account_id, "type": "expense", "amount": amount, "date": day,
              "category_id": GROCERIES, **body},
    )  # fmt: skip
    assert response.status_code == 201, response.text


def account(client: TestClient, currency: str = "EGP") -> str:
    response = client.post(
        "/api/v1/accounts",
        json={"name": uuid.uuid4().hex[:8], "type": "cash", "currency": currency},
    )
    return str(response.json()["id"])


def test_create_returns_the_budget_with_progress(user_client: TestClient) -> None:
    response = user_client.post(
        URL,
        json={"category_id": GROCERIES, "currency": "egp", "month": "2026-12", "amount": "400.00"},
    )

    assert response.status_code == 201
    body = response.json()
    assert response.headers["location"] == f"{URL}/{body['id']}"
    assert {k: body[k] for k in ("currency", "month", "amount", "spent", "remaining",
                                 "percentage_used", "status")} == {
        "currency": "EGP", "month": "2026-12", "amount": "400.00", "spent": "0.00",
        "remaining": "400.00", "percentage_used": "0.00", "status": "on_track",
    }  # fmt: skip


def test_spent_counts_only_matching_expenses(
    user_client: TestClient, user_id: uuid.UUID, db_connection: Connection
) -> None:
    """FR-BUD-04 (ADR-0010): expense entries of the category, month and currency only."""
    egp, egp2, usd = account(user_client), account(user_client), account(user_client, "USD")
    budget = create(user_client)
    spend(user_client, egp, "300.00", "2026-12-01")
    spend(user_client, egp2, "40.00", "2026-12-15")  # another account still counts
    spend(user_client, egp, "99.00", "2026-11-30")  # another month
    spend(user_client, usd, "77.00", "2026-12-02")  # another currency
    spend(user_client, egp, "55.00", "2026-12-03", category_id=RENT)  # another category
    user_client.post("/api/v1/transactions", json={"account_id": egp, "type": "income",
                     "amount": "1000.00", "date": "2026-12-04", "category_id": SALARY})  # fmt: skip
    user_client.post("/api/v1/transfers", json={"from_account_id": egp, "to_account_id": egp2,
                     "amount": "5.00", "date": "2026-12-05"})  # fmt: skip

    body = user_client.get(f"{URL}/{budget['id']}").json()

    assert (body["spent"], body["remaining"], body["percentage_used"], body["status"]) == (
        "340.00", "60.00", "85.00", "warning",
    )  # fmt: skip


def test_exceeded_budget_has_negative_remaining(user_client: TestClient) -> None:
    acc = account(user_client)
    budget = create(user_client, amount="100.00")
    spend(user_client, acc, "150.00", "2026-12-01")

    body = user_client.get(f"{URL}/{budget['id']}").json()

    assert (body["remaining"], body["percentage_used"], body["status"]) == (
        "-50.00", "150.00", "exceeded",
    )  # fmt: skip


@pytest.mark.parametrize(
    ("change", "code", "status"),
    [
        ({"category_id": SALARY}, "category_type_mismatch", 422),
        ({"category_id": str(uuid.uuid4())}, "category_not_found", 404),
        ({"currency": "XYZ"}, "unsupported_currency", 422),
        ({"month": "2026-13"}, "validation_error", 422),
        ({"month": "2026-12-01"}, "validation_error", 422),
        ({"amount": "0.00"}, "validation_error", 422),
        ({"amount": 4}, "validation_error", 422),
        ({"spent": "1.00"}, "validation_error", 422),
    ],
)
def test_create_refusals(
    user_client: TestClient,
    db_connection: Connection,
    change: dict[str, Any],
    code: str,
    status: int,
) -> None:
    body = {"category_id": GROCERIES, "currency": "EGP", "month": "2026-12", "amount": "1.00",
            **change}  # fmt: skip

    response = user_client.post(URL, json=body)

    assert (response.status_code, response.json()["code"]) == (status, code)
    assert db_connection.execute(text("SELECT count(*) FROM budgets")).scalar_one() == 0


def test_duplicates_are_409_but_other_keys_are_fine(user_client: TestClient) -> None:
    """FR-BUD-02, AC-08."""
    create(user_client)

    again = user_client.post(URL, json={"category_id": GROCERIES, "currency": "EGP",
                                        "month": "2026-12", "amount": "5.00"})  # fmt: skip

    assert (again.status_code, again.json()["code"]) == (409, "budget_already_exists")
    create(user_client, currency="USD")
    create(user_client, month="2027-01")
    create(user_client, category_id=RENT)


def test_own_category_and_foreign_ones(user_client: TestClient, db_connection: Connection) -> None:
    own = user_client.post("/api/v1/categories", json={"name": "Books", "type": "expense"}).json()
    foreign = db_connection.execute(
        text(
            "INSERT INTO categories (user_id, name, type) VALUES (:u, 'X', 'expense') RETURNING id"
        ),
        {"u": insert_user(db_connection)},
    ).scalar_one()

    assert create(user_client, category_id=own["id"])["category_id"] == own["id"]
    response = user_client.post(URL, json={"category_id": str(foreign), "currency": "EGP",
                                           "month": "2026-12", "amount": "1.00"})  # fmt: skip
    assert response.json()["code"] == "category_not_found"


def test_list_sorts_and_filters(user_client: TestClient) -> None:
    a = create(user_client, month="2026-11")
    b = create(user_client, month="2026-12", currency="USD")
    c = create(user_client, month="2026-12")
    d = create(user_client, month="2026-12", category_id=RENT)

    def ids(**params: Any) -> list[str]:
        response = user_client.get(URL, params=params)
        assert response.status_code == 200, response.text
        return [x["id"] for x in response.json()["items"]]

    assert ids() == [c["id"], d["id"], b["id"], a["id"]]  # month desc, currency, category
    assert ids(month="2026-11") == [a["id"]]
    assert ids(currency="usd") == [b["id"]]
    assert ids(category_id=RENT) == [d["id"]]
    assert ids(page=2, page_size=3) == [a["id"]]
    for params in ({"month": "2026"}, {"currency": "XYZ"}, {"status": "warning"}):
        assert user_client.get(URL, params=params).status_code == 422


def test_edit_only_supplied_fields(user_client: TestClient, statement_log: StatementLog) -> None:
    budget = create(user_client)
    statement_log.clear()

    response = user_client.patch(f"{URL}/{budget['id']}", json={"amount": "500.00"})

    assert response.json()["amount"] == "500.00"
    (update,) = [s for s in statement_log if s.startswith("UPDATE")]
    assert "amount" in update and "month" not in update and "category_id" not in update
    locks = [s.rsplit(" FOR ", 1)[1] for s in statement_log if " FOR " in s]
    assert locks == ["KEY SHARE", "UPDATE"]  # user, then the budget; no category lock


def test_edit_with_category_locks_it_before_the_budget(
    user_client: TestClient, statement_log: StatementLog
) -> None:
    """ADR-0033 item 5(d): a same-value `category_id` still takes the category lock."""
    budget = create(user_client)
    statement_log.clear()

    response = user_client.patch(f"{URL}/{budget['id']}", json={"category_id": GROCERIES})

    assert response.status_code == 200
    locks = [s.rsplit(" FOR ", 1)[1] for s in statement_log if " FOR " in s]
    assert locks == ["KEY SHARE", "KEY SHARE", "UPDATE"]
    assert "FROM categories" in [s for s in statement_log if " FOR " in s][1]


def test_empty_edit_writes_nothing(user_client: TestClient, statement_log: StatementLog) -> None:
    budget = create(user_client)
    statement_log.clear()

    assert user_client.patch(f"{URL}/{budget['id']}", json={}).json() == budget
    assert not any(s.startswith("UPDATE") for s in statement_log)


@pytest.mark.parametrize(
    ("change", "code", "status"),
    [
        ({"category_id": SALARY}, "category_type_mismatch", 422),
        ({"category_id": str(uuid.uuid4())}, "category_not_found", 404),
        ({"currency": "XYZ"}, "unsupported_currency", 422),
        ({"amount": None}, "validation_error", 422),
        ({"month": "2027-01"}, "budget_already_exists", 409),
    ],
)
def test_edit_refusals(
    user_client: TestClient, change: dict[str, Any], code: str, status: int
) -> None:
    create(user_client, month="2027-01")
    budget = create(user_client)

    response = user_client.patch(f"{URL}/{budget['id']}", json=change)

    assert (response.status_code, response.json()["code"]) == (status, code)
    assert user_client.get(f"{URL}/{budget['id']}").json() == budget


def test_edit_moves_spent_with_the_month(user_client: TestClient) -> None:
    acc = account(user_client)
    spend(user_client, acc, "10.00", "2026-11-05")
    budget = create(user_client)

    body = user_client.patch(f"{URL}/{budget['id']}", json={"month": "2026-11"}).json()

    assert (body["month"], body["spent"]) == ("2026-11", "10.00")


def test_delete_and_isolation(
    rollback_app: FastAPI, user_client: TestClient, db_connection: Connection
) -> None:
    budget = create(user_client)
    stranger = insert_user(db_connection)
    with TestClient(rollback_app, raise_server_exceptions=False, headers=bearer(stranger)) as other:
        for response in (
            other.get(f"{URL}/{budget['id']}"),
            other.patch(f"{URL}/{budget['id']}", json={"amount": "1.00"}),
            other.delete(f"{URL}/{budget['id']}"),
        ):
            assert (response.status_code, response.json()["code"]) == (404, "budget_not_found")
        assert other.get(URL).json()["total"] == 0

    assert user_client.delete(f"{URL}/{budget['id']}").status_code == 204
    assert user_client.delete(f"{URL}/{budget['id']}").status_code == 404
    with TestClient(rollback_app, raise_server_exceptions=False) as anonymous:
        assert anonymous.get(URL).status_code == 401


def test_copy_creates_missing_budgets_and_skips_existing(
    user_client: TestClient, db_connection: Connection
) -> None:
    """FR-BUD-06 (ADR-0035), T-BUD-COPY-1."""
    own = user_client.post("/api/v1/categories", json={"name": "Books", "type": "expense"}).json()
    create(user_client, month="2026-11", amount="100.00")
    create(user_client, month="2026-11", currency="USD")
    create(user_client, month="2026-11", category_id=own["id"], amount="7.00")
    create(user_client, month="2026-11", category_id=RENT)
    existing = create(user_client, month="2026-12", category_id=RENT, amount="999.00")
    create(user_client, month="2026-10")  # another month is not copied

    response = user_client.post(f"{URL}/copy", json={"source_month": "2026-11",
                                                     "target_month": "2026-12"})  # fmt: skip

    assert response.status_code == 200
    assert response.json() == {"created": 3, "skipped": 1}
    december = user_client.get(URL, params={"month": "2026-12"}).json()["items"]
    amounts = {(b["category_id"], b["currency"]): b["amount"] for b in december}
    assert amounts == {
        (GROCERIES, "EGP"): "100.00",
        (GROCERIES, "USD"): "400.00",
        (own["id"], "EGP"): "7.00",
        (RENT, "EGP"): "999.00",  # the existing one is untouched
    }
    assert user_client.get(f"{URL}/{existing['id']}").json() == existing
    again = user_client.post(f"{URL}/copy", json={"source_month": "2026-11",
                                                  "target_month": "2026-12"})  # fmt: skip
    assert again.json() == {"created": 0, "skipped": 4}


def test_copy_locks_each_category_once_in_id_order(
    user_client: TestClient, statement_log: StatementLog
) -> None:
    """ADR-0035 step 2, T-BUD-COPY-2: one FOR KEY SHARE per distinct category, ascending."""
    create(user_client, month="2026-11", category_id=RENT)
    create(user_client, month="2026-11")
    create(user_client, month="2026-11", currency="USD")
    statement_log.clear()

    user_client.post(f"{URL}/copy", json={"source_month": "2026-11", "target_month": "2026-12"})

    category_locks = [s for s in statement_log if "FROM categories" in s and " FOR " in s]
    assert len(category_locks) == 2  # GROCERIES twice in the source, locked once
    assert not any("FROM budgets" in s and " FOR " in s for s in statement_log)
    inserts = [s for s in statement_log if s.startswith("INSERT INTO budgets")]
    assert len(inserts) == 3 and all("ON CONFLICT" in s for s in inserts)


def test_copy_skips_a_category_that_is_gone(
    user_client: TestClient, user_id: uuid.UUID, db_connection: Connection
) -> None:
    """T-BUD-COPY-3: a 0-row category lock skips that category's budgets."""
    own = user_client.post("/api/v1/categories", json={"name": "Gone", "type": "expense"}).json()
    create(user_client, month="2026-11", category_id=own["id"])
    create(user_client, month="2026-11")
    # Simulate a concurrent deletion that committed first: hide the category from the lock.
    db_connection.execute(
        text("UPDATE categories SET user_id = :other WHERE id = :c"),
        {"other": insert_user(db_connection), "c": own["id"]},
    )

    response = user_client.post(f"{URL}/copy", json={"source_month": "2026-11",
                                                     "target_month": "2026-12"})  # fmt: skip

    assert response.json() == {"created": 1, "skipped": 1}


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"source_month": "2026-11", "target_month": "2026-11"}, "same_month"),
        ({"source_month": "2026-11"}, "validation_error"),
        ({"source_month": "2026-11", "target_month": "2026-12", "x": 1}, "validation_error"),
    ],
)
def test_copy_refusals(user_client: TestClient, body: dict[str, Any], code: str) -> None:
    response = user_client.post(f"{URL}/copy", json=body)

    assert (response.status_code, response.json()["code"]) == (422, code)


def test_copy_of_an_empty_month(user_client: TestClient) -> None:
    response = user_client.post(f"{URL}/copy", json={"source_month": "2026-01",
                                                     "target_month": "2026-02"})  # fmt: skip

    assert response.json() == {"created": 0, "skipped": 0}
