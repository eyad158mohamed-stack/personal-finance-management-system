"""Budget endpoints E-34 to E-38 (D5 §6.6). HTTP only; rules live in the service."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser, CurrentUserForWrite
from app.budgets import service
from app.budgets.schemas import (
    BudgetCopy,
    BudgetCreate,
    BudgetOut,
    BudgetQuery,
    BudgetUpdate,
    CopyResult,
)
from app.core.db import get_session
from app.core.http import Page

router = APIRouter(prefix="/api/v1/budgets", tags=["budgets"])

SessionDep = Annotated[Session, Depends(get_session)]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_budget(
    body: BudgetCreate, user: CurrentUserForWrite, session: SessionDep, response: Response
) -> BudgetOut:
    created = service.create(session, user, body)
    response.headers["Location"] = f"{router.prefix}/{created.id}"  # D5 G-10
    return created


@router.post("/copy")
def copy_budgets(body: BudgetCopy, user: CurrentUserForWrite, session: SessionDep) -> CopyResult:
    return service.copy_month(session, user, body)


@router.get("")
def list_budgets(
    user: CurrentUser, session: SessionDep, query: Annotated[BudgetQuery, Query()]
) -> Page[BudgetOut]:
    return service.list_budgets(session, user, query)


@router.get("/{budget_id}")
def get_budget(budget_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> BudgetOut:
    return service.get(session, user, budget_id)


@router.patch("/{budget_id}")
def update_budget(
    budget_id: uuid.UUID, body: BudgetUpdate, user: CurrentUserForWrite, session: SessionDep
) -> BudgetOut:
    return service.update_budget(session, user, budget_id, body)


@router.delete("/{budget_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_budget(budget_id: uuid.UUID, user: CurrentUserForWrite, session: SessionDep) -> None:
    service.delete(session, user, budget_id)
