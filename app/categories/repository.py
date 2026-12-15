"""Category persistence. A user sees system categories (null owner) and their own (ADR-0006,
FR-CAT-02); nothing here commits (ADR-0020)."""

import uuid
from typing import Any

from sqlalchemy import CursorResult, delete, func, insert, or_, select, update
from sqlalchemy.orm import Session

from app.categories.models import Category


def _visible(user_id: uuid.UUID) -> Any:
    return or_(Category.user_id == user_id, Category.user_id.is_(None))


def get_visible(session: Session, user_id: uuid.UUID, category_id: uuid.UUID) -> Category | None:
    statement = (
        select(Category)
        .where(Category.id == category_id, _visible(user_id))
        .execution_options(populate_existing=True)
    )
    return session.scalars(statement).one_or_none()


def lock_own(session: Session, user_id: uuid.UUID, category_id: uuid.UUID) -> Category | None:
    """ADR-0024 item 5: the category to delete, `FOR UPDATE`, owner-scoped, so a system or
    another user's category is never locked."""
    statement = (
        select(Category)
        .where(Category.id == category_id, Category.user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return session.scalars(statement).one_or_none()


def lock_visible(session: Session, user_id: uuid.UUID, category_id: uuid.UUID) -> Category | None:
    """ADR-0024 item 5: a referenced category `FOR KEY SHARE`, own or system."""
    statement = (
        select(Category)
        .where(Category.id == category_id, _visible(user_id))
        .with_for_update(read=True, key_share=True)
        .execution_options(populate_existing=True)
    )
    return session.scalars(statement).one_or_none()


def system_name_exists(session: Session, name: str, type: str) -> bool:
    """D3 §4.7: a user name must not clash with a system name of the same type (app-enforced)."""
    statement = select(Category.id).where(
        Category.user_id.is_(None), func.lower(Category.name) == name.lower(), Category.type == type
    )
    return session.scalar(statement.limit(1)) is not None


def add(session: Session, user_id: uuid.UUID, name: str, type: str) -> Category:
    statement = insert(Category).values(user_id=user_id, name=name, type=type).returning(Category)
    return session.scalars(statement).one()


def rename(session: Session, user_id: uuid.UUID, category_id: uuid.UUID, name: str) -> int:
    """The row lock comes from this UPDATE (ADR-0024 item 10); owner-scoped, so a system
    category matches nothing (DR-10)."""
    statement = (
        update(Category)
        .where(Category.id == category_id, Category.user_id == user_id)
        .values(name=name, updated_at=func.now())
    )
    result: CursorResult[Any] = session.execute(statement)  # type: ignore[assignment]
    return result.rowcount


def remove(session: Session, user_id: uuid.UUID, category_id: uuid.UUID) -> None:
    session.execute(delete(Category).where(Category.id == category_id, Category.user_id == user_id))


def list_page(
    session: Session, user_id: uuid.UUID, type: str | None, offset: int, limit: int
) -> tuple[list[Category], int]:
    condition = [_visible(user_id)]
    if type is not None:
        condition.append(Category.type == type)
    total = session.scalar(select(func.count()).select_from(Category).where(*condition)) or 0
    rows = session.scalars(
        select(Category)
        .where(*condition)
        .order_by(Category.type, func.lower(Category.name), Category.id)  # D5 E-29
        .offset(offset)
        .limit(limit)
    ).all()
    return list(rows), total
