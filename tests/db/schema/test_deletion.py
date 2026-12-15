"""D3 §7.2: T-DEL-1, T-DEL-3, T-DEL-4 on the migrated schema (T-DEL-2 is in
test_migrations.py, because it alters the schema)."""

import pytest
from sqlalchemy import Connection, text

from tests.db.schema.support import GROCERIES, Graph, build_graph, violated_constraint

pytestmark = pytest.mark.db

USER_OWNED = (
    "accounts",
    "categories",
    "budgets",
    "transfers",
    "ledger_entries",
    "token_families",
    "password_reset_tokens",
)


def _counts(connection: Connection, user_id: object) -> dict[str, int]:
    counts = {
        table: connection.execute(
            # Table names come from the constant above, never from input.
            text(f"SELECT count(*) FROM {table} WHERE user_id = :u"),  # noqa: S608
            {"u": user_id},
        ).scalar_one()
        for table in USER_OWNED
    }
    counts["refresh_tokens"] = connection.execute(
        text(
            "SELECT count(*) FROM refresh_tokens r JOIN token_families f ON f.id = r.family_id "
            "WHERE f.user_id = :u"
        ),
        {"u": user_id},
    ).scalar_one()
    return counts


def test_t_del_1_deleting_a_user_removes_every_owned_row(
    db_connection: Connection, graph: Graph
) -> None:
    other = build_graph(db_connection)
    other_before = _counts(db_connection, other.user_id)
    assert all(other_before.values())

    # Rate-limit counters are not linked by a key (D3 §7.4 item b): the service deletes them.
    db_connection.execute(text("DELETE FROM users WHERE id = :u"), {"u": graph.user_id})

    assert set(_counts(db_connection, graph.user_id).values()) == {0}
    assert _counts(db_connection, other.user_id) == other_before
    system = db_connection.execute(
        text("SELECT count(*) FROM categories WHERE user_id IS NULL")
    ).scalar_one()
    assert system == 10


def test_t_del_3_an_account_with_entries_or_transfers_cannot_be_deleted(
    db_connection: Connection, graph: Graph
) -> None:
    # The first account has entries and a transfer, the second only transfer legs.
    assert violated_constraint(
        db_connection, "DELETE FROM accounts WHERE id = :a", a=graph.account_id
    ) in {
        "fk_ledger_entries_account_id_user_id_currency_accounts",
        "fk_transfers_from_account_id_user_id_currency_accounts",
    }
    db_connection.execute(
        text("DELETE FROM ledger_entries WHERE account_id = :a AND transfer_id IS NULL"),
        {"a": graph.account_id},
    )
    # Deleting the legs alone still leaves the transfer header referencing the account.
    db_connection.execute(text("DELETE FROM ledger_entries WHERE transfer_id IS NOT NULL"))
    assert (
        violated_constraint(
            db_connection, "DELETE FROM accounts WHERE id = :a", a=graph.other_account_id
        )
        == "fk_transfers_to_account_id_user_id_currency_accounts"
    )


def test_t_del_3_an_unused_account_can_be_deleted(db_connection: Connection, graph: Graph) -> None:
    db_connection.execute(text("DELETE FROM transfers WHERE id = :t"), {"t": graph.transfer_id})
    assert (
        violated_constraint(
            db_connection, "DELETE FROM accounts WHERE id = :a", a=graph.other_account_id
        )
        is None
    )


def test_deleting_a_transfer_removes_both_legs(db_connection: Connection, graph: Graph) -> None:
    db_connection.execute(text("DELETE FROM transfers WHERE id = :t"), {"t": graph.transfer_id})
    legs = db_connection.execute(
        text("SELECT count(*) FROM ledger_entries WHERE transfer_id = :t"),
        {"t": graph.transfer_id},
    ).scalar_one()
    assert legs == 0


def test_t_del_4_a_category_used_by_entries_or_budgets_cannot_be_deleted(
    db_connection: Connection, graph: Graph
) -> None:
    # Which of two violated keys PostgreSQL reports first is unspecified.
    assert violated_constraint(
        db_connection, "DELETE FROM categories WHERE id = :c", c=graph.category_id
    ) in {
        "fk_ledger_entries_category_id_kind_categories",
        "fk_budgets_category_id_category_type_categories",
    }
    db_connection.execute(
        text("DELETE FROM ledger_entries WHERE category_id = :c"), {"c": graph.category_id}
    )
    assert (
        violated_constraint(
            db_connection, "DELETE FROM categories WHERE id = :c", c=graph.category_id
        )
        == "fk_budgets_category_id_category_type_categories"
    )
    assert (
        violated_constraint(db_connection, "DELETE FROM categories WHERE id = :c", c=GROCERIES)
        == "fk_ledger_entries_category_id_kind_categories"
    )


def test_account_currency_cannot_change_while_referenced(
    db_connection: Connection, graph: Graph
) -> None:
    """D3 §7.3, FR-ACC-07: the currency is part of the referenced key."""
    assert violated_constraint(
        db_connection,
        "UPDATE accounts SET currency = 'USD' WHERE id = :a",
        a=graph.account_id,
    ) in {
        "fk_ledger_entries_account_id_user_id_currency_accounts",
        "fk_transfers_from_account_id_user_id_currency_accounts",
    }
