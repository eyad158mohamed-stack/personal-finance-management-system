"""T-BAL-1 (NFR-REL-07) and T-TRF-INV-1 (D3 §5.4), through the API with real commits."""

import random
from decimal import Decimal

import pytest
from sqlalchemy import Engine, text

from tests.commit.concurrency.harness import World

pytestmark = pytest.mark.commit

ACCOUNTS = ("A", "B", "D")


def recomputed_balances(world: World, engine: Engine) -> dict[str, Decimal]:
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT a.id::text, a.opening_balance + coalesce(sum(CASE WHEN e.kind IN "
                "('income', 'transfer_in') THEN e.amount ELSE -e.amount END), 0) "
                "FROM accounts a LEFT JOIN ledger_entries e ON e.account_id = a.id "
                "WHERE a.user_id = :u GROUP BY a.id, a.opening_balance"
            ),
            {"u": world.user_id},
        )
        return {account_id: balance for account_id, balance in rows}


def test_bal_1_balances_match_a_recomputation_after_a_random_mix(
    world: World, db_engine: Engine
) -> None:
    rng = random.Random(20261215)  # noqa: S311  (fixed seed: the same mix every run)
    transactions: list[str] = [world.ids["txn"]]
    transfers: list[str] = [world.ids["transfer"]]

    def amount() -> str:
        return f"{rng.randint(1, 50_000) / 100:.2f}"

    for _ in range(120):
        action = rng.choice(
            ["txn", "txn", "transfer", "edit", "move", "edit-transfer", "delete", "delete-transfer"]
        )
        account = world.ids[rng.choice(ACCOUNTS)]
        if action == "txn":
            kind = rng.choice(["income", "expense"])
            category = (
                "00000000-0000-4000-8000-000000000001" if kind == "income" else world.ids["X"]
            )
            transactions.append(
                world.post(
                    "/transactions",
                    {
                        "account_id": account,
                        "type": kind,
                        "amount": amount(),
                        "date": "2026-01-05",
                        "category_id": category,
                    },
                )
            )
        elif action == "transfer":
            source, target = rng.sample(ACCOUNTS, 2)
            transfers.append(
                world.post(
                    "/transfers",
                    {
                        "from_account_id": world.ids[source],
                        "to_account_id": world.ids[target],
                        "amount": amount(),
                        "date": "2026-01-05",
                    },
                )
            )
        elif action in {"edit", "move", "delete"} and transactions:
            target_id = rng.choice(transactions)
            if action == "delete":
                transactions.remove(target_id)
                response = world.client.delete(f"/api/v1/transactions/{target_id}")
                assert response.status_code == 204
                continue
            body = {"amount": amount()} if action == "edit" else {"account_id": account}
            response = world.client.patch(f"/api/v1/transactions/{target_id}", json=body)
            assert response.status_code == 200, response.text
        elif action in {"edit-transfer", "delete-transfer"} and transfers:
            target_id = rng.choice(transfers)
            if action == "delete-transfer":
                transfers.remove(target_id)
                assert world.client.delete(f"/api/v1/transfers/{target_id}").status_code == 204
            else:
                response = world.client.patch(
                    f"/api/v1/transfers/{target_id}", json={"amount": amount()}
                )
                assert response.status_code == 200, response.text

    expected = recomputed_balances(world, db_engine)
    for name in ACCOUNTS:
        reported = world.client.get(f"/api/v1/accounts/{world.ids[name]}").json()["balance"]
        assert Decimal(reported) == expected[world.ids[name]], name
    report = world.client.get("/api/v1/reports/balances").json()
    for item in report["items"]:
        assert Decimal(item["balance"]) == expected[item["account_id"]]


def test_trf_inv_1_every_transfer_has_two_matching_legs(world: World, db_engine: Engine) -> None:
    for source, target in (("A", "B"), ("B", "D"), ("D", "A")):
        world.post(
            "/transfers",
            {
                "from_account_id": world.ids[source],
                "to_account_id": world.ids[target],
                "amount": "3.00",
                "date": "2026-01-06",
            },
        )
    world.client.patch(
        f"/api/v1/transfers/{world.ids['transfer']}", json={"amount": "2.50", "date": "2026-01-07"}
    )

    with db_engine.connect() as connection:
        broken = connection.execute(
            text(
                "SELECT t.id FROM transfers t WHERE t.user_id = :u AND ("
                " (SELECT count(*) FROM ledger_entries e WHERE e.transfer_id = t.id) <> 2"
                " OR NOT EXISTS (SELECT 1 FROM ledger_entries e WHERE e.transfer_id = t.id"
                "   AND e.kind = 'transfer_out' AND e.account_id = t.from_account_id"
                "   AND e.amount = t.amount AND e.entry_date = t.transfer_date"
                "   AND e.currency = t.currency)"
                " OR NOT EXISTS (SELECT 1 FROM ledger_entries e WHERE e.transfer_id = t.id"
                "   AND e.kind = 'transfer_in' AND e.account_id = t.to_account_id"
                "   AND e.amount = t.amount AND e.entry_date = t.transfer_date"
                "   AND e.currency = t.currency))"
            ),
            {"u": world.user_id},
        ).all()
        count = connection.execute(
            text("SELECT count(*) FROM transfers WHERE user_id = :u"), {"u": world.user_id}
        ).scalar_one()

    assert count == 4
    assert broken == []
