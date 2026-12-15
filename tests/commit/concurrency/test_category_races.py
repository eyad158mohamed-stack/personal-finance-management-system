"""T-CAT-1 to T-CAT-8, T-CAT-10, T-CAT-11, T-CAT-13 and T-EDIT-3, T-EDIT-4 (scope v0.7 §2.2a;
D4 v0.2 §6.4; ADR-0018, ADR-0024): category deletion with reassignment racing edits, creates
and other deletions."""

import uuid
from typing import Any

import pytest
from sqlalchemy import Engine, text

from tests.commit.concurrency.harness import (
    Request,
    World,
    first_write,
    paused_after,
    race,
    statement,
)

pytestmark = pytest.mark.commit

DELETE_CATEGORY = statement("DELETE FROM categories")


def delete(world: World, category: str, replacement: str) -> Request:
    return world.call(
        "DELETE",
        f"/categories/{world.ids[category]}",
        params={"replacement_category_id": world.ids[replacement]},
    )


def edit_txn(world: World, **body: str) -> Request:
    return world.call("PATCH", f"/transactions/{world.ids['txn']}", json=body)


def edit_budget(world: World, **body: str) -> Request:
    return world.call("PATCH", f"/budgets/{world.ids['budget']}", json=body)


def column(world: World, engine: Engine, table: str, name: str, row: str) -> str:
    sql = f"SELECT {name}::text FROM {table} WHERE id = :id"  # noqa: S608  (fixed names)
    return str(world.scalar(engine, sql, id=world.ids[row]))


def category_exists(world: World, engine: Engine, name: str) -> bool:
    return bool(
        world.scalar(engine, "SELECT count(*) FROM categories WHERE id = :c", c=world.ids[name])
    )


def entries_with(world: World, engine: Engine, name: str) -> int:
    return int(
        world.scalar(
            engine, "SELECT count(*) FROM ledger_entries WHERE category_id = :c", c=world.ids[name]
        )
    )


# T-CAT-1, T-CAT-4: an edit moving the row away from the deleted category


@pytest.mark.parametrize("edit_first", [True, False])
def test_cat_1_edit_changing_away_keeps_its_new_category(
    world: World, db_engine: Engine, edit_first: bool
) -> None:
    edit, deletion = edit_txn(world, category_id=world.ids["Z"]), delete(world, "X", "Y")
    if edit_first:
        e, d = race(world.app.state.engine, db_engine, edit, first_write, deletion)
    else:
        d, e = race(world.app.state.engine, db_engine, deletion, DELETE_CATEGORY, edit)

    assert (e.status_code, d.status_code) == (200, 204), (e.text, d.text)
    assert column(world, db_engine, "ledger_entries", "category_id", "txn") == world.ids["Z"]


@pytest.mark.parametrize("edit_first", [True, False])
def test_cat_4_budget_edit_changing_away_keeps_its_new_category(
    world: World, db_engine: Engine, edit_first: bool
) -> None:
    edit, deletion = edit_budget(world, category_id=world.ids["Z"]), delete(world, "X", "Y")
    if edit_first:
        e, d = race(world.app.state.engine, db_engine, edit, first_write, deletion)
    else:
        d, e = race(world.app.state.engine, db_engine, deletion, DELETE_CATEGORY, edit)

    assert (e.status_code, d.status_code) == (200, 204), (e.text, d.text)
    assert column(world, db_engine, "budgets", "category_id", "budget") == world.ids["Z"]


# T-CAT-2, T-CAT-5, T-EDIT-4: a write naming the category being deleted


@pytest.mark.parametrize(
    "write",
    [
        lambda w: w.call(
            "PATCH", f"/transactions/{w.ids['txn']}", json={"category_id": w.ids["Y"]}
        ),
        lambda w: w.call(
            "POST",
            "/transactions",
            json={
                "account_id": w.ids["A"],
                "type": "expense",
                "amount": "1.00",
                "date": "2026-01-03",
                "category_id": w.ids["Y"],
            },
        ),
        lambda w: w.call("PATCH", f"/budgets/{w.ids['budget']}", json={"category_id": w.ids["Y"]}),
        lambda w: w.call(
            "POST",
            "/budgets",
            json={
                "category_id": w.ids["Y"],
                "currency": "EGP",
                "month": "2026-04",
                "amount": "1.00",
            },
        ),
    ],
    ids=["txn-edit", "txn-create", "budget-edit", "budget-create"],
)
def test_cat_2_and_5_a_write_naming_the_deleted_category_gets_not_found(
    world: World, db_engine: Engine, write: Any
) -> None:
    """Deletion of Y holds Y `FOR UPDATE`; the write waits on its `FOR KEY SHARE`, then sees
    Y gone: 404 `category_not_found`, never a raw foreign-key error, and no orphan."""
    d, w = race(
        world.app.state.engine, db_engine, delete(world, "Y", "Z"), DELETE_CATEGORY, write(world)
    )

    assert d.status_code == 204, d.text
    assert (w.status_code, w.json()["code"]) == (404, "category_not_found")
    assert entries_with(world, db_engine, "Y") == 0


@pytest.mark.parametrize("budget", [False, True])
def test_cat_2_and_5_write_first_is_then_reassigned(
    world: World, db_engine: Engine, budget: bool
) -> None:
    """The write commits Y first; the deletion then waits and moves it to Z: no orphan."""
    write = (edit_budget if budget else edit_txn)(world, category_id=world.ids["Y"])
    w, d = race(world.app.state.engine, db_engine, write, first_write, delete(world, "Y", "Z"))

    assert (w.status_code, d.status_code) == (200, 204), (w.text, d.text)
    table, row = ("budgets", "budget") if budget else ("ledger_entries", "txn")
    assert column(world, db_engine, table, "category_id", row) == world.ids["Z"]


# T-CAT-3, T-CAT-6, T-EDIT-3: an edit keeping its category


@pytest.mark.parametrize("edit_first", [True, False])
def test_cat_3_edit_keeping_the_category_is_reassigned_and_keeps_the_edit(
    world: World, db_engine: Engine, edit_first: bool
) -> None:
    edit, deletion = edit_txn(world, amount="7.00"), delete(world, "X", "Y")
    if edit_first:
        e, d = race(world.app.state.engine, db_engine, edit, first_write, deletion)
    else:
        d, e = race(world.app.state.engine, db_engine, deletion, DELETE_CATEGORY, edit)

    assert (e.status_code, d.status_code) == (200, 204), (e.text, d.text)
    assert column(world, db_engine, "ledger_entries", "category_id", "txn") == world.ids["Y"]
    assert column(world, db_engine, "ledger_entries", "amount", "txn") == "7.00"


@pytest.mark.parametrize("edit_first", [True, False])
def test_cat_6_budget_edit_keeping_the_category(
    world: World, db_engine: Engine, edit_first: bool
) -> None:
    edit, deletion = edit_budget(world, amount="7.00"), delete(world, "X", "Y")
    if edit_first:
        e, d = race(world.app.state.engine, db_engine, edit, first_write, deletion)
    else:
        d, e = race(world.app.state.engine, db_engine, deletion, DELETE_CATEGORY, edit)

    assert (e.status_code, d.status_code) == (200, 204), (e.text, d.text)
    assert column(world, db_engine, "budgets", "category_id", "budget") == world.ids["Y"]
    assert column(world, db_engine, "budgets", "amount", "budget") == "7.00"


def test_cat_6_a_budget_conflict_rolls_the_deletion_back(world: World, db_engine: Engine) -> None:
    world.post(
        "/budgets",
        {"category_id": world.ids["Y"], "currency": "EGP", "month": "2026-01", "amount": "1.00"},
    )

    response = delete(world, "X", "Y")()

    assert response.status_code == 409, response.text
    assert category_exists(world, db_engine, "X")
    assert entries_with(world, db_engine, "X") == 1
    assert column(world, db_engine, "budgets", "category_id", "budget") == world.ids["X"]


# T-CAT-7, T-CAT-8, T-CAT-11: deletions racing deletions


def test_cat_7_two_deletions_naming_each_other(world: World, db_engine: Engine) -> None:
    first, second = race(
        world.app.state.engine,
        db_engine,
        delete(world, "X", "Y"),
        DELETE_CATEGORY,
        delete(world, "Y", "X"),
    )

    assert first.status_code == 204, first.text
    assert second.status_code == 404, second.text  # its replacement X is gone
    assert category_exists(world, db_engine, "Y")
    assert entries_with(world, db_engine, "Y") == 1


def test_cat_8_chained_deletions(world: World, db_engine: Engine) -> None:
    first, second = race(
        world.app.state.engine,
        db_engine,
        delete(world, "X", "Y"),
        DELETE_CATEGORY,
        delete(world, "Y", "Z"),
    )

    assert (first.status_code, second.status_code) == (204, 204), (first.text, second.text)
    assert entries_with(world, db_engine, "Z") == 1
    assert column(world, db_engine, "budgets", "category_id", "budget") == world.ids["Z"]


def test_cat_11_the_deleted_category_is_already_gone(world: World, db_engine: Engine) -> None:
    first, second = race(
        world.app.state.engine,
        db_engine,
        delete(world, "X", "Y"),
        DELETE_CATEGORY,
        delete(world, "X", "Z"),
    )

    assert (first.status_code, second.status_code) == (204, 404), (first.text, second.text)
    assert entries_with(world, db_engine, "Y") == 1  # the second moved nothing to Z
    assert entries_with(world, db_engine, "Z") == 0


def test_cat_11_the_replacement_is_already_gone(world: World, db_engine: Engine) -> None:
    first, second = race(
        world.app.state.engine,
        db_engine,
        delete(world, "Y", "Z"),
        DELETE_CATEGORY,
        delete(world, "X", "Y"),
    )

    assert first.status_code == 204, first.text
    assert second.status_code == 404, second.text
    assert entries_with(world, db_engine, "X") == 1  # nothing modified
    assert column(world, db_engine, "budgets", "category_id", "budget") == world.ids["X"]


# T-CAT-10, T-CAT-13


def test_cat_10_replacement_equal_to_the_deleted_category(world: World, db_engine: Engine) -> None:
    response = delete(world, "X", "X")()

    assert response.status_code == 422, response.text
    assert category_exists(world, db_engine, "X")
    assert entries_with(world, db_engine, "X") == 1


SYSTEM_GROCERIES = "00000000-0000-4000-8000-000000000101"


@pytest.mark.parametrize("foreign", ["system", "other-user"])
def test_cat_13_a_row_not_owned_is_never_locked(
    world: World, db_engine: Engine, foreign: str
) -> None:
    """Deleting a system or foreign category is refused, and while the request runs another
    connection can still lock that row `NOWAIT` (the requester-scoped lock found nothing)."""
    target = SYSTEM_GROCERIES
    if foreign == "other-user":
        with db_engine.begin() as connection:
            other = connection.execute(
                text(
                    "INSERT INTO users (email, password_hash, full_name, default_currency, "
                    "time_zone) VALUES (:e, 'x', 'O', 'EGP', 'UTC') RETURNING id"
                ),
                {"e": f"{uuid.uuid4().hex}@e.x"},
            ).scalar_one()
            target = str(
                connection.execute(
                    text(
                        "INSERT INTO categories (user_id, name, type) "
                        "VALUES (:u, 'Theirs', 'expense') RETURNING id"
                    ),
                    {"u": other},
                ).scalar_one()
            )
    world.ids["foreign"] = target
    try:
        probed: list[bool] = []
        with db_engine.connect() as probe:

            def can_lock_target(sql: str) -> bool:
                if "FOR UPDATE" in sql and "categories" in sql:
                    probe.execute(
                        text("SELECT id FROM categories WHERE id = :c FOR UPDATE NOWAIT"),
                        {"c": target},
                    )
                    probe.rollback()
                    probed.append(True)
                return False

            with paused_after(world.app.state.engine, can_lock_target):
                response = delete(world, "foreign", "Y")()
        assert response.status_code == 404, response.text
        assert probed, "the deletion never ran its row lock"
    finally:
        if foreign == "other-user":
            with db_engine.begin() as connection:
                connection.execute(
                    text(
                        "DELETE FROM users WHERE id = (SELECT user_id FROM "
                        "categories WHERE id = :c)"
                    ),
                    {"c": target},
                )
