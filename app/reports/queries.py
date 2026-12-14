"""Read-only aggregation queries (ADR-0010; D2 rank 3, exception E3: may read any model).

Performance figures read only `income` and `expense` entries, so transfers and opening
balances never count (FR-REP-00). Budgets, reports and the dashboard share these helpers so
they cannot disagree.
"""

import uuid
from collections.abc import Iterable
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select, tuple_
from sqlalchemy.orm import Session

from app.core.clock import add_months
from app.ledger.models import LedgerEntry

BudgetKey = tuple[uuid.UUID, str, date]  # category, currency, month (first day)


def budget_spent(
    session: Session, user_id: uuid.UUID, keys: Iterable[BudgetKey]
) -> dict[BudgetKey, Decimal]:
    """FR-BUD-04 (D3 §5.2, I-21): Σ expense amounts per category, currency and month. Keys
    with no entries are absent; callers treat them as zero."""
    wanted = set(keys)
    if not wanted:
        return {}
    months = sorted({month for _, _, month in wanted})
    month = func.date_trunc("month", LedgerEntry.entry_date).cast(LedgerEntry.entry_date.type)
    rows = session.execute(
        select(LedgerEntry.category_id, LedgerEntry.currency, month, func.sum(LedgerEntry.amount))
        .where(
            LedgerEntry.user_id == user_id,
            LedgerEntry.kind == "expense",
            LedgerEntry.entry_date >= months[0],
            LedgerEntry.entry_date < add_months(months[-1], 1),
            tuple_(LedgerEntry.category_id, LedgerEntry.currency).in_(
                {(category, currency) for category, currency, _ in wanted}
            ),
        )
        .group_by(LedgerEntry.category_id, LedgerEntry.currency, month)
    ).all()
    found = {(category, currency, day): total for category, currency, day, total in rows}
    return {key: total for key, total in found.items() if key in wanted}
