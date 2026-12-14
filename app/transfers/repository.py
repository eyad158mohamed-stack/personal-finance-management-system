"""Transfer header persistence, scoped by user (ADR-0006); nothing here commits."""

import uuid
from typing import Any

from sqlalchemy import CursorResult, delete, func, insert, or_, select, update
from sqlalchemy.orm import Session

from app.transfers.models import Transfer

_SORTS = {
    "-date": (Transfer.transfer_date.desc(), Transfer.created_at.desc(), Transfer.id),
    "date": (Transfer.transfer_date, Transfer.created_at, Transfer.id),
}


def add(session: Session, values: dict[str, Any]) -> Transfer:
    return session.scalars(insert(Transfer).values(**values).returning(Transfer)).one()


def get(
    session: Session, user_id: uuid.UUID, transfer_id: uuid.UUID, *, for_update: bool = False
) -> Transfer | None:
    statement = (
        select(Transfer)
        .where(Transfer.id == transfer_id, Transfer.user_id == user_id)
        .execution_options(populate_existing=True)
    )
    if for_update:
        statement = statement.with_for_update()
    return session.scalars(statement).one_or_none()


def update_header(
    session: Session, user_id: uuid.UUID, transfer_id: uuid.UUID, changes: dict[str, Any]
) -> int:
    result: CursorResult[Any] = session.execute(  # type: ignore[assignment]
        update(Transfer)
        .where(Transfer.id == transfer_id, Transfer.user_id == user_id)
        .values(**changes, updated_at=func.now())
    )
    return result.rowcount


def remove(session: Session, user_id: uuid.UUID, transfer_id: uuid.UUID) -> int:
    """The legs go with it (`ON DELETE CASCADE`, ADR-0024 item 9)."""
    result: CursorResult[Any] = session.execute(  # type: ignore[assignment]
        delete(Transfer).where(Transfer.id == transfer_id, Transfer.user_id == user_id)
    )
    return result.rowcount


def list_page(
    session: Session,
    user_id: uuid.UUID,
    conditions: list[Any],
    sort: str,
    offset: int,
    limit: int,
) -> tuple[list[Transfer], int]:
    where = [Transfer.user_id == user_id, *conditions]
    total = session.scalar(select(func.count()).select_from(Transfer).where(*where)) or 0
    rows = session.scalars(
        select(Transfer).where(*where).order_by(*_SORTS[sort]).offset(offset).limit(limit)
    ).all()
    return list(rows), total


def either_account(account_id: uuid.UUID) -> Any:
    return or_(Transfer.from_account_id == account_id, Transfer.to_account_id == account_id)
