"""Accounts E-12 to E-18 (D5 §6.2) through the real app on PostgreSQL, rollback-isolated."""

import uuid
from collections.abc import Callable
from decimal import Decimal
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from tests.conftest import StatementLog
from tests.support import bearer, insert_user

pytestmark = pytest.mark.api

URL = "/api/v1/accounts"
GROCERIES = "00000000-0000-4000-8000-000000000101"
SALARY = "00000000-0000-4000-8000-000000000001"


def create(client: TestClient, **body: Any) -> dict[str, Any]:
    response = client.post(URL, json={"name": "Cash", "type": "cash", **body})
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def add_entry(
    connection: Connection, user_id: uuid.UUID, account: dict[str, Any], kind: str, amount: str
) -> None:
    category = {"income": SALARY, "expense": GROCERIES}[kind]
    connection.execute(
        text(
            "INSERT INTO ledger_entries (user_id, account_id, currency, kind, amount, entry_date, "
            "category_id) VALUES (:u, :a, :c, :k, CAST(:amount AS numeric), '2026-12-01', :cat)"
        ),
        {
            "u": user_id,
            "a": account["id"],
            "c": account["currency"],
            "k": kind,
            "amount": amount,
            "cat": category,
        },
    )


def add_transfer(
    connection: Connection,
    user_id: uuid.UUID,
    source: dict[str, Any],
    target: dict[str, Any],
    amount: str,
) -> None:
    transfer = connection.execute(
        text(
            "INSERT INTO transfers (user_id, from_account_id, to_account_id, currency, amount, "
            "transfer_date) VALUES (:u, :f, :t, :c, CAST(:amount AS numeric), '2026-12-02') "
            "RETURNING id"
        ),
        {
            "u": user_id,
            "f": source["id"],
            "t": target["id"],
            "c": source["currency"],
            "amount": amount,
        },
    ).scalar_one()
    for kind, account in (("transfer_out", source), ("transfer_in", target)):
        connection.execute(
            text(
                "INSERT INTO ledger_entries (user_id, account_id, currency, kind, amount, "
                "entry_date, transfer_id) VALUES (:u, :a, :c, :k, CAST(:amount AS numeric), "
                "'2026-12-02', :t)"
            ),
            {
                "u": user_id,
                "a": account["id"],
                "c": source["currency"],
                "k": kind,
                "amount": amount,
                "t": transfer,
            },
        )


# E-12 create


def test_create_returns_201_location_and_the_account(user_client: TestClient) -> None:
    response = user_client.post(URL, json={"name": "  Wallet  ", "type": "cash"})

    assert response.status_code == 201
    body = response.json()
    assert response.headers["location"] == f"{URL}/{body['id']}"
    assert response.headers["cache-control"] == "no-store"
    assert body["name"] == "Wallet"  # G-13: trimmed
    assert body["currency"] == "EGP"  # the user's default currency (FR-ACC-01)
    assert body["opening_balance"] == "0.00"
    assert body["balance"] == "0.00"
    assert body["archived"] is False
    assert body["archived_at"] is None
    assert body["created_at"].endswith("Z")
    assert set(body) == {
        "id",
        "name",
        "type",
        "currency",
        "opening_balance",
        "balance",
        "archived",
        "archived_at",
        "created_at",
        "updated_at",
    }


def test_create_with_currency_and_negative_opening_balance(user_client: TestClient) -> None:
    body = create(
        user_client, currency="usd", opening_balance="-999999999999.99", type="credit_card"
    )

    assert body["currency"] == "USD"
    assert body["opening_balance"] == "-999999999999.99"  # T-MON-5
    assert body["balance"] == "-999999999999.99"


def test_t_mon_5_opening_balance_round_trip(user_client: TestClient) -> None:
    body = create(user_client, opening_balance="12.5")

    assert body["opening_balance"] == "12.50"
    assert user_client.get(f"{URL}/{body['id']}").json()["opening_balance"] == "12.50"


@pytest.mark.parametrize("value", ["1.005", "0.001", "-0.005", "1.000", 12.5, "1e3"])
def test_t_mon_1_opening_balance_rejects_bad_money(
    user_client: TestClient, db_connection: Connection, value: object
) -> None:
    response = user_client.post(URL, json={"name": "X", "type": "cash", "opening_balance": value})

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    # T-MON-2: nothing written.
    assert db_connection.execute(text("SELECT count(*) FROM accounts")).scalar_one() == 0


def test_create_refuses_an_unsupported_currency(user_client: TestClient) -> None:
    response = user_client.post(URL, json={"name": "X", "type": "cash", "currency": "JPY"})

    assert response.status_code == 422
    assert response.json()["code"] == "unsupported_currency"


@pytest.mark.parametrize(
    "body",
    [
        {"name": "", "type": "cash"},
        {"name": "   ", "type": "cash"},
        {"name": "x" * 101, "type": "cash"},
        {"name": "X", "type": "loan"},
        {"name": "X"},
        {"name": "X", "type": "cash", "balance": "1.00"},
        {"name": "X", "type": "cash", "currency": None},
    ],
)
def test_create_validation(user_client: TestClient, body: dict[str, Any]) -> None:
    response = user_client.post(URL, json=body)

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_names_are_unique_per_user_and_case_sensitive(
    user_client: TestClient, rollback_app: FastAPI, db_connection: Connection
) -> None:
    create(user_client)

    duplicate = user_client.post(URL, json={"name": "Cash", "type": "savings"})
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "account_name_taken"
    assert user_client.post(URL, json={"name": "cash", "type": "cash"}).status_code == 201

    other = insert_user(db_connection)
    with TestClient(rollback_app, headers=bearer(other)) as other_client:
        assert other_client.post(URL, json={"name": "Cash", "type": "cash"}).status_code == 201


# E-13 list, E-14 get


def test_list_is_sorted_paginated_and_filtered(user_client: TestClient) -> None:
    for name in ("b", "a", "c"):
        create(user_client, name=name)
    archived = create(user_client, name="d")
    user_client.post(f"{URL}/{archived['id']}/archive")

    page = user_client.get(URL, params={"page_size": 2, "page": 2}).json()
    assert [a["name"] for a in page["items"]] == ["c", "d"]
    assert (page["total"], page["page"], page["page_size"]) == (4, 2, 2)
    assert user_client.get(URL, params={"page": 9}).json()["items"] == []

    assert [
        a["name"] for a in user_client.get(URL, params={"archived": "true"}).json()["items"]
    ] == ["d"]
    assert user_client.get(URL, params={"archived": "false"}).json()["total"] == 3


@pytest.mark.parametrize(
    "params", [{"page": 0}, {"page_size": 0}, {"page_size": 101}, {"archived": "maybe"}, {"x": 1}]
)
def test_list_query_validation(user_client: TestClient, params: dict[str, Any]) -> None:
    response = user_client.get(URL, params=params)

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"


def test_another_users_account_is_not_found(
    user_client: TestClient, rollback_app: FastAPI, db_connection: Connection
) -> None:
    other = insert_user(db_connection)
    with TestClient(rollback_app, headers=bearer(other)) as other_client:
        foreign = create(other_client)

    assert user_client.get(URL).json()["total"] == 0
    for response in (
        user_client.get(f"{URL}/{foreign['id']}"),
        user_client.patch(f"{URL}/{foreign['id']}", json={"name": "Mine"}),
        user_client.patch(f"{URL}/{foreign['id']}", json={}),
        user_client.post(f"{URL}/{foreign['id']}/archive"),
        user_client.post(f"{URL}/{foreign['id']}/unarchive"),
        user_client.delete(f"{URL}/{foreign['id']}"),
        user_client.get(f"{URL}/{uuid.uuid4()}"),
    ):
        assert response.status_code == 404
        assert response.json()["code"] == "account_not_found"


def test_malformed_account_id_is_422(user_client: TestClient) -> None:
    response = user_client.get(f"{URL}/not-a-uuid")

    assert response.status_code == 422


def test_balance_follows_fr_acc_04(
    user_client: TestClient, db_connection: Connection, user_id: uuid.UUID
) -> None:
    wallet = create(user_client, name="Wallet", opening_balance="100.00")
    bank = create(user_client, name="Bank", opening_balance="-50.00")
    add_entry(db_connection, user_id, wallet, "income", "20.10")
    add_entry(db_connection, user_id, wallet, "expense", "5.05")
    add_transfer(db_connection, user_id, wallet, bank, "30.00")

    assert user_client.get(f"{URL}/{wallet['id']}").json()["balance"] == "85.05"
    balances = {a["name"]: a["balance"] for a in user_client.get(URL).json()["items"]}
    assert balances == {"Wallet": "85.05", "Bank": "-20.00"}


def test_t_agg_1_balance_beyond_the_individual_limit_is_exact(
    user_client: TestClient, db_connection: Connection, user_id: uuid.UUID
) -> None:
    account = create(user_client, opening_balance="999999999999.99")
    for _ in range(3):
        add_entry(db_connection, user_id, account, "income", "999999999999.99")

    assert user_client.get(f"{URL}/{account['id']}").json()["balance"] == "3999999999999.96"


def test_t_agg_2_balance_outside_the_aggregate_range_is_a_controlled_422(
    user_client: TestClient, db_connection: Connection, user_id: uuid.UUID
) -> None:
    """D8: unreachable through valid inputs at SRS scale, so the entries are inserted directly:
    1,000,001 entries of the individual maximum exceed 999,999,999,999,999,999.99."""
    account = create(user_client)
    db_connection.execute(
        text(
            "INSERT INTO ledger_entries (user_id, account_id, currency, kind, amount, entry_date, "
            "category_id) SELECT :u, :a, 'EGP', 'income', 999999999999.99, '2026-12-01', :c "
            "FROM generate_series(1, 1000001)"
        ),
        {"u": user_id, "a": account["id"], "c": SALARY},
    )

    for response in (user_client.get(f"{URL}/{account['id']}"), user_client.get(URL)):
        assert response.status_code == 422
        body = response.json()
        assert body["code"] == "aggregate_out_of_range"
        assert "items" not in body  # no partial body


# E-15 update


def test_rename(user_client: TestClient) -> None:
    account = create(user_client)

    response = user_client.patch(f"{URL}/{account['id']}", json={"name": " Pocket "})

    assert response.status_code == 200
    assert response.json()["name"] == "Pocket"


def test_rename_to_a_taken_name_is_409(user_client: TestClient) -> None:
    create(user_client, name="A")
    account = create(user_client, name="B")

    response = user_client.patch(f"{URL}/{account['id']}", json={"name": "A"})

    assert response.status_code == 409
    assert response.json()["code"] == "account_name_taken"


@pytest.mark.parametrize(
    "body",
    [
        {"name": None},
        {"currency": None},
        {"type": "cash"},
        {"opening_balance": "1.00"},
        {"name": ""},
        {"currency": "XXX"},
    ],
)
def test_update_validation(user_client: TestClient, body: dict[str, Any]) -> None:
    account = create(user_client)

    response = user_client.patch(f"{URL}/{account['id']}", json=body)

    assert response.status_code == 422


def test_currency_changes_until_the_account_is_used(
    user_client: TestClient, db_connection: Connection, user_id: uuid.UUID
) -> None:
    account = create(user_client)
    changed = user_client.patch(f"{URL}/{account['id']}", json={"currency": "usd"})
    assert changed.status_code == 200
    assert changed.json()["currency"] == "USD"

    add_entry(db_connection, user_id, changed.json(), "expense", "1.00")
    locked = user_client.patch(f"{URL}/{account['id']}", json={"currency": "EGP"})
    assert locked.status_code == 409
    assert locked.json()["code"] == "account_currency_locked"
    # The stored currency, sent again, is not a change (FR-ACC-07).
    assert user_client.patch(f"{URL}/{account['id']}", json={"currency": "USD"}).status_code == 200


def test_transfer_legs_also_lock_the_currency(
    user_client: TestClient, db_connection: Connection, user_id: uuid.UUID
) -> None:
    source, target = create(user_client, name="S"), create(user_client, name="T")
    add_transfer(db_connection, user_id, source, target, "1.00")

    response = user_client.patch(f"{URL}/{target['id']}", json={"currency": "USD"})

    assert response.status_code == 409
    assert response.json()["code"] == "account_currency_locked"


def _stored_updated_at(connection: Connection, account_id: str) -> object:
    return connection.execute(
        text("SELECT updated_at FROM accounts WHERE id = :i"), {"i": account_id}
    ).scalar_one()


def test_t_upd_1_partial_update_statements(
    user_client: TestClient, db_connection: Connection, statement_log: StatementLog
) -> None:
    """ADR-0033 r2 item 5 for accounts: (a) changed value, (b) same value, (c) empty PATCH."""
    account = create(user_client)
    url = f"{URL}/{account['id']}"

    statement_log.clear()
    assert user_client.patch(url, json={"name": "Other"}).status_code == 200  # (a)
    (changed,) = statement_log.matching("UPDATE accounts")
    assert "SET name=" in changed and "updated_at=now()" in changed
    assert "currency=" not in changed

    statement_log.clear()
    assert user_client.patch(url, json={"name": "Other"}).status_code == 200  # (b)
    (same,) = statement_log.matching("UPDATE accounts")
    assert "SET name=" in same and "updated_at=now()" in same

    before = _stored_updated_at(db_connection, account["id"])
    statement_log.clear()
    response = user_client.patch(url, json={})  # (c), DR-05
    assert response.status_code == 200
    assert response.json()["name"] == "Other"
    assert statement_log.matching("UPDATE") == []
    assert _stored_updated_at(db_connection, account["id"]) == before


# E-16, E-17 archive and unarchive


def test_archive_and_unarchive_are_idempotent(
    user_client: TestClient, db_connection: Connection
) -> None:
    account = create(user_client)
    url = f"{URL}/{account['id']}"

    first = user_client.post(f"{url}/archive").json()
    assert first["archived"] is True and first["archived_at"] is not None
    again = user_client.post(f"{url}/archive").json()
    assert again["archived_at"] == first["archived_at"]  # kept, nothing written
    assert again["updated_at"] == first["updated_at"]

    restored = user_client.post(f"{url}/unarchive").json()
    assert restored["archived"] is False and restored["archived_at"] is None
    assert user_client.post(f"{url}/unarchive").json()["archived"] is False


# E-18 delete


def test_delete_an_unused_account(user_client: TestClient) -> None:
    account = create(user_client)

    response = user_client.delete(f"{URL}/{account['id']}")

    assert response.status_code == 204
    assert response.content == b""
    assert user_client.get(f"{URL}/{account['id']}").status_code == 404


def test_delete_a_used_account_is_409(
    user_client: TestClient, db_connection: Connection, user_id: uuid.UUID
) -> None:
    source, target = create(user_client, name="S"), create(user_client, name="T")
    add_entry(db_connection, user_id, source, "income", "1.00")
    add_transfer(db_connection, user_id, target, create(user_client, name="U"), "1.00")

    for account in (source, target):
        response = user_client.delete(f"{URL}/{account['id']}")
        assert response.status_code == 409
        assert response.json()["code"] == "account_in_use"


def test_delete_locks_the_account_before_the_in_use_check(
    user_client: TestClient, statement_log: StatementLog
) -> None:
    """ADR-0024 item 7 (DP-16): user FOR KEY SHARE, account FOR UPDATE, check, delete."""
    account = create(user_client)
    statement_log.clear()

    user_client.delete(f"{URL}/{account['id']}")

    order = [
        next(i for i, s in enumerate(statement_log) if fragment in s)
        for fragment in (
            "FOR KEY SHARE",
            "FROM accounts",
            "FROM ledger_entries",
            "DELETE FROM accounts",
        )
    ]
    assert order == sorted(order)
    assert "FOR UPDATE" in statement_log[order[1]]


# Authentication (D5 §2.1)


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer nonsense"}, {"Authorization": "Basic abc"}],
)
def test_missing_or_bad_token_is_401(rollback_app: FastAPI, headers: dict[str, str]) -> None:
    with TestClient(rollback_app, headers=headers) as client:
        response = client.post(URL, json={"name": 1})  # an invalid body still gets 401

    assert response.status_code == 401
    assert response.json()["code"] == "authentication_failed"
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.headers["cache-control"] == "no-store"


def test_a_token_for_a_user_who_is_gone_is_401(rollback_app: FastAPI) -> None:
    with TestClient(rollback_app, headers=bearer(uuid.uuid4())) as client:
        for response in (client.get(URL), client.post(URL, json={"name": "X", "type": "cash"})):
            assert response.status_code == 401
            assert response.json()["code"] == "authentication_failed"


def test_t_lock_8_user_lock_only_on_write_routes(
    user_client: TestClient, statement_log: StatementLog
) -> None:
    """ADR-0024 item 4: A-W routes start with the user FOR KEY SHARE; A-R routes lock nothing."""
    account = create(user_client)
    url = f"{URL}/{account['id']}"
    writes: list[Callable[[], object]] = [
        lambda: user_client.post(URL, json={"name": "New", "type": "cash"}),
        lambda: user_client.patch(url, json={"name": "Renamed"}),
        lambda: user_client.post(f"{url}/archive"),
        lambda: user_client.post(f"{url}/unarchive"),
        lambda: user_client.delete(url),
    ]
    for write in writes:
        statement_log.clear()
        write()
        assert "FROM users" in statement_log[0] and statement_log[0].endswith("FOR KEY SHARE")
        assert len(statement_log.matching("FROM users")) == 1

    reads: list[Callable[[], object]] = [
        lambda: user_client.get(URL),
        lambda: user_client.get(f"{URL}/{uuid.uuid4()}"),
    ]
    for read in reads:
        statement_log.clear()
        read()
        assert not any("FOR " in s for s in statement_log.matching("FROM users"))


def test_balance_uses_exact_decimal(
    user_client: TestClient, db_connection: Connection, user_id: uuid.UUID
) -> None:
    account = create(user_client, opening_balance="0.10")
    add_entry(db_connection, user_id, account, "income", "0.20")

    assert Decimal(user_client.get(f"{URL}/{account['id']}").json()["balance"]) == Decimal("0.30")


def _transfer_header_without_legs(
    connection: Connection, user_id: uuid.UUID, source: dict[str, Any], target: dict[str, Any]
) -> None:
    """A state the services never create (every transfer has two legs), so only the foreign
    key can catch it: this exercises the D3 §7.2 backstop through the API."""
    connection.execute(
        text(
            "INSERT INTO transfers (user_id, from_account_id, to_account_id, currency, amount, "
            "transfer_date) VALUES (:u, :f, :t, 'EGP', 1, '2026-12-02')"
        ),
        {"u": user_id, "f": source["id"], "t": target["id"]},
    )


def test_delete_backstop_maps_the_foreign_key_to_account_in_use(
    user_client: TestClient, db_connection: Connection, user_id: uuid.UUID
) -> None:
    source, target = create(user_client, name="S"), create(user_client, name="T")
    _transfer_header_without_legs(db_connection, user_id, source, target)

    response = user_client.delete(f"{URL}/{source['id']}")

    assert response.status_code == 409
    assert response.json()["code"] == "account_in_use"


def test_currency_backstop_maps_the_foreign_key_to_currency_locked(
    user_client: TestClient, db_connection: Connection, user_id: uuid.UUID
) -> None:
    source, target = create(user_client, name="S"), create(user_client, name="T")
    _transfer_header_without_legs(db_connection, user_id, source, target)

    response = user_client.patch(f"{URL}/{target['id']}", json={"currency": "USD"})

    assert response.status_code == 409
    assert response.json()["code"] == "account_currency_locked"


def test_an_out_of_range_balance_leaves_a_rename_unwritten(
    user_client: TestClient, db_connection: Connection, user_id: uuid.UUID
) -> None:
    """The 422 is raised inside the transaction, so the rename is rolled back (no partial
    effect behind an error response)."""
    account = create(user_client)
    db_connection.execute(
        text(
            "INSERT INTO ledger_entries (user_id, account_id, currency, kind, amount, entry_date, "
            "category_id) SELECT :u, :a, 'EGP', 'income', 999999999999.99, '2026-12-01', :c "
            "FROM generate_series(1, 1000001)"
        ),
        {"u": user_id, "a": account["id"], "c": SALARY},
    )

    response = user_client.patch(f"{URL}/{account['id']}", json={"name": "Renamed"})

    assert response.status_code == 422
    assert response.json()["code"] == "aggregate_out_of_range"
    name = db_connection.execute(
        text("SELECT name FROM accounts WHERE id = :i"), {"i": account["id"]}
    ).scalar_one()
    assert name == "Cash"
