"""Budget use cases (D5 E-34 to E-38; FR-BUD-01 to 05) and the category-reference
implementation (ADR-0018). Writes lock a supplied category `FOR KEY SHARE`, then, for an edit,
the budget `FOR UPDATE` last (ADR-0024 items 5 and 10). Spent comes from `reports.queries`
(ADR-0010, D2 E3)."""

import uuid
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import exists, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.budgets import repository
from app.budgets.models import Budget
from app.budgets.schemas import (
    BudgetCopy,
    BudgetCreate,
    BudgetOut,
    BudgetQuery,
    BudgetStatus,
    BudgetUpdate,
    CopyResult,
    Progress,
)
from app.categories import service as categories
from app.categories.service import CategoryTypeMismatch
from app.core.db import transaction
from app.core.errors import BusinessRuleViolation, DomainError, NotFound, register_constraint_error
from app.core.http import Page
from app.core.identity import UserContext
from app.core.money import check_aggregate
from app.reports import queries


class BudgetReassignmentConflict(DomainError):
    status = 409
    code = "budget_reassignment_conflict"
    detail = "The replacement category already has a budget for the same month and currency."


_BUDGET_UNIQUE = "uq_budgets_user_id_category_id_currency_month"


class BudgetNotFound(NotFound):
    code = "budget_not_found"
    detail = "The budget was not found."


class BudgetAlreadyExists(DomainError):
    status = 409
    code = "budget_already_exists"
    detail = "A budget for this category, currency and month already exists."


class SameMonth(BusinessRuleViolation):
    code = "same_month"
    detail = "The source and target months must differ."


register_constraint_error(_BUDGET_UNIQUE, BudgetAlreadyExists)  # FR-BUD-02 (D3 §11.1)

_HUNDRED = Decimal(100)


def progress(amount: Decimal, spent: Decimal) -> Progress:
    """FR-BUD-05 on exact decimals; `percentage_used` is display-only, half-up (D5 §6.6)."""
    status: BudgetStatus
    if spent * 100 < amount * 80:
        status = "on_track"
    elif spent * 100 <= amount * 100:
        status = "warning"
    else:
        status = "exceeded"
    percentage = (spent / amount * _HUNDRED).quantize(Decimal("0.01"), ROUND_HALF_UP)
    return Progress(
        spent=check_aggregate(spent),
        remaining=check_aggregate(amount - spent),
        percentage_used=f"{percentage:f}",
        status=status,
    )


def _views(session: Session, user: UserContext, budgets: list[Budget]) -> list[BudgetOut]:
    spent = queries.budget_spent(
        session, user.user_id, [(b.category_id, b.currency, b.month) for b in budgets]
    )
    views = []
    for budget in budgets:
        done = progress(
            budget.amount,
            spent.get((budget.category_id, budget.currency, budget.month), Decimal(0)),
        )
        views.append(
            BudgetOut(
                id=budget.id,
                category_id=budget.category_id,
                currency=budget.currency,
                month=budget.month,
                amount=budget.amount,
                created_at=budget.created_at,
                updated_at=budget.updated_at,
                **done.model_dump(),
            )
        )
    return views


def _expense_category(session: Session, user: UserContext, category_id: uuid.UUID) -> None:
    """FR-BUD-01: own or system, expense only, locked `FOR KEY SHARE` (ADR-0024 item 5)."""
    if categories.lock_reference(session, user, category_id).type != "expense":
        raise CategoryTypeMismatch


def create(session: Session, user: UserContext, body: BudgetCreate) -> BudgetOut:
    with transaction(session):
        _expense_category(session, user, body.category_id)
        budget = repository.add(session, {"user_id": user.user_id, **body.model_dump()})
        (view,) = _views(session, user, [budget])
    return view


def get(session: Session, user: UserContext, budget_id: uuid.UUID) -> BudgetOut:
    budget = repository.get(session, user.user_id, budget_id)
    if budget is None:
        raise BudgetNotFound
    (view,) = _views(session, user, [budget])
    return view


def list_budgets(session: Session, user: UserContext, query: BudgetQuery) -> Page[BudgetOut]:
    conditions: list[Any] = [
        column == value
        for column, value in (
            (Budget.month, query.month),
            (Budget.currency, query.currency),
            (Budget.category_id, query.category_id),
        )
        if value is not None
    ]
    rows, total = repository.list_page(
        session, user.user_id, conditions, query.offset, query.page_size
    )
    return Page(
        items=_views(session, user, rows), total=total, page=query.page, page_size=query.page_size
    )


def update_budget(
    session: Session, user: UserContext, budget_id: uuid.UUID, body: BudgetUpdate
) -> BudgetOut:
    """ADR-0024 item 10: category lock if supplied, then the budget `FOR UPDATE` last. No
    unlocked read is needed and there is no concurrent-modification 409."""
    changes: dict[str, Any] = body.model_dump(exclude_unset=True)
    if not changes:
        return get(session, user, budget_id)
    with transaction(session):
        if "category_id" in changes:
            _expense_category(session, user, changes["category_id"])
        if repository.get(session, user.user_id, budget_id, for_update=True) is None:
            raise BudgetNotFound
        repository.update_columns(session, user.user_id, budget_id, changes)
        view = get(session, user, budget_id)
    return view


def delete(session: Session, user: UserContext, budget_id: uuid.UUID) -> None:
    with transaction(session):
        if repository.remove(session, user.user_id, budget_id) != 1:
            raise BudgetNotFound


class CategoryReferences:
    """ADR-0018: budgets implement the `categories` reference interface structurally."""

    def in_use(self, session: Session, user_id: uuid.UUID, category_id: uuid.UUID) -> bool:
        return bool(
            session.scalar(
                select(exists().where(Budget.user_id == user_id, Budget.category_id == category_id))
            )
        )

    def reassign(
        self, session: Session, user_id: uuid.UUID, from_id: uuid.UUID, to_id: uuid.UUID
    ) -> None:
        """A duplicate (category, month, currency) is a 409 and the caller rolls back
        (FR-CAT-05, ADR-0026 item 1.4)."""
        try:
            session.execute(
                update(Budget)
                .where(Budget.user_id == user_id, Budget.category_id == from_id)
                .values(category_id=to_id, updated_at=func.now())
            )
        except IntegrityError as error:
            diag = getattr(error.orig, "diag", None)
            if getattr(diag, "constraint_name", None) == _BUDGET_UNIQUE:
                raise BudgetReassignmentConflict from None
            raise


def copy_month(session: Session, user: UserContext, body: BudgetCopy) -> CopyResult:
    """FR-BUD-06 (ADR-0035): copy every source budget that has no twin in the target month."""
    if body.source_month == body.target_month:
        raise SameMonth
    with transaction(session):
        sources = repository.in_month(session, user.user_id, body.source_month)  # 1. no lock
        alive = {
            category_id
            for category_id in sorted({b.category_id for b in sources})  # 2. ascending
            if categories.try_lock_reference(session, user, category_id)
        }
        created = sum(  # 3.
            repository.add_unless_present(
                session,
                {
                    "user_id": user.user_id,
                    "category_id": budget.category_id,
                    "currency": budget.currency,
                    "month": body.target_month,
                    "amount": budget.amount,
                },
            )
            for budget in sources
            if budget.category_id in alive
        )
    return CopyResult(created=created, skipped=len(sources) - created)
