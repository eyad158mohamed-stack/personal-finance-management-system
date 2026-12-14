"""Transfers E-24 to E-28 (D5 §6.4; FR-TRF-01 to 07, AC-06, AC-12, RC-01; ADR-0004, ADR-0024
items 6 and 9, ADR-0033 item 4; DR-09) through the real app, rollback-isolated."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection, event, text

from app.core.clock import FixedClock
from tests.conftest import StatementLog
from tests.support import bearer, insert_user

pytestmark = pytest.mark.api

URL = "/api/v1/transfers"
NOW = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
TODAY = NOW.date()


@pytest.fixture(autouse=True)
def clock(rollback_app: FastAPI) -> FixedClock:
    fixed = FixedClock(NOW)
    rollback_app.state.clock = fixed
    return fixed


def account(client: TestClient, currency: str = "EGP") -> str:
    response = client.post(
        "/api/v1/accounts",
        json={"name": uuid.uuid4().hex[:8], "type": "cash", "currency": currency},
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def balance(client: TestClient, account_id: str) -> str:
    return str(client.get(f"/api/v1/accounts/{account_id}").json()["balance"])


def create(client: TestClient, source: str, target: str, **body: Any) -> dict[str, Any]:
    payload = {"from_account_id": source, "to_account_id": target, "amount": "40.00",
               "date": str(TODAY), **body}  # fmt: skip
    response = client.post(URL, json=payload)
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def legs(connection: Connection, transfer_id: str) -> list[tuple[str, str, str, str]]:
    rows = connection.execute(
        text("SELECT kind, account_id, amount, entry_date FROM ledger_entries "
             "WHERE transfer_id = :t ORDER BY kind DESC"),
        {"t": transfer_id},
    ).all()  # fmt: skip
    return [(k, str(a), f"{m:.2f}", str(d)) for k, a, m, d in rows]


def test_create_writes_the_header_and_two_legs(
    user_client: TestClient, db_connection: Connection
) -> None:
    a, b = account(user_client), account(user_client)

    response = user_client.post(URL, json={"from_account_id": a, "to_account_id": b,
                                           "amount": "40.00", "date": "2026-12-14",
                                           "description": "Savings"})  # fmt: skip

    assert response.status_code == 201
    body = response.json()
    assert response.headers["location"] == f"{URL}/{body['id']}"
    assert set(body) == {
        "id",
        "from_account_id",
        "to_account_id",
        "amount",
        "currency",
        "date",
        "description",
        "created_at",
        "updated_at",
    }  # fmt: skip  (no legs: DR-09)
    assert (body["currency"], body["amount"]) == ("EGP", "40.00")
    assert legs(db_connection, body["id"]) == [
        ("transfer_out", a, "40.00", "2026-12-14"),
        ("transfer_in", b, "40.00", "2026-12-14"),
    ]
    assert (balance(user_client, a), balance(user_client, b)) == ("-40.00", "40.00")
    # Legs are not transactions (D5 E-20).
    assert user_client.get("/api/v1/transactions").json()["total"] == 0


@pytest.mark.parametrize(
    ("case", "code", "status"),
    [
        ("same", "same_account", 422),
        ("currency", "currency_mismatch", 422),
        ("missing", "account_not_found", 404),
        ("foreign", "account_not_found", 404),
        ("archived", "account_archived", 422),
        ("future", "date_in_future", 422),
    ],
)
def test_create_refusals(
    user_client: TestClient, db_connection: Connection, case: str, code: str, status: int
) -> None:
    a, b = account(user_client), account(user_client)
    body: dict[str, Any] = {"from_account_id": a, "to_account_id": b, "amount": "1.00",
                            "date": str(TODAY)}  # fmt: skip
    if case == "same":
        body["to_account_id"] = a
    elif case == "currency":
        body["to_account_id"] = account(user_client, "USD")
    elif case == "missing":
        body["to_account_id"] = str(uuid.uuid4())
    elif case == "foreign":
        other = insert_user(db_connection)
        body["to_account_id"] = str(db_connection.execute(
            text("INSERT INTO accounts (user_id, name, type, currency) "
                 "VALUES (:u, 'x', 'cash', 'EGP') RETURNING id"), {"u": other},
        ).scalar_one())  # fmt: skip
    elif case == "archived":
        user_client.post(f"/api/v1/accounts/{b}/archive")
    else:
        body["date"] = str(TODAY + timedelta(days=1))

    response = user_client.post(URL, json=body)

    assert (response.status_code, response.json()["code"]) == (status, code)
    assert db_connection.execute(text("SELECT count(*) FROM transfers")).scalar_one() == 0


@pytest.mark.parametrize(
    "change", [{"amount": "0.00"}, {"amount": 5}, {"description": "x" * 256}, {"currency": "EGP"}]
)
def test_create_shape_errors(user_client: TestClient, change: dict[str, Any]) -> None:
    a, b = account(user_client), account(user_client)
    body = {"from_account_id": a, "to_account_id": b, "amount": "1.00", "date": str(TODAY),
            **change}  # fmt: skip

    assert user_client.post(URL, json=body).status_code == 422


def test_create_locks_both_accounts_in_id_order(
    user_client: TestClient, db_connection: Connection
) -> None:
    """ADR-0024 item 6: one statement per account, ascending ID, whatever the request order."""
    a, b = account(user_client), account(user_client)
    locked: list[str] = []

    def record(_c: Any, _cur: Any, statement: str, parameters: Any, *_: Any) -> None:
        if statement.rstrip().endswith("FOR SHARE") and "accounts" in statement:
            locked.append(str(next(v for k, v in parameters.items() if k.startswith("id"))))

    event.listen(db_connection, "before_cursor_execute", record)
    try:
        create(user_client, max(a, b), min(a, b))
    finally:
        event.remove(db_connection, "before_cursor_execute", record)

    assert locked == [min(a, b), max(a, b)]


def test_list_filters_and_sorts(user_client: TestClient) -> None:
    a, b, c = account(user_client), account(user_client), account(user_client)
    t1 = create(user_client, a, b, date="2026-12-01")
    t2 = create(user_client, b, c, date="2026-12-10")
    t3 = create(user_client, c, a, date="2026-12-05")

    def ids(**params: Any) -> list[str]:
        response = user_client.get(URL, params=params)
        assert response.status_code == 200, response.text
        return [t["id"] for t in response.json()["items"]]

    assert ids() == [t2["id"], t3["id"], t1["id"]]
    assert ids(sort="date") == [t1["id"], t3["id"], t2["id"]]
    assert ids(account_id=a) == [t3["id"], t1["id"]]  # either side
    assert ids(date_from="2026-12-02", date_to="2026-12-09") == [t3["id"]]
    assert ids(account_id=str(uuid.uuid4())) == []
    for params in (
        {"sort": "amount"},
        {"q": "x"},
        {"type": "income"},
        {"date_from": "2026-12-02", "date_to": "2026-12-01"},
    ):
        assert user_client.get(URL, params=params).status_code == 422


def test_edit_updates_header_and_both_legs(
    user_client: TestClient, db_connection: Connection, statement_log: StatementLog
) -> None:
    a, b = account(user_client), account(user_client)
    created = create(user_client, a, b, description="old")
    statement_log.clear()

    response = user_client.patch(f"{URL}/{created['id']}",
                                 json={"amount": "55.00", "date": "2026-12-12"})  # fmt: skip

    assert response.status_code == 200
    body = response.json()
    assert (body["amount"], body["date"], body["description"]) == ("55.00", "2026-12-12", "old")
    assert legs(db_connection, created["id"]) == [
        ("transfer_out", a, "55.00", "2026-12-12"),
        ("transfer_in", b, "55.00", "2026-12-12"),
    ]
    # ADR-0024 item 9: accounts FOR SHARE, then the header FOR UPDATE, then header, out, in.
    locks = [s.rsplit(" FOR ", 1)[1] for s in statement_log if " FOR " in s]
    assert locks == ["KEY SHARE", "SHARE", "SHARE", "UPDATE"]
    updates = [s for s in statement_log if s.startswith("UPDATE")]
    assert [u.split()[1] for u in updates] == ["transfers", "ledger_entries", "ledger_entries"]
    assert "description" not in updates[0]


def test_description_only_edit_touches_the_legs_updated_at(
    user_client: TestClient, statement_log: StatementLog
) -> None:
    """ADR-0033 item 4: the legs still get `SET updated_at`."""
    created = create(user_client, account(user_client), account(user_client))
    statement_log.clear()

    response = user_client.patch(f"{URL}/{created['id']}", json={"description": None})

    assert response.json()["description"] is None
    updates = [s for s in statement_log if s.startswith("UPDATE")]
    assert len(updates) == 3
    assert all("amount" not in u and "entry_date" not in u for u in updates[1:])


def test_empty_edit_writes_nothing(user_client: TestClient, statement_log: StatementLog) -> None:
    created = create(user_client, account(user_client), account(user_client))
    statement_log.clear()

    assert user_client.patch(f"{URL}/{created['id']}", json={}).json() == created
    assert not any(s.startswith("UPDATE") for s in statement_log)


@pytest.mark.parametrize(
    ("change", "code", "status"),
    [
        ({"date": str(TODAY + timedelta(days=1))}, "date_in_future", 422),
        ({"amount": None}, "validation_error", 422),
        ({"from_account_id": str(uuid.uuid4())}, "validation_error", 422),
    ],
)
def test_edit_refusals(
    user_client: TestClient, change: dict[str, Any], code: str, status: int
) -> None:
    created = create(user_client, account(user_client), account(user_client))

    response = user_client.patch(f"{URL}/{created['id']}", json=change)

    assert (response.status_code, response.json()["code"]) == (status, code)
    assert user_client.get(f"{URL}/{created['id']}").json() == created


def test_edit_with_an_archived_account_is_refused_but_delete_works(
    user_client: TestClient, db_connection: Connection
) -> None:
    a, b = account(user_client), account(user_client)
    created = create(user_client, a, b)
    user_client.post(f"/api/v1/accounts/{a}/archive")

    edit = user_client.patch(f"{URL}/{created['id']}", json={"amount": "1.00"})

    assert (edit.status_code, edit.json()["code"]) == (422, "account_archived")
    assert user_client.delete(f"{URL}/{created['id']}").status_code == 204
    assert legs(db_connection, created["id"]) == []  # the legs cascade
    assert user_client.delete(f"{URL}/{created['id']}").status_code == 404


def test_a_missing_leg_is_a_generic_500_and_nothing_is_written(
    user_client: TestClient, db_connection: Connection
) -> None:
    """ADR-0024 item 9 step 5: each statement must affect exactly one row."""
    created = create(user_client, account(user_client), account(user_client))
    db_connection.execute(
        text("DELETE FROM ledger_entries WHERE transfer_id = :t AND kind = 'transfer_in'"),
        {"t": created["id"]},
    )

    response = user_client.patch(f"{URL}/{created['id']}", json={"amount": "9.00"})

    assert (response.status_code, response.json()["code"]) == (500, "internal_error")
    assert user_client.get(f"{URL}/{created['id']}").json()["amount"] == "40.00"


def test_isolation(
    rollback_app: FastAPI, user_client: TestClient, db_connection: Connection
) -> None:
    created = create(user_client, account(user_client), account(user_client))
    stranger = insert_user(db_connection)
    with TestClient(rollback_app, raise_server_exceptions=False, headers=bearer(stranger)) as other:
        for response in (
            other.get(f"{URL}/{created['id']}"),
            other.patch(f"{URL}/{created['id']}", json={"amount": "1.00"}),
            other.delete(f"{URL}/{created['id']}"),
        ):
            assert (response.status_code, response.json()["code"]) == (404, "transfer_not_found")
        assert other.get(URL).json()["total"] == 0
        assert other.post(URL, json={}).status_code == 422
    with TestClient(rollback_app, raise_server_exceptions=False) as anonymous:
        assert anonymous.get(URL).status_code == 401
