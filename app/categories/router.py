"""Category endpoints E-29 to E-33 (D5 §6.5). HTTP only; rules live in the service."""

import uuid
from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser, CurrentUserForWrite
from app.categories import service
from app.categories.references import CategoryReferences
from app.categories.schemas import CategoryCreate, CategoryOut, CategoryType, CategoryUpdate
from app.core.db import get_session
from app.core.http import Page, PageParams

router = APIRouter(prefix="/api/v1/categories", tags=["categories"])

SessionDep = Annotated[Session, Depends(get_session)]


def get_reference_holders(request: Request) -> Sequence[CategoryReferences]:
    """The implementations `app.main` registered (ADR-0018 item 3)."""
    holders: Sequence[CategoryReferences] = request.app.state.category_references
    return holders


@router.get("")
def list_categories(
    user: CurrentUser,
    session: SessionDep,
    paging: Annotated[PageParams, Query()],
    type: CategoryType | None = None,
) -> Page[CategoryOut]:
    return service.list_categories(session, user, type, paging)


@router.get("/{category_id}")
def get_category(category_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> CategoryOut:
    return service.get(session, user, category_id)


@router.post("", status_code=status.HTTP_201_CREATED)
def create_category(
    body: CategoryCreate, user: CurrentUserForWrite, session: SessionDep, response: Response
) -> CategoryOut:
    category = service.create(session, user, body)
    response.headers["Location"] = f"{router.prefix}/{category.id}"  # D5 G-10
    return category


@router.patch("/{category_id}")
def update_category(
    category_id: uuid.UUID, body: CategoryUpdate, user: CurrentUserForWrite, session: SessionDep
) -> CategoryOut:
    return service.update(session, user, category_id, body)


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(
    category_id: uuid.UUID,
    user: CurrentUserForWrite,
    session: SessionDep,
    holders: Annotated[Sequence[CategoryReferences], Depends(get_reference_holders)],
    replacement_category_id: uuid.UUID | None = None,
) -> None:
    service.delete(session, user, category_id, replacement_category_id, holders)
