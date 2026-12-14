"""Account persistence. Every query is scoped by `user_id` (ADR-0006); nothing here commits
(ADR-0020)."""

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import CursorResult, delete, func, insert, select, update
from sqlalchemy.orm import Session

from app.accounts.models import Account


def add(
    session: Session,
    *,
    user_id: uuid.UUID,
    name: str,
    type: str,
    currency: str,
    opening_balance: Decimal,
) -> Account:
    statement = (
        insert(Account)
        .values(
            user_id=user_id,
            name=name,
            type=type,
            currency=currency,
            opening_balance=opening_balance,
        )
        .returning(Account)
    )
    return session.scalars(statement).one()


def get(
    session: Session,
    user_id: uuid.UUID,
    account_id: uuid.UUID,
    *,
    for_update: bool = False,
    for_share: bool = False,
) -> Account | None:
    """`for_update`: the account `FOR UPDATE` (ADR-0024 item 7); `for_share`: `FOR SHARE` for an
    entry or transfer write (item 6). Always re-reads the row, since Core updates bypass the
    identity map (ADR-0027 item 3)."""
    statement = (
        select(Account)
        .where(Account.id == account_id, Account.user_id == user_id)
        .execution_options(populate_existing=True)
    )
    if for_update or for_share:
        statement = statement.with_for_update(read=for_share)
    return session.scalars(statement).one_or_none()


def list_page(
    session: Session, user_id: uuid.UUID, archived: bool | None, offset: int, limit: int
) -> tuple[list[Account], int]:
    condition = [Account.user_id == user_id]
    if archived is not None:
        condition.append(
            Account.archived_at.is_not(None) if archived else Account.archived_at.is_(None)
        )
    total = session.scalar(select(func.count()).select_from(Account).where(*condition)) or 0
    rows = session.scalars(
        select(Account)
        .where(*condition)
        .order_by(Account.name, Account.id)  # D5 E-13: name, then id (stable pages)
        .offset(offset)
        .limit(limit)
    ).all()
    return list(rows), total


def update_columns(
    session: Session,
    user_id: uuid.UUID,
    account_id: uuid.UUID,
    changes: dict[str, Any],
    *extra_conditions: Any,
) -> int:
    """One Core UPDATE with exactly the given columns plus `updated_at = now()` (ADR-0033 r2,
    DR-11). Returns the number of rows changed."""
    statement = (
        update(Account)
        .where(Account.id == account_id, Account.user_id == user_id, *extra_conditions)
        .values(**changes, updated_at=func.now())
    )
    result: CursorResult[Any] = session.execute(statement)  # type: ignore[assignment]
    return result.rowcount


def remove(session: Session, user_id: uuid.UUID, account_id: uuid.UUID) -> None:
    session.execute(delete(Account).where(Account.id == account_id, Account.user_id == user_id))
