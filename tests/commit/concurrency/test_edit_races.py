"""T-EDIT-1, 2, 5 to 9; T-TRF-E1 to E3, T-TRF-L2; T-ACC-DEL-1; T-BUD-E1, E2 (D4 v0.2 §6.4,
D8 §6.4; ADR-0024 items 7 to 10): edits racing moves, deletes, archives and each other.
T-EDIT-3, T-EDIT-4 and T-BUD-E3 are in test_category_races; T-TRF-E4 and T-TRF-L1 (statement
order) in tests/api/transfers."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from sqlalchemy import Engine, text

from tests.commit.concurrency.harness import Request, World, first_write, race, statement

pytestmark = pytest.mark.commit

SALARY = "00000000-0000-4000-8000-000000000001"


def edit_txn(world: World, **body: Any) -> Request:
    return world.call("PATCH", f"/transactions/{world.ids['txn']}", json=body)


def entry(world: World, engine: Engine, name: str) -> Any:
    sql = f"SELECT {name}::text FROM ledger_entries WHERE id = :id"  # noqa: S608  (fixed names)
    return world.scalar(engine, sql, id=world.ids["txn"])


def code(response: Any) -> tuple[int, str | None]:
    body = response.json() if response.content else {}
    return response.status_code, body.get("code")


# Transaction edits


def test_edit_1_amount_only_racing_a_move_is_a_conflict(world: World, db_engine: Engine) -> None:
    move, edit = race(
        world.app.state.engine,
        db_engine,
        edit_txn(world, account_id=world.ids["B"]),
        first_write,
        edit_txn(world, amount="5.00"),
    )

    assert move.status_code == 200, move.text
    assert code(edit) == (409, "concurrent_modification")
    assert (entry(world, db_engine, "account_id"), entry(world, db_engine, "amount")) == (
        world.ids["B"],
        "1.00",
    )


def test_edit_2_category_without_kind_racing_a_kind_change(world: World, db_engine: Engine) -> None:
    change, edit = race(
        world.app.state.engine,
        db_engine,
        edit_txn(world, type="income", category_id=SALARY),
        first_write,
        edit_txn(world, category_id=world.ids["Z"]),
    )

    assert change.status_code == 200, change.text
    assert code(edit) == (409, "concurrent_modification")
    assert entry(world, db_engine, "category_id") == SALARY


def test_edit_5_move_racing_deletion_of_its_source_account(world: World, db_engine: Engine) -> None:
    """The source account still holds the entry until the move commits: the deletion is
    refused (409 `account_in_use`) or, if it runs after, the account is empty and goes."""
    move, deletion = race(
        world.app.state.engine,
        db_engine,
        edit_txn(world, account_id=world.ids["D"]),
        first_write,
        world.call("DELETE", f"/accounts/{world.ids['A']}"),
        second_waits=None,
    )

    assert move.status_code == 200, move.text
    assert code(deletion) == (409, "account_in_use")  # A still has the transfer's leg


def test_edit_6_different_fields_both_persist(world: World, db_engine: Engine) -> None:
    first, second = race(
        world.app.state.engine,
        db_engine,
        edit_txn(world, amount="6.00"),
        first_write,
        edit_txn(world, description="note", category_id=world.ids["Z"]),
    )

    assert (first.status_code, second.status_code) == (200, 200), (first.text, second.text)
    assert entry(world, db_engine, "amount") == "6.00"
    assert entry(world, db_engine, "description") == "note"
    assert entry(world, db_engine, "category_id") == world.ids["Z"]


def test_edit_6_same_field_last_writer_wins(world: World, db_engine: Engine) -> None:
    first, second = race(
        world.app.state.engine,
        db_engine,
        edit_txn(world, amount="6.00"),
        first_write,
        edit_txn(world, amount="7.00"),
    )

    assert (first.status_code, second.status_code) == (200, 200)
    assert entry(world, db_engine, "amount") == "7.00"


def test_edit_7_edit_racing_delete_of_the_same_entry(world: World, db_engine: Engine) -> None:
    deletion, edit = race(
        world.app.state.engine,
        db_engine,
        world.call("DELETE", f"/transactions/{world.ids['txn']}"),
        first_write,
        edit_txn(world, amount="5.00"),
    )

    assert deletion.status_code == 204
    assert code(edit) == (404, "transaction_not_found")
    assert entry(world, db_engine, "amount") is None


def test_edit_8_a_supplied_account_wins_over_a_committed_move(
    world: World, db_engine: Engine
) -> None:
    move, edit = race(
        world.app.state.engine,
        db_engine,
        edit_txn(world, account_id=world.ids["B"]),
        first_write,
        edit_txn(world, account_id=world.ids["D"]),
    )

    assert (move.status_code, edit.status_code) == (200, 200), edit.text
    assert entry(world, db_engine, "account_id") == world.ids["D"]


def test_edit_8_a_supplied_kind_wins_over_a_committed_kind_change(
    world: World, db_engine: Engine
) -> None:
    change, edit = race(
        world.app.state.engine,
        db_engine,
        edit_txn(world, type="income", category_id=SALARY),
        first_write,
        edit_txn(world, type="expense", category_id=world.ids["Z"]),
    )

    assert (change.status_code, edit.status_code) == (200, 200), edit.text
    assert (entry(world, db_engine, "kind"), entry(world, db_engine, "category_id")) == (
        "expense",
        world.ids["Z"],
    )


def test_edit_9_supplying_kind_does_not_exempt_the_account(world: World, db_engine: Engine) -> None:
    move, edit = race(
        world.app.state.engine,
        db_engine,
        edit_txn(world, account_id=world.ids["B"]),
        first_write,
        edit_txn(world, type="income", category_id=SALARY),
    )

    assert move.status_code == 200
    assert code(edit) == (409, "concurrent_modification")
    assert entry(world, db_engine, "kind") == "expense"


# Transfers


def edit_transfer(world: World, **body: Any) -> Request:
    return world.call("PATCH", f"/transfers/{world.ids['transfer']}", json=body)


def transfer_amounts(world: World, engine: Engine) -> set[str]:
    header = world.scalar(
        engine, "SELECT amount::text FROM transfers WHERE id = :t", t=world.ids["transfer"]
    )
    with engine.connect() as connection:
        legs = connection.execute(
            text("SELECT amount::text FROM ledger_entries WHERE transfer_id = :t"),
            {"t": world.ids["transfer"]},
        )
        return {header, *(row[0] for row in legs)}


def test_trf_e1_two_edits_leave_header_and_legs_consistent(world: World, db_engine: Engine) -> None:
    first, second = race(
        world.app.state.engine,
        db_engine,
        edit_transfer(world, amount="4.00"),
        first_write,
        edit_transfer(world, amount="5.00"),
    )

    assert (first.status_code, second.status_code) == (200, 200)
    assert transfer_amounts(world, db_engine) == {"5.00"}


def test_trf_e2_edit_racing_delete(world: World, db_engine: Engine) -> None:
    deletion, edit = race(
        world.app.state.engine,
        db_engine,
        world.call("DELETE", f"/transfers/{world.ids['transfer']}"),
        first_write,
        edit_transfer(world, amount="4.00"),
    )

    assert deletion.status_code == 204
    assert code(edit) == (404, "transfer_not_found")
    assert (
        world.scalar(
            db_engine,
            "SELECT count(*) FROM ledger_entries WHERE transfer_id = :t",
            t=world.ids["transfer"],
        )
        == 0
    )


@pytest.mark.parametrize("account", ["A", "B"])
def test_trf_e3_edit_racing_an_archive(world: World, db_engine: Engine, account: str) -> None:
    archive, edit = race(
        world.app.state.engine,
        db_engine,
        world.call("POST", f"/accounts/{world.ids[account]}/archive"),
        statement("UPDATE accounts"),
        edit_transfer(world, amount="4.00"),
    )

    assert archive.status_code == 200
    assert code(edit) == (422, "account_archived")
    assert transfer_amounts(world, db_engine) == {"1.00"}


def test_trf_l2_stress_both_directions_with_archive_and_unarchive(
    world: World, db_engine: Engine
) -> None:
    """Transfers both ways mixed with archive and unarchive of both accounts: no deadlock
    (a deadlock would surface as 409) and no server error."""
    a, b = world.ids["A"], world.ids["B"]

    def transfer(source: str, target: str) -> Callable[[], Any]:
        return world.call(
            "POST",
            "/transfers",
            json={
                "from_account_id": source,
                "to_account_id": target,
                "amount": "1.00",
                "date": "2026-01-04",
            },
        )

    calls = []
    for i in range(12):
        calls += [transfer(a, b), transfer(b, a)]
        calls.append(
            world.call(
                "POST", f"/accounts/{a if i % 2 else b}/{'archive' if i % 3 else 'unarchive'}"
            )
        )
    with ThreadPoolExecutor(8) as pool:
        responses = list(pool.map(lambda call: call(), calls))

    outcomes = {code(r) for r in responses}
    assert outcomes <= {(201, None), (200, None), (422, "account_archived")}, outcomes


# Accounts and budgets


@pytest.mark.parametrize(
    "write",
    [
        lambda w: w.call(
            "POST",
            "/transactions",
            json={
                "account_id": w.ids["D"],
                "type": "expense",
                "amount": "1.00",
                "date": "2026-01-03",
                "category_id": w.ids["X"],
            },
        ),
        lambda w: w.call(
            "POST",
            "/transfers",
            json={
                "from_account_id": w.ids["A"],
                "to_account_id": w.ids["D"],
                "amount": "1.00",
                "date": "2026-01-03",
            },
        ),
        lambda w: w.call("PATCH", f"/transactions/{w.ids['txn']}", json={"account_id": w.ids["D"]}),
    ],
    ids=["txn-create", "transfer-create", "move-in"],
)
@pytest.mark.parametrize("deletion_first", [True, False])
def test_acc_del_1_deletion_racing_writes_into_the_account(
    world: World, db_engine: Engine, write: Any, deletion_first: bool
) -> None:
    deletion = world.call("DELETE", f"/accounts/{world.ids['D']}")
    if deletion_first:
        d, w = race(
            world.app.state.engine,
            db_engine,
            deletion,
            statement("DELETE FROM accounts"),
            write(world),
        )
        assert d.status_code == 204, d.text
        assert code(w) == (404, "account_not_found")
    else:
        w, d = race(world.app.state.engine, db_engine, write(world), first_write, deletion)
        assert w.status_code < 300, w.text
        assert code(d) == (409, "account_in_use")


def edit_budget(world: World, **body: Any) -> Request:
    return world.call("PATCH", f"/budgets/{world.ids['budget']}", json=body)


def budget(world: World, engine: Engine, name: str) -> Any:
    sql = f"SELECT {name}::text FROM budgets WHERE id = :b"  # noqa: S608  (fixed names)
    return world.scalar(engine, sql, b=world.ids["budget"])


def test_bud_e1_edit_racing_delete(world: World, db_engine: Engine) -> None:
    deletion, edit = race(
        world.app.state.engine,
        db_engine,
        world.call("DELETE", f"/budgets/{world.ids['budget']}"),
        first_write,
        edit_budget(world, amount="3.00"),
    )

    assert deletion.status_code == 204
    assert code(edit) == (404, "budget_not_found")
    assert budget(world, db_engine, "amount") is None


def test_bud_e2_different_fields_both_persist(world: World, db_engine: Engine) -> None:
    first, second = race(
        world.app.state.engine,
        db_engine,
        edit_budget(world, amount="3.00"),
        first_write,
        edit_budget(world, category_id=world.ids["Z"]),
    )

    assert (first.status_code, second.status_code) == (200, 200), second.text
    assert (budget(world, db_engine, "amount"), budget(world, db_engine, "category_id")) == (
        "3.00",
        world.ids["Z"],
    )


def test_bud_e2_same_field_last_writer_wins(world: World, db_engine: Engine) -> None:
    first, second = race(
        world.app.state.engine,
        db_engine,
        edit_budget(world, amount="3.00"),
        first_write,
        edit_budget(world, amount="4.00"),
    )

    assert (first.status_code, second.status_code) == (200, 200)
    assert budget(world, db_engine, "amount") == "4.00"
