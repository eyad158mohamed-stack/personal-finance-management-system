"""Transactions E-19 to E-23 (D5 §6.3; FR-TXN-01 to 09, FR-ACC-05, 08, AC-03 to 07, 10, 12,
RC-01; ADR-0024 items 5, 6, 8, 10; ADR-0027) through the real app, rollback-isolated."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from app.core.clock import FixedClock
from tests.conftest import StatementLog
from tests.support import bearer, insert_user

pytestmark = pytest.mark.api

URL = "/api/v1/transactions"
SALARY = "00000000-0000-4000-8000-000000000001"
GROCERIES = "00000000-0000-4000-8000-000000000101"
RENT = "00000000-0000-4000-8000-000000000102"
NOW = datetime(2026, 12, 15, 21, 30, tzinfo=UTC)  # already the 16th in Tokyo (UTC+9)
TODAY = NOW.date()


@pytest.fixture(autouse=True)
def clock(rollback_app: FastAPI) -> FixedClock:
    fixed = FixedClock(NOW)
    rollback_app.state.clock = fixed
    return fixed


def account(client: TestClient, currency: str = "EGP", name: str | None = None) -> str:
    response = client.post(
        "/api/v1/accounts",
        json={"name": name or uuid.uuid4().hex[:8], "type": "cash", "currency": currency},
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def create(client: TestClient, account_id: str, **body: Any) -> dict[str, Any]:
    payload = {
        "account_id": account_id,
        "type": "expense",
        "amount": "25.50",
        "date": str(TODAY),
        "category_id": GROCERIES,
        **body,
    }
    response = client.post(URL, json=payload)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def post(client: TestClient, **body: Any) -> Any:
    return client.post(URL, json=body)


# E-19 create


def test_create_returns_the_transaction(user_client: TestClient) -> None:
    acc = account(user_client)

    response = user_client.post(
        URL,
        json={
            "account_id": acc,
            "type": "expense",
            "amount": "250.00",
            "date": "2026-12-14",
            "category_id": GROCERIES,
            "description": "  Weekly shop ",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert response.headers["location"] == f"{URL}/{body['id']}"
    assert body["amount"] == "250.00" and body["currency"] == "EGP"
    assert body["description"] == "  Weekly shop "  # stored as sent (G-13)
    assert body["notes"] is None
    assert set(body) == {
        "id", "account_id", "type", "amount", "currency", "date", "category_id",
        "description", "notes", "created_at", "updated_at",
    }  # fmt: skip


def test_currency_follows_the_account(user_client: TestClient) -> None:
    usd = account(user_client, "USD")

    assert create(user_client, usd)["currency"] == "USD"
    assert post(user_client, account_id=usd, type="expense", amount="1.00", date=str(TODAY),
                category_id=GROCERIES, currency="EGP").status_code == 422  # fmt: skip


def test_balance_reflects_transactions(user_client: TestClient) -> None:
    acc = account(user_client)
    create(user_client, acc, type="income", amount="100.00", category_id=SALARY)
    create(user_client, acc, amount="30.25")

    assert user_client.get(f"/api/v1/accounts/{acc}").json()["balance"] == "69.75"


@pytest.mark.parametrize(
    ("change", "code", "status"),
    [
        ({"category_id": SALARY}, "category_type_mismatch", 422),
        ({"type": "income"}, "category_type_mismatch", 422),
        ({"category_id": str(uuid.uuid4())}, "category_not_found", 404),
        ({"account_id": str(uuid.uuid4())}, "account_not_found", 404),
        ({"date": str(TODAY + timedelta(days=1))}, "date_in_future", 422),
    ],
)
def test_create_refusals(
    user_client: TestClient,
    db_connection: Connection,
    change: dict[str, Any],
    code: str,
    status: int,
) -> None:
    acc = account(user_client)
    body = {"account_id": acc, "type": "expense", "amount": "1.00", "date": str(TODAY),
            "category_id": GROCERIES, **change}  # fmt: skip

    response = user_client.post(URL, json=body)

    assert (response.status_code, response.json()["code"]) == (status, code)
    assert db_connection.execute(text("SELECT count(*) FROM ledger_entries")).scalar_one() == 0


def test_today_is_the_users_today(rollback_app: FastAPI, db_connection: Connection) -> None:
    """FR-TXN-08: 21:30 UTC is already tomorrow in Tokyo."""
    tokyo = insert_user(db_connection, time_zone="Asia/Tokyo")
    with TestClient(rollback_app, raise_server_exceptions=False, headers=bearer(tokyo)) as client:
        acc = account(client)
        assert create(client, acc, date=str(TODAY + timedelta(days=1)))["date"] == "2026-12-16"


def test_archived_account_refuses_new_transactions(user_client: TestClient) -> None:
    acc = account(user_client)
    user_client.post(f"/api/v1/accounts/{acc}/archive")

    response = post(user_client, account_id=acc, type="expense", amount="1.00",
                    date=str(TODAY), category_id=GROCERIES)  # fmt: skip

    assert (response.status_code, response.json()["code"]) == (422, "account_archived")


def test_own_category_and_foreign_ones(user_client: TestClient, db_connection: Connection) -> None:
    acc = account(user_client)
    own = user_client.post("/api/v1/categories", json={"name": "Books", "type": "expense"}).json()
    other = insert_user(db_connection)
    foreign = db_connection.execute(
        text(
            "INSERT INTO categories (user_id, name, type) VALUES (:u, 'X', 'expense') RETURNING id"
        ),
        {"u": other},
    ).scalar_one()

    assert create(user_client, acc, category_id=own["id"])["category_id"] == own["id"]
    response = post(user_client, account_id=acc, type="expense", amount="1.00",
                    date=str(TODAY), category_id=str(foreign))  # fmt: skip
    assert (response.status_code, response.json()["code"]) == (404, "category_not_found")


@pytest.mark.parametrize(
    "change",
    [
        {"amount": "0.00"},
        {"amount": "-1.00"},
        {"amount": 1.5},
        {"amount": "1.234"},
        {"type": "transfer_in"},
        {"date": "2026-13-01"},
        {"description": "x" * 256},
        {"notes": "x" * 2001},
        {"id": str(uuid.uuid4())},
    ],
)
def test_create_shape_errors(user_client: TestClient, change: dict[str, Any]) -> None:
    acc = account(user_client)
    body = {"account_id": acc, "type": "expense", "amount": "1.00", "date": str(TODAY),
            "category_id": GROCERIES, **change}  # fmt: skip

    assert user_client.post(URL, json=body).status_code == 422


def test_create_lock_order(user_client: TestClient, statement_log: StatementLog) -> None:
    """ADR-0024: user FOR KEY SHARE, category FOR KEY SHARE, account FOR SHARE, insert."""
    acc = account(user_client)
    statement_log.clear()

    create(user_client, acc)

    locks = [s.rsplit(" FOR ", 1)[1] for s in statement_log if " FOR " in s]
    assert locks == ["KEY SHARE", "KEY SHARE", "SHARE"]
    assert "FROM users" in statement_log[0] and "FROM categories" in statement_log[1]
    assert "FROM accounts" in statement_log[2] and statement_log[3].startswith("INSERT")


# E-20 list, E-21 get


def test_list_filters_sorts_and_hides_transfer_legs(
    user_client: TestClient, user_id: uuid.UUID, db_connection: Connection
) -> None:
    acc, other_acc = account(user_client), account(user_client)
    a = create(user_client, acc, amount="10.00", date="2026-12-01", description="Coffee beans")
    b = create(user_client, acc, amount="99.00", date="2026-12-10", category_id=RENT)
    c = create(user_client, other_acc, type="income", amount="500.00", date="2026-12-05",
               category_id=SALARY, description="December 100%_pay")  # fmt: skip
    transfer = db_connection.execute(
        text("INSERT INTO transfers (user_id, from_account_id, to_account_id, currency, amount, "
             "transfer_date) VALUES (:u, :a, :b, 'EGP', 5, '2026-12-02') RETURNING id"),
        {"u": user_id, "a": acc, "b": other_acc},
    ).scalar_one()  # fmt: skip
    for kind, account_id in (("transfer_out", acc), ("transfer_in", other_acc)):
        db_connection.execute(
            text("INSERT INTO ledger_entries (user_id, account_id, currency, kind, amount, "
                 "entry_date, transfer_id) VALUES (:u, :a, 'EGP', :k, 5, '2026-12-02', :t)"),
            {"u": user_id, "a": account_id, "k": kind, "t": transfer},
        )  # fmt: skip

    def ids(**params: Any) -> list[str]:
        response = user_client.get(URL, params=params)
        assert response.status_code == 200, response.text
        return [t["id"] for t in response.json()["items"]]

    assert ids() == [b["id"], c["id"], a["id"]]  # -date, transfer legs excluded
    assert ids(sort="date") == [a["id"], c["id"], b["id"]]
    assert ids(sort="-amount") == [c["id"], b["id"], a["id"]]
    assert ids(account_id=acc) == [b["id"], a["id"]]
    assert ids(category_id=RENT) == [b["id"]]
    assert ids(type="income") == [c["id"]]
    assert ids(date_from="2026-12-02", date_to="2026-12-09") == [c["id"]]
    assert ids(amount_min="10.00", amount_max="99.00") == [b["id"], a["id"]]
    assert ids(q="BEANS") == [a["id"]]
    assert ids(q="100%_") == [c["id"]]
    assert ids(q="%") == [c["id"]]  # a literal percent sign, not a wildcard
    assert ids(account_id=str(uuid.uuid4())) == []  # unknown filter IDs match nothing
    page = user_client.get(URL, params={"page": 2, "page_size": 2}).json()
    assert (page["total"], [t["id"] for t in page["items"]]) == (3, [a["id"]])


@pytest.mark.parametrize(
    "params",
    [
        {"sort": "name"},
        {"amount_min": "abc"},
        {"type": "transfer_in"},
        {"q": ""},
        {"page_size": 101},
        {"extra": 1},
    ],
)
def test_list_query_validation(user_client: TestClient, params: dict[str, Any]) -> None:
    assert user_client.get(URL, params=params).status_code == 422


def test_get_and_isolation(
    rollback_app: FastAPI, user_client: TestClient, user_id: uuid.UUID, db_connection: Connection
) -> None:
    created = create(user_client, account(user_client))

    assert user_client.get(f"{URL}/{created['id']}").json() == created
    stranger = insert_user(db_connection)
    with TestClient(rollback_app, raise_server_exceptions=False, headers=bearer(stranger)) as other:
        for response in (
            other.get(f"{URL}/{created['id']}"),
            other.patch(f"{URL}/{created['id']}", json={"amount": "1.00"}),
            other.delete(f"{URL}/{created['id']}"),
        ):
            assert (response.status_code, response.json()["code"]) == (404, "transaction_not_found")
        assert other.get(URL).json()["total"] == 0


# E-22 edit


def test_edit_only_supplied_fields(user_client: TestClient, statement_log: StatementLog) -> None:
    created = create(user_client, account(user_client), description="old", notes="keep")
    statement_log.clear()

    response = user_client.patch(
        f"{URL}/{created['id']}", json={"amount": "30.00", "description": None}
    )

    assert response.status_code == 200
    body = response.json()
    assert (body["amount"], body["description"], body["notes"]) == ("30.00", None, "keep")
    (update,) = [s for s in statement_log if s.startswith("UPDATE")]
    assert "amount" in update and "description" in update and "notes" not in update


def test_empty_edit_writes_nothing(user_client: TestClient, statement_log: StatementLog) -> None:
    created = create(user_client, account(user_client))
    statement_log.clear()

    assert user_client.patch(f"{URL}/{created['id']}", json={}).json() == created
    assert not any(s.startswith("UPDATE") for s in statement_log)


def test_edit_type_and_category_together(user_client: TestClient) -> None:
    created = create(user_client, account(user_client))

    response = user_client.patch(
        f"{URL}/{created['id']}", json={"type": "income", "category_id": SALARY}
    )

    assert (response.json()["type"], response.json()["category_id"]) == ("income", SALARY)


def test_move_to_another_account(user_client: TestClient) -> None:
    source, target = account(user_client), account(user_client)
    created = create(user_client, source)

    response = user_client.patch(f"{URL}/{created['id']}", json={"account_id": target})

    assert response.json()["account_id"] == target
    assert user_client.get(f"/api/v1/accounts/{source}").json()["balance"] == "0.00"


@pytest.mark.parametrize(
    ("change", "code", "status"),
    [
        ({"type": "income"}, "category_type_mismatch", 422),
        ({"category_id": SALARY}, "category_type_mismatch", 422),
        ({"category_id": str(uuid.uuid4())}, "category_not_found", 404),
        ({"account_id": str(uuid.uuid4())}, "account_not_found", 404),
        ({"date": str(TODAY + timedelta(days=1))}, "date_in_future", 422),
        ({"amount": None}, "validation_error", 422),
        ({"currency": "USD"}, "validation_error", 422),
    ],
)
def test_edit_refusals(
    user_client: TestClient, change: dict[str, Any], code: str, status: int
) -> None:
    created = create(user_client, account(user_client))

    response = user_client.patch(f"{URL}/{created['id']}", json=change)

    assert (response.status_code, response.json()["code"]) == (status, code)
    assert user_client.get(f"{URL}/{created['id']}").json() == created


def test_move_to_another_currency_is_refused(user_client: TestClient) -> None:
    """RC-01: a move keeps the currency."""
    created = create(user_client, account(user_client))
    usd = account(user_client, "USD")

    response = user_client.patch(f"{URL}/{created['id']}", json={"account_id": usd})

    assert (response.status_code, response.json()["code"]) == (422, "currency_mismatch")


def test_edits_on_an_archived_account_are_refused(user_client: TestClient) -> None:
    """FR-ACC-08: the resulting account must be active, also when it does not change."""
    acc, active = account(user_client), account(user_client)
    created = create(user_client, acc)
    user_client.post(f"/api/v1/accounts/{acc}/archive")

    stay = user_client.patch(f"{URL}/{created['id']}", json={"amount": "1.00"})
    move_in = create(user_client, active)
    into_archived = user_client.patch(f"{URL}/{move_in['id']}", json={"account_id": acc})
    move_out = user_client.patch(f"{URL}/{created['id']}", json={"account_id": active})

    assert (stay.status_code, stay.json()["code"]) == (422, "account_archived")
    assert into_archived.json()["code"] == "account_archived"
    assert move_out.status_code == 200  # the archived source is not locked or checked


def test_edit_lock_order(user_client: TestClient, statement_log: StatementLog) -> None:
    """ADR-0024 item 8: unlocked read, category, account FOR SHARE, entry FOR UPDATE last."""
    created = create(user_client, account(user_client))
    statement_log.clear()

    user_client.patch(f"{URL}/{created['id']}", json={"category_id": RENT})

    locks = [s.rsplit(" FOR ", 1)[1] for s in statement_log if " FOR " in s]
    assert locks == ["KEY SHARE", "KEY SHARE", "SHARE", "UPDATE"]


def test_edit_and_delete_refuse_transfer_legs(
    user_client: TestClient, user_id: uuid.UUID, db_connection: Connection
) -> None:
    a, b = account(user_client), account(user_client)
    transfer = db_connection.execute(
        text("INSERT INTO transfers (user_id, from_account_id, to_account_id, currency, amount, "
             "transfer_date) VALUES (:u, :a, :b, 'EGP', 5, '2026-12-02') RETURNING id"),
        {"u": user_id, "a": a, "b": b},
    ).scalar_one()  # fmt: skip
    leg = db_connection.execute(
        text("INSERT INTO ledger_entries (user_id, account_id, currency, kind, amount, "
             "entry_date, transfer_id) VALUES (:u, :a, 'EGP', 'transfer_out', 5, '2026-12-02', :t) "
             "RETURNING id"),
        {"u": user_id, "a": a, "t": transfer},
    ).scalar_one()  # fmt: skip

    assert user_client.get(f"{URL}/{leg}").status_code == 404
    assert user_client.patch(f"{URL}/{leg}", json={"amount": "1.00"}).status_code == 404
    assert user_client.delete(f"{URL}/{leg}").status_code == 404


# E-23 delete


def test_delete(user_client: TestClient, db_connection: Connection) -> None:
    acc = account(user_client)
    created = create(user_client, acc)
    user_client.post(f"/api/v1/accounts/{acc}/archive")  # deleting needs no active account

    assert user_client.delete(f"{URL}/{created['id']}").status_code == 204
    assert user_client.get(f"{URL}/{created['id']}").status_code == 404
    assert user_client.delete(f"{URL}/{created['id']}").status_code == 404


def test_anonymous_is_401(rollback_app: FastAPI) -> None:
    with TestClient(rollback_app, raise_server_exceptions=False) as anonymous:
        assert anonymous.get(URL).status_code == 401
        assert anonymous.post(URL, json={}).status_code == 401
