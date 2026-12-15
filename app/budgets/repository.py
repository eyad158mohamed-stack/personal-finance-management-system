"""Budget persistence, scoped by user (ADR-0006); nothing here commits."""

import uuid
from datetime import date
from typing import Any

from sqlalchemy import CursorResult, delete, func, insert, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.budgets.models import Budget


def add(session: Session, values: dict[str, Any]) -> Budget:
    return session.scalars(insert(Budget).values(**values).returning(Budget)).one()


def get(
    session: Session, user_id: uuid.UUID, budget_id: uuid.UUID, *, for_update: bool = False
) -> Budget | None:
    statement = (
        select(Budget)
        .where(Budget.id == budget_id, Budget.user_id == user_id)
        .execution_options(populate_existing=True)
    )
    if for_update:
        statement = statement.with_for_update()
    return session.scalars(statement).one_or_none()


def update_columns(
    session: Session, user_id: uuid.UUID, budget_id: uuid.UUID, changes: dict[str, Any]
) -> None:
    session.execute(
        update(Budget)
        .where(Budget.id == budget_id, Budget.user_id == user_id)
        .values(**changes, updated_at=func.now())
    )


def remove(session: Session, user_id: uuid.UUID, budget_id: uuid.UUID) -> int:
    result: CursorResult[Any] = session.execute(  # type: ignore[assignment]
        delete(Budget).where(Budget.id == budget_id, Budget.user_id == user_id)
    )
    return result.rowcount


def list_page(
    session: Session, user_id: uuid.UUID, conditions: list[Any], offset: int, limit: int
) -> tuple[list[Budget], int]:
    where = [Budget.user_id == user_id, *conditions]
    total = session.scalar(select(func.count()).select_from(Budget).where(*where)) or 0
    rows = session.scalars(
        select(Budget)
        .where(*where)
        .order_by(Budget.month.desc(), Budget.currency, Budget.category_id, Budget.id)
        .offset(offset)
        .limit(limit)
    ).all()
    return list(rows), total


def in_month(session: Session, user_id: uuid.UUID, month: date) -> list[Budget]:
    return list(
        session.scalars(select(Budget).where(Budget.user_id == user_id, Budget.month == month))
    )


def add_unless_present(session: Session, values: dict[str, Any]) -> bool:
    """ADR-0035 step 3: `ON CONFLICT … DO NOTHING`; False when the budget already existed."""
    statement = (
        pg_insert(Budget)
        .values(**values)
        .on_conflict_do_nothing(index_elements=["user_id", "category_id", "currency", "month"])
        .returning(Budget.id)
    )
    return session.scalar(statement) is not None
