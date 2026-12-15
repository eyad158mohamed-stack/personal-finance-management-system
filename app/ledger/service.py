"""The ledger's public operations (ADR-0015). Balances are computed on read (ADR-0003, D3 §5.2):
income and transfer_in count positive, expense and transfer_out negative."""

import uuid
from collections.abc import Collection
from decimal import Decimal

from sqlalchemy import case, exists, func, select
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
