"""Budget operations. Task 10 adds only the category-reference implementation (ADR-0018);
the budget endpoints come with Task 13."""

import uuid

from sqlalchemy import exists, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.budgets.models import Budget
from app.core.errors import DomainError


class BudgetReassignmentConflict(DomainError):
    status = 409
    code = "budget_reassignment_conflict"
    detail = "The replacement category already has a budget for the same month and currency."


_BUDGET_UNIQUE = "uq_budgets_user_id_category_id_currency_month"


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
