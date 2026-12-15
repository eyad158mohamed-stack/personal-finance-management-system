"""T-LOCK-1 to T-LOCK-5, T-LOCK-7, T-CAT-9 (scope v0.7 §2.2; ADR-0024): user deletion racing
every kind of write, in both orders, and same-user writes that must not wait for each other."""

from collections.abc import Callable

import pytest
from sqlalchemy import Engine

from tests.commit.concurrency.harness import (
    PASSWORD,
    Request,
    World,
    first_write,
    race,
    statement,
)

pytestmark = pytest.mark.commit

Write = Callable[[World], Request]

WRITES: dict[str, tuple[str, Write]] = {
    # T-LOCK-1: transactions
    "txn-create": (
        "T-LOCK-1",
        lambda w: w.call(
            "POST",
            "/transactions",
            json={
                "account_id": w.ids["B"],
                "type": "expense",
                "amount": "2.00",
                "date": "2026-01-03",
                "category_id": w.ids["Y"],
            },
        ),
    ),
    "txn-edit": (
        "T-LOCK-1",
        lambda w: w.call("PATCH", f"/transactions/{w.ids['txn']}", json={"amount": "3.00"}),
    ),
    "txn-delete": ("T-LOCK-1", lambda w: w.call("DELETE", f"/transactions/{w.ids['txn']}")),
    # T-LOCK-2: categories
    "cat-create": (
        "T-LOCK-2",
        lambda w: w.call("POST", "/categories", json={"name": "New", "type": "expense"}),
    ),
    "cat-rename": (
        "T-LOCK-2",
        lambda w: w.call("PATCH", f"/categories/{w.ids['X']}", json={"name": "Renamed"}),
    ),
    "cat-delete-reassign": (
        "T-LOCK-2",
        lambda w: w.call(
            "DELETE", f"/categories/{w.ids['X']}", params={"replacement_category_id": w.ids["Y"]}
        ),
    ),
    # T-LOCK-3: accounts
    "acc-create": (
        "T-LOCK-3",
        lambda w: w.call(
            "POST", "/accounts", json={"name": "E", "type": "cash", "currency": "EGP"}
        ),
    ),
    "acc-rename": (
        "T-LOCK-3",
        lambda w: w.call("PATCH", f"/accounts/{w.ids['A']}", json={"name": "A2"}),
    ),
    "acc-archive": ("T-LOCK-3", lambda w: w.call("POST", f"/accounts/{w.ids['D']}/archive")),
    "acc-unarchive": ("T-LOCK-3", lambda w: w.call("POST", f"/accounts/{w.ids['C']}/unarchive")),
    "acc-delete": ("T-LOCK-3", lambda w: w.call("DELETE", f"/accounts/{w.ids['D']}")),
    # T-LOCK-4: transfers
    "trf-create": (
        "T-LOCK-4",
        lambda w: w.call(
            "POST",
            "/transfers",
            json={
                "from_account_id": w.ids["B"],
                "to_account_id": w.ids["A"],
                "amount": "1.00",
                "date": "2026-01-03",
            },
        ),
    ),
    "trf-edit": (
        "T-LOCK-4",
        lambda w: w.call("PATCH", f"/transfers/{w.ids['transfer']}", json={"amount": "4.00"}),
    ),
    "trf-delete": ("T-LOCK-4", lambda w: w.call("DELETE", f"/transfers/{w.ids['transfer']}")),
    # T-LOCK-7: budgets
    "bud-create": (
        "T-LOCK-7",
        lambda w: w.call(
            "POST",
            "/budgets",
            json={
                "category_id": w.ids["Y"],
                "currency": "EGP",
                "month": "2026-02",
                "amount": "5.00",
            },
        ),
    ),
    "bud-edit": (
        "T-LOCK-7",
        lambda w: w.call("PATCH", f"/budgets/{w.ids['budget']}", json={"amount": "8.00"}),
    ),
    "bud-delete": ("T-LOCK-7", lambda w: w.call("DELETE", f"/budgets/{w.ids['budget']}")),
    "bud-copy": (
        "T-LOCK-7",
        lambda w: w.call(
            "POST", "/budgets/copy", json={"source_month": "2026-01", "target_month": "2026-03"}
        ),
    ),
}

OWNED = ("accounts", "categories", "ledger_entries", "transfers", "budgets")


def delete_user(world: World) -> Request:
    return world.call("POST", "/users/me/deletion", json={"password": PASSWORD})


def nothing_left(world: World, engine: Engine) -> None:
    assert world.scalar(engine, "SELECT count(*) FROM users WHERE id = :u") == 0
    for table in OWNED:  # the cascade removed everything, including a racing write's rows
        sql = f"SELECT count(*) FROM {table} WHERE user_id = :u"  # noqa: S608  (fixed names)
        assert world.scalar(engine, sql) == 0, table


@pytest.mark.parametrize("name", WRITES)
def test_deletion_first_then_the_write_fails_cleanly(
    world: World, db_engine: Engine, name: str
) -> None:
    """The write waits for the user lock, then finds the user gone: 401, no deadlock."""
    deletion, write = race(
        world.app.state.engine,
        db_engine,
        delete_user(world),
        statement("DELETE FROM users"),
        WRITES[name][1](world),
    )

    assert deletion.status_code == 204, deletion.text
    assert write.status_code == 401, (WRITES[name][0], write.text)
    nothing_left(world, db_engine)


@pytest.mark.parametrize("name", WRITES)
def test_write_first_then_the_deletion_removes_it(
    world: World, db_engine: Engine, name: str
) -> None:
    """The deletion waits for the write's user `FOR KEY SHARE`, then cascades over its rows."""
    write, deletion = race(
        world.app.state.engine, db_engine, WRITES[name][1](world), first_write, delete_user(world)
    )

    assert write.status_code < 300, (WRITES[name][0], write.text)
    assert deletion.status_code == 204, deletion.text
    nothing_left(world, db_engine)


def test_lock_5_two_writes_by_one_user_do_not_wait(world: World, db_engine: Engine) -> None:
    """T-LOCK-5: two creates on different accounts; the second completes while the first is
    held inside its transaction, so neither waits for the other's user-row lock."""
    first, second = race(
        world.app.state.engine,
        db_engine,
        WRITES["txn-create"][1](world),
        first_write,
        world.call(
            "POST",
            "/transactions",
            json={
                "account_id": world.ids["A"],
                "type": "expense",
                "amount": "1.00",
                "date": "2026-01-03",
                "category_id": world.ids["Z"],
            },
        ),
        second_waits=False,
    )

    assert (first.status_code, second.status_code) == (201, 201)


def test_cat_9_two_writes_naming_one_category_do_not_wait(world: World, db_engine: Engine) -> None:
    """T-CAT-9: both lock category X `FOR KEY SHARE`, which do not conflict."""
    body = {
        "type": "expense",
        "amount": "1.00",
        "date": "2026-01-03",
        "category_id": world.ids["X"],
    }
    first, second = race(
        world.app.state.engine,
        db_engine,
        world.call("POST", "/transactions", json={**body, "account_id": world.ids["A"]}),
        first_write,
        world.call("POST", "/transactions", json={**body, "account_id": world.ids["B"]}),
        second_waits=False,
    )

    assert (first.status_code, second.status_code) == (201, 201)
