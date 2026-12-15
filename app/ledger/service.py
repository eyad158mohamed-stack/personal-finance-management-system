"""The ledger's public operations (ADR-0015). Balances are computed on read (ADR-0003, D3 §5.2):
income and transfer_in count positive, expense and transfer_out negative."""

import operator
import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import CursorResult, case, delete, exists, func, insert, select, update
from sqlalchemy.orm import Session

from app.ledger.models import LedgerEntry

_SIGNED_AMOUNT = case(
    (LedgerEntry.kind.in_(("income", "transfer_in")), LedgerEntry.amount),
    else_=-LedgerEntry.amount,
)


def entry_totals(
    session: Session, user_id: uuid.UUID, account_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, Decimal]:
    """Signed sum of entries per account (index I-18); accounts with no entries are absent.
    PostgreSQL sums `numeric` exactly, so the result is never rounded (D3 §5.3)."""
    if not account_ids:
        return {}
    rows = session.execute(
        select(LedgerEntry.account_id, func.sum(_SIGNED_AMOUNT))
        .where(LedgerEntry.user_id == user_id, LedgerEntry.account_id.in_(account_ids))
        .group_by(LedgerEntry.account_id)
    )
    return {account_id: total for account_id, total in rows}


def account_has_entries(session: Session, user_id: uuid.UUID, account_id: uuid.UUID) -> bool:
    """FR-ACC-06, 07. Transfers are covered too: each has two legs in this table (ADR-0004)."""
    return bool(
        session.scalar(
            select(
                exists().where(LedgerEntry.user_id == user_id, LedgerEntry.account_id == account_id)
            )
        )
    )


class CategoryReferences:
    """ADR-0018: entries implement the `categories` reference interface structurally."""

    def in_use(self, session: Session, user_id: uuid.UUID, category_id: uuid.UUID) -> bool:
        return bool(
            session.scalar(
                select(
                    exists().where(
                        LedgerEntry.user_id == user_id, LedgerEntry.category_id == category_id
                    )
                )
            )
        )

    def reassign(
        self, session: Session, user_id: uuid.UUID, from_id: uuid.UUID, to_id: uuid.UUID
    ) -> None:
        """Only `category_id` and `updated_at` change (ADR-0027); the type is equal, so the
        composite key (category, kind) still holds."""
        session.execute(
            update(LedgerEntry)
            .where(LedgerEntry.user_id == user_id, LedgerEntry.category_id == from_id)
            .values(category_id=to_id, updated_at=func.now())
        )


# Income and expense entries (the `transactions` feature's storage; ADR-0015). Every
# statement is scoped by user and excludes transfer legs (`transfer_id IS NULL`).

_TRANSACTION = LedgerEntry.transfer_id.is_(None)
TRANSACTION_SORTS = {
    "-date": (LedgerEntry.entry_date.desc(), LedgerEntry.created_at.desc(), LedgerEntry.id),
    "date": (LedgerEntry.entry_date, LedgerEntry.created_at, LedgerEntry.id),
    "-amount": (LedgerEntry.amount.desc(), LedgerEntry.id),
    "amount": (LedgerEntry.amount, LedgerEntry.id),
}


@dataclass(frozen=True)
class TransactionFilter:
    """E-20 filters; an unknown or foreign ID simply matches nothing (D5 G-12)."""

    date_from: date | None = None
    date_to: date | None = None
    account_id: uuid.UUID | None = None
    category_id: uuid.UUID | None = None
    kind: str | None = None
    amount_min: Decimal | None = None
    amount_max: Decimal | None = None
    text: str | None = None

    def conditions(self, user_id: uuid.UUID) -> list[Any]:
        found: list[Any] = [LedgerEntry.user_id == user_id, _TRANSACTION]
        for column, op, value in (
            (LedgerEntry.entry_date, operator.ge, self.date_from),
            (LedgerEntry.entry_date, operator.le, self.date_to),
            (LedgerEntry.account_id, operator.eq, self.account_id),
            (LedgerEntry.category_id, operator.eq, self.category_id),
            (LedgerEntry.kind, operator.eq, self.kind),
            (LedgerEntry.amount, operator.ge, self.amount_min),
            (LedgerEntry.amount, operator.le, self.amount_max),
        ):
            if value is not None:
                found.append(op(column, value))
        if self.text:  # FR-TXN-06: a literal substring, so % and _ are escaped
            escaped = self.text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            found.append(LedgerEntry.description.ilike(f"%{escaped}%", escape="\\"))
        return found


def add_transaction(session: Session, values: dict[str, Any]) -> LedgerEntry:
    return session.scalars(insert(LedgerEntry).values(**values).returning(LedgerEntry)).one()


def get_transaction(
    session: Session, user_id: uuid.UUID, entry_id: uuid.UUID, *, for_update: bool = False
) -> LedgerEntry | None:
    statement = (
        select(LedgerEntry)
        .where(LedgerEntry.id == entry_id, LedgerEntry.user_id == user_id, _TRANSACTION)
        .execution_options(populate_existing=True)
    )
    if for_update:
        statement = statement.with_for_update()
    return session.scalars(statement).one_or_none()


def update_transaction(
    session: Session, user_id: uuid.UUID, entry_id: uuid.UUID, changes: dict[str, Any]
) -> None:
    """Exactly the given columns plus `updated_at` (ADR-0027, ADR-0033 r2)."""
    session.execute(
        update(LedgerEntry)
        .where(LedgerEntry.id == entry_id, LedgerEntry.user_id == user_id, _TRANSACTION)
        .values(**changes, updated_at=func.now())
    )


def delete_transaction(session: Session, user_id: uuid.UUID, entry_id: uuid.UUID) -> int:
    result: CursorResult[Any] = session.execute(  # type: ignore[assignment]
        delete(LedgerEntry).where(
            LedgerEntry.id == entry_id, LedgerEntry.user_id == user_id, _TRANSACTION
        )
    )
    return result.rowcount


def list_transactions(
    session: Session,
    user_id: uuid.UUID,
    where: TransactionFilter,
    sort: str,
    offset: int,
    limit: int,
) -> tuple[list[LedgerEntry], int]:
    conditions = where.conditions(user_id)
    total = session.scalar(select(func.count()).select_from(LedgerEntry).where(*conditions)) or 0
    rows = session.scalars(
        select(LedgerEntry)
        .where(*conditions)
        .order_by(*TRANSACTION_SORTS[sort])
        .offset(offset)
        .limit(limit)
    ).all()
    return list(rows), total


# Transfer legs (ADR-0004): one out leg and one in leg per transfer, never exposed (DR-09).


def add_transfer_legs(
    session: Session,
    user_id: uuid.UUID,
    transfer_id: uuid.UUID,
    legs: dict[str, uuid.UUID],
    currency: str,
    amount: Decimal,
    day: date,
) -> None:
    """`legs` maps `transfer_out` and `transfer_in` to their accounts."""
    for kind in ("transfer_out", "transfer_in"):
        session.execute(
            insert(LedgerEntry).values(
                user_id=user_id,
                account_id=legs[kind],
                currency=currency,
                kind=kind,
                amount=amount,
                entry_date=day,
                transfer_id=transfer_id,
            )
        )


def update_transfer_leg(
    session: Session, transfer_id: uuid.UUID, kind: str, changes: dict[str, Any]
) -> int:
    """ADR-0033 item 4: the supplied amount and date, plus `updated_at`; returns the rows
    changed, which must be exactly one (ADR-0024 item 9)."""
    result: CursorResult[Any] = session.execute(  # type: ignore[assignment]
        update(LedgerEntry)
        .where(LedgerEntry.transfer_id == transfer_id, LedgerEntry.kind == kind)
        .values(**changes, updated_at=func.now())
    )
    return result.rowcount
