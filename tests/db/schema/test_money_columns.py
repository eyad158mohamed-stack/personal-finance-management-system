"""T-MON-4 (D3 §1.4): how PostgreSQL treats NUMERIC(14,2). It rounds rather than refuses, which
is why the Money type must reject excess decimals before a value reaches the database."""

from decimal import Decimal

import pytest
from sqlalchemy import Connection, text
from sqlalchemy.exc import DataError

from tests.db.schema.support import GROCERIES, Graph, violated_constraint

pytestmark = pytest.mark.db

INSERT = (
    "INSERT INTO ledger_entries (user_id, account_id, currency, kind, amount, entry_date, "
    "category_id) VALUES (:u, :a, 'EGP', 'expense', CAST(:amount AS numeric), '2026-12-01', :c) "
    "RETURNING amount"
)


def test_money_columns_are_numeric_14_2(db_connection: Connection) -> None:
    rows = db_connection.execute(
        text(
            "SELECT table_name, column_name, numeric_precision, numeric_scale "
            "FROM information_schema.columns WHERE table_schema = 'public' "
            "AND column_name IN ('amount', 'opening_balance')"
        )
    ).all()
    assert {(t, c) for t, c, _, _ in rows} == {
        ("accounts", "opening_balance"),
        ("budgets", "amount"),
        ("transfers", "amount"),
        ("ledger_entries", "amount"),
    }
    assert {(p, s) for _, _, p, s in rows} == {(14, 2)}


@pytest.mark.parametrize(
    ("given", "stored"), [("1.005", "1.01"), ("0.005", "0.01"), ("12.5", "12.50")]
)
def test_excess_decimals_are_rounded_not_refused(
    db_connection: Connection, graph: Graph, given: str, stored: str
) -> None:
    amount = db_connection.execute(
        text(INSERT), {"u": graph.user_id, "a": graph.account_id, "amount": given, "c": GROCERIES}
    ).scalar_one()
    assert amount == Decimal(stored)


def test_rounding_past_the_maximum_overflows(db_connection: Connection, graph: Graph) -> None:
    savepoint = db_connection.begin_nested()
    with pytest.raises(DataError, match="numeric field overflow"):
        db_connection.execute(
            text(INSERT),
            {
                "u": graph.user_id,
                "a": graph.account_id,
                "amount": "999999999999.995",
                "c": GROCERIES,
            },
        )
    savepoint.rollback()


def test_rounding_to_zero_is_refused_by_the_check(db_connection: Connection, graph: Graph) -> None:
    assert (
        violated_constraint(
            db_connection,
            INSERT,
            u=graph.user_id,
            a=graph.account_id,
            amount="0.004",
            c=GROCERIES,
        )
        == "ck_ledger_entries_amount_positive"
    )
