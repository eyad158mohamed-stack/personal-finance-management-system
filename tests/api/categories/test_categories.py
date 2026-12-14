"""Categories E-29 to E-33 (D5 §6.5; FR-CAT-01 to 05, AC-07; ADR-0018, ADR-0024 item 5,
ADR-0026; DR-10) through the real app on PostgreSQL, rollback-isolated."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text

from tests.conftest import StatementLog
from tests.support import bearer, insert_user

pytestmark = pytest.mark.api

URL = "/api/v1/categories"
SALARY = "00000000-0000-4000-8000-000000000001"
GROCERIES = "00000000-0000-4000-8000-000000000101"
RENT = "00000000-0000-4000-8000-000000000102"


def create(client: TestClient, name: str = "Books", type: str = "expense") -> dict[str, Any]:
    response = client.post(URL, json={"name": name, "type": type})
    assert response.status_code == 201, response.text
    result: dict[str, Any] = response.json()
    return result


def add_account(connection: Connection, user_id: uuid.UUID) -> uuid.UUID:
    return uuid.UUID(
        str(
            connection.execute(
                text(
                    "INSERT INTO accounts (user_id, name, type, currency) "
                    "VALUES (:u, :n, 'cash', 'EGP') RETURNING id"
                ),
                {"u": user_id, "n": f"A{uuid.uuid4().hex[:8]}"},
            ).scalar_one()
        )
    )


def add_entry(
    connection: Connection, user_id: uuid.UUID, category_id: str, kind: str = "expense"
) -> uuid.UUID:
    account_id = add_account(connection, user_id)
    return uuid.UUID(
        str(
            connection.execute(
                text(
                    "INSERT INTO ledger_entries (user_id, account_id, currency, kind, amount, "
                    "entry_date, category_id) "
                    "VALUES (:u, :a, 'EGP', :k, 10, '2026-12-01', :c) RETURNING id"
                ),
                {"u": user_id, "a": account_id, "k": kind, "c": category_id},
            ).scalar_one()
        )
    )


def add_budget(
    connection: Connection, user_id: uuid.UUID, category_id: str, month: str = "2026-12-01"
) -> uuid.UUID:
    return uuid.UUID(
        str(
            connection.execute(
                text(
                    "INSERT INTO budgets (user_id, category_id, currency, month, amount) "
                    "VALUES (:u, :c, 'EGP', :m, 100) RETURNING id"
                ),
                {"u": user_id, "c": category_id, "m": month},
            ).scalar_one()
        )
    )


def category_of(connection: Connection, table: str, row_id: uuid.UUID) -> str:
    query = {
        "ledger_entries": "SELECT category_id FROM ledger_entries WHERE id = :i",
        "budgets": "SELECT category_id FROM budgets WHERE id = :i",
    }[table]
    return str(connection.execute(text(query), {"i": row_id}).scalar_one())


def exists(connection: Connection, category_id: str) -> bool:
    return bool(
        connection.execute(
            text("SELECT count(*) FROM categories WHERE id = :i"), {"i": category_id}
        ).scalar_one()
    )


# E-29, E-30 reads


def test_list_shows_system_and_own_sorted(
    user_client: TestClient, db_connection: Connection
) -> None:
    own = create(user_client, "apples")
    other = insert_user(db_connection)
    db_connection.execute(
        text("INSERT INTO categories (user_id, name, type) VALUES (:u, 'Hidden', 'expense')"),
        {"u": other},
    )

    response = user_client.get(URL, params={"page_size": 100})

    assert response.status_code == 200
    body = response.json()
    names = [(c["type"], c["name"]) for c in body["items"]]
    assert body["total"] == 11  # ten system categories and one own
    assert ("expense", "Hidden") not in names
    assert names[0] == ("expense", "apples")  # type, then lower-case name
    assert names == sorted(names, key=lambda t: (t[0], t[1].lower()))
    assert next(c for c in body["items"] if c["id"] == own["id"])["is_system"] is False
    assert next(c for c in body["items"] if c["id"] == GROCERIES)["is_system"] is True


def test_list_filters_by_type(user_client: TestClient) -> None:
    body = user_client.get(URL, params={"type": "income"}).json()

    assert body["total"] == 3
    assert {c["type"] for c in body["items"]} == {"income"}
    assert user_client.get(URL, params={"type": "other"}).status_code == 422


def test_get_system_own_and_foreign(user_client: TestClient, db_connection: Connection) -> None:
    own = create(user_client)
    other = insert_user(db_connection)
    foreign = db_connection.execute(
        text(
            "INSERT INTO categories (user_id, name, type) VALUES (:u, 'X', 'expense') RETURNING id"
        ),
        {"u": other},
    ).scalar_one()

    assert user_client.get(f"{URL}/{GROCERIES}").json()["name"] == "Groceries"
    assert user_client.get(f"{URL}/{own['id']}").json() == own
    missing = user_client.get(f"{URL}/{foreign}")
    assert missing.status_code == 404
    assert missing.json()["code"] == "category_not_found"
    assert user_client.get(f"{URL}/{uuid.uuid4()}").json() == missing.json()


# E-31 create


def test_create(user_client: TestClient) -> None:
    response = user_client.post(URL, json={"name": "  Books  ", "type": "expense"})

    assert response.status_code == 201
    body = response.json()
    assert response.headers["location"] == f"{URL}/{body['id']}"
    assert (body["name"], body["type"], body["is_system"]) == ("Books", "expense", False)


@pytest.mark.parametrize(
    ("name", "type"),
    [("books", "expense"), ("GROCERIES", "expense"), ("salary", "income")],
)
def test_names_clash_case_insensitively(user_client: TestClient, name: str, type: str) -> None:
    """FR-CAT-04: with the user's own and with a system category of the same type."""
    create(user_client, "Books")

    response = user_client.post(URL, json={"name": name, "type": type})

    assert response.status_code == 409
    assert response.json()["code"] == "category_name_taken"


def test_same_name_other_type_or_other_user_is_fine(
    user_client: TestClient, db_connection: Connection
) -> None:
    create(user_client, "Groceries", "income")  # the system one is an expense
    other = insert_user(db_connection)
    db_connection.execute(
        text("INSERT INTO categories (user_id, name, type) VALUES (:u, 'Books', 'expense')"),
        {"u": other},
    )

    create(user_client, "Books")


@pytest.mark.parametrize(
    "body",
    [
        {"name": "", "type": "expense"},
        {"name": "x" * 101, "type": "expense"},
        {"name": "A", "type": "transfer"},
        {"name": "A"},
        {"name": "A", "type": "expense", "user_id": str(uuid.uuid4())},
    ],
)
def test_create_shape_errors(user_client: TestClient, body: dict[str, Any]) -> None:
    assert user_client.post(URL, json=body).status_code == 422


# E-32 rename


def test_rename(user_client: TestClient) -> None:
    own = create(user_client)

    response = user_client.patch(f"{URL}/{own['id']}", json={"name": "Novels"})

    assert response.status_code == 200
    assert response.json()["name"] == "Novels"
    assert response.json()["updated_at"] >= own["updated_at"]


def test_rename_to_own_name_in_other_case(user_client: TestClient) -> None:
    own = create(user_client)

    assert user_client.patch(f"{URL}/{own['id']}", json={"name": "BOOKS"}).json()["name"] == "BOOKS"


def test_rename_refusals(user_client: TestClient, db_connection: Connection) -> None:
    own = create(user_client)
    create(user_client, "Games")
    other = insert_user(db_connection)
    foreign = db_connection.execute(
        text(
            "INSERT INTO categories (user_id, name, type) VALUES (:u, 'X', 'expense') RETURNING id"
        ),
        {"u": other},
    ).scalar_one()

    taken = user_client.patch(f"{URL}/{own['id']}", json={"name": "games"})
    system_clash = user_client.patch(f"{URL}/{own['id']}", json={"name": "rent"})
    system = user_client.patch(f"{URL}/{GROCERIES}", json={"name": "Food"})  # DR-10
    foreign_rename = user_client.patch(f"{URL}/{foreign}", json={"name": "Mine"})
    type_change = user_client.patch(f"{URL}/{own['id']}", json={"type": "income"})
    null_name = user_client.patch(f"{URL}/{own['id']}", json={"name": None})

    assert (taken.status_code, taken.json()["code"]) == (409, "category_name_taken")
    assert (system_clash.status_code, system_clash.json()["code"]) == (409, "category_name_taken")
    assert (system.status_code, system.json()["code"]) == (404, "category_not_found")
    assert foreign_rename.status_code == 404
    assert type_change.status_code == null_name.status_code == 422
    assert user_client.get(f"{URL}/{GROCERIES}").json()["name"] == "Groceries"


def test_empty_patch_writes_nothing(user_client: TestClient, statement_log: StatementLog) -> None:
    own = create(user_client)
    statement_log.clear()

    response = user_client.patch(f"{URL}/{own['id']}", json={})

    assert response.json() == own
    assert not any(s.startswith("UPDATE") for s in statement_log)


# E-33 delete


def test_delete_unused(user_client: TestClient, db_connection: Connection) -> None:
    own = create(user_client)

    assert user_client.delete(f"{URL}/{own['id']}").status_code == 204
    assert not exists(db_connection, own["id"])
    assert user_client.get(f"{URL}/{own['id']}").status_code == 404


@pytest.mark.parametrize("holder", ["entry", "budget"])
def test_delete_in_use_needs_a_replacement(
    user_client: TestClient, user_id: uuid.UUID, db_connection: Connection, holder: str
) -> None:
    own = create(user_client)
    if holder == "entry":
        add_entry(db_connection, user_id, own["id"])
    else:
        add_budget(db_connection, user_id, own["id"])

    response = user_client.delete(f"{URL}/{own['id']}")

    assert (response.status_code, response.json()["code"]) == (409, "category_in_use")
    assert exists(db_connection, own["id"])


def test_delete_refuses_system_and_foreign(
    user_client: TestClient, db_connection: Connection
) -> None:
    """DR-10: 404, and neither row is locked or changed."""
    other = insert_user(db_connection)
    foreign = db_connection.execute(
        text(
            "INSERT INTO categories (user_id, name, type) VALUES (:u, 'X', 'expense') RETURNING id"
        ),
        {"u": other},
    ).scalar_one()

    for target in (GROCERIES, foreign, uuid.uuid4()):
        response = user_client.delete(f"{URL}/{target}")
        assert (response.status_code, response.json()["code"]) == (404, "category_not_found")
    assert exists(db_connection, GROCERIES)


def test_delete_with_replacement_moves_entries_and_budgets(
    user_client: TestClient, user_id: uuid.UUID, db_connection: Connection
) -> None:
    own = create(user_client)
    entry = add_entry(db_connection, user_id, own["id"])
    budget = add_budget(db_connection, user_id, own["id"])
    other_user = insert_user(db_connection)
    untouched = add_budget(db_connection, other_user, GROCERIES)

    response = user_client.delete(f"{URL}/{own['id']}", params={"replacement_category_id": RENT})

    assert response.status_code == 204
    assert category_of(db_connection, "ledger_entries", entry) == RENT
    assert category_of(db_connection, "budgets", budget) == RENT
    assert category_of(db_connection, "budgets", untouched) == GROCERIES
    assert not exists(db_connection, own["id"])


def test_replacement_can_be_an_own_category(
    user_client: TestClient, user_id: uuid.UUID, db_connection: Connection
) -> None:
    first, second = create(user_client, "One"), create(user_client, "Two")
    entry = add_entry(db_connection, user_id, first["id"])

    response = user_client.delete(
        f"{URL}/{first['id']}", params={"replacement_category_id": second["id"]}
    )

    assert response.status_code == 204
    assert category_of(db_connection, "ledger_entries", entry) == second["id"]


def test_replacement_refusals(
    user_client: TestClient, user_id: uuid.UUID, db_connection: Connection
) -> None:
    own = create(user_client)
    entry = add_entry(db_connection, user_id, own["id"])
    other = insert_user(db_connection)
    foreign = db_connection.execute(
        text(
            "INSERT INTO categories (user_id, name, type) VALUES (:u, 'X', 'expense') RETURNING id"
        ),
        {"u": other},
    ).scalar_one()

    def delete(replacement: object) -> Any:
        return user_client.delete(
            f"{URL}/{own['id']}", params={"replacement_category_id": str(replacement)}
        )

    same = delete(own["id"])
    wrong_type = delete(SALARY)
    foreign_replacement = delete(foreign)
    missing = delete(uuid.uuid4())

    assert (same.status_code, same.json()["code"]) == (422, "replacement_is_same_category")
    assert (wrong_type.status_code, wrong_type.json()["code"]) == (422, "category_type_mismatch")
    assert (foreign_replacement.status_code, foreign_replacement.json()["code"]) == (
        404,
        "category_not_found",
    )
    assert missing.status_code == 404
    assert category_of(db_connection, "ledger_entries", entry) == own["id"]  # nothing moved
    assert exists(db_connection, own["id"])


def test_budget_clash_rolls_everything_back(
    user_client: TestClient, user_id: uuid.UUID, db_connection: Connection
) -> None:
    """FR-CAT-05, ADR-0026 item 1.4: entries were moved first, and are moved back."""
    own = create(user_client)
    entry = add_entry(db_connection, user_id, own["id"])
    add_budget(db_connection, user_id, own["id"])
    add_budget(db_connection, user_id, RENT)  # same month and currency

    response = user_client.delete(f"{URL}/{own['id']}", params={"replacement_category_id": RENT})

    assert (response.status_code, response.json()["code"]) == (409, "budget_reassignment_conflict")
    assert category_of(db_connection, "ledger_entries", entry) == own["id"]
    assert exists(db_connection, own["id"])


def test_same_category_is_refused_before_any_lock(
    user_client: TestClient, statement_log: StatementLog
) -> None:
    own = create(user_client)
    statement_log.clear()

    user_client.delete(f"{URL}/{own['id']}", params={"replacement_category_id": own["id"]})

    assert not any("categories" in s for s in statement_log)


def test_locks_are_separate_statements_in_id_order(
    user_client: TestClient, statement_log: StatementLog
) -> None:
    """ADR-0026 item 1.2: the lower ID first; the deleted one FOR UPDATE, the replacement FOR
    KEY SHARE (a system ID sorts first here)."""
    own = create(user_client)
    statement_log.clear()

    user_client.delete(f"{URL}/{own['id']}", params={"replacement_category_id": RENT})

    locks = [s for s in statement_log if "FROM categories" in s and " FOR " in s]
    assert len(locks) == 2
    assert locks[0].endswith("FOR KEY SHARE")
    assert locks[1].endswith("FOR UPDATE")


def test_writes_need_a_token(rollback_app: Any) -> None:
    with TestClient(rollback_app, raise_server_exceptions=False) as anonymous:
        assert anonymous.post(URL, json={"name": "A", "type": "expense"}).status_code == 401
        assert anonymous.get(URL).status_code == 401


def test_another_user_cannot_see_my_categories(
    rollback_app: Any, user_client: TestClient, db_connection: Connection
) -> None:
    own = create(user_client)
    stranger = insert_user(db_connection)
    with TestClient(rollback_app, raise_server_exceptions=False, headers=bearer(stranger)) as other:
        assert other.get(f"{URL}/{own['id']}").status_code == 404
        assert other.delete(f"{URL}/{own['id']}").status_code == 404
        assert other.patch(f"{URL}/{own['id']}", json={"name": "Mine"}).status_code == 404
