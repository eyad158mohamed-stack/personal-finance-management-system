"""Read-only aggregation queries (ADR-0010; D2 rank 3, exception E3: may read any model).

Performance figures read only `income` and `expense` entries, so transfers and opening
balances never count (FR-REP-00). Budgets, reports and the dashboard share these helpers so
they cannot disagree.
"""

import uuid
from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import case, func, select, tuple_
from sqlalchemy.orm import Session

from app.accounts.models import Account
from app.categories.models import Category
from app.core.clock import add_months
from app.ledger import service as ledger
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


# Performance figures (FR-REP-00 a): income and expense entries only.

_INCOME = func.coalesce(
    func.sum(case((LedgerEntry.kind == "income", LedgerEntry.amount), else_=0)), 0
)
_EXPENSE = func.coalesce(
    func.sum(case((LedgerEntry.kind == "expense", LedgerEntry.amount), else_=0)), 0
)


def _performance(
    user_id: uuid.UUID, date_from: date, date_to: date, currency: str | None
) -> list[Any]:
    found: list[Any] = [
        LedgerEntry.user_id == user_id,
        LedgerEntry.kind.in_(("income", "expense")),
        LedgerEntry.entry_date >= date_from,
        LedgerEntry.entry_date <= date_to,
    ]
    if currency is not None:
        found.append(LedgerEntry.currency == currency)
    return found


def income_and_expenses(
    session: Session, user_id: uuid.UUID, date_from: date, date_to: date, currency: str | None
) -> list[tuple[str, Decimal, Decimal]]:
    """FR-REP-01: (currency, income, expenses) for currencies with any activity, by code."""
    rows = session.execute(
        select(LedgerEntry.currency, _INCOME, _EXPENSE)
        .where(*_performance(user_id, date_from, date_to, currency))
        .group_by(LedgerEntry.currency)
        .order_by(LedgerEntry.currency)
    ).all()
    return [(c, i, e) for c, i, e in rows]


def monthly_income_and_expenses(
    session: Session, user_id: uuid.UUID, date_from: date, date_to: date, currency: str | None
) -> list[tuple[str, date, Decimal, Decimal]]:
    """FR-REP-03: (currency, month, income, expenses); months with no activity are absent."""
    month = func.date_trunc("month", LedgerEntry.entry_date).cast(LedgerEntry.entry_date.type)
    rows = session.execute(
        select(LedgerEntry.currency, month, _INCOME, _EXPENSE)
        .where(*_performance(user_id, date_from, date_to, currency))
        .group_by(LedgerEntry.currency, month)
    ).all()
    return [(c, m, i, e) for c, m, i, e in rows]


def spending_by_category(
    session: Session,
    user_id: uuid.UUID,
    date_from: date,
    date_to: date,
    currency: str | None,
    offset: int,
    limit: int,
) -> tuple[list[tuple[str, Decimal]], list[tuple[str, uuid.UUID, str, Decimal]], int]:
    """FR-REP-02: per-currency expense totals over all categories, one page of
    (currency, category, name, amount) rows sorted by currency, amount desc, category, and the
    row count (DR-12)."""
    where = [*_performance(user_id, date_from, date_to, currency), LedgerEntry.kind == "expense"]
    amount = func.sum(LedgerEntry.amount)
    groups = (
        select(
            LedgerEntry.currency.label("currency"),
            LedgerEntry.category_id.label("category_id"),
            amount.label("amount"),
        )
        .where(*where)
        .group_by(LedgerEntry.currency, LedgerEntry.category_id)
        .subquery()
    )
    totals = session.execute(
        select(groups.c.currency, func.sum(groups.c.amount))
        .group_by(groups.c.currency)
        .order_by(groups.c.currency)
    ).all()
    count = session.scalar(select(func.count()).select_from(groups)) or 0
    rows = session.execute(
        select(groups.c.currency, groups.c.category_id, Category.name, groups.c.amount)
        .join(Category, Category.id == groups.c.category_id)
        .order_by(groups.c.currency, groups.c.amount.desc(), groups.c.category_id)
        .offset(offset)
        .limit(limit)
    ).all()
    return [(c, t) for c, t in totals], [(c, i, n, a) for c, i, n, a in rows], count


# Account balances (FR-REP-00 b): opening balance plus every entry, transfers included.


def account_balances(session: Session, user_id: uuid.UUID) -> list[tuple[Account, Decimal]]:
    """Every account of the user, archived included, sorted by name and id (FR-REP-04)."""
    accounts = list(
        session.scalars(
            select(Account).where(Account.user_id == user_id).order_by(Account.name, Account.id)
        )
    )
    totals = ledger.entry_totals(session, user_id, [a.id for a in accounts])
    return [(a, a.opening_balance + totals.get(a.id, Decimal(0))) for a in accounts]
