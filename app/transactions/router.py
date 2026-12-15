"""Transaction endpoints E-19 to E-23 (D5 §6.3). HTTP only; rules live in the service."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser, CurrentUserForWrite
from app.core.clock import ClockDep
from app.core.db import get_session
from app.core.http import Page
from app.transactions import service
from app.transactions.schemas import (
    TransactionCreate,
    TransactionOut,
    TransactionQuery,
    TransactionUpdate,
)

router = APIRouter(prefix="/api/v1/transactions", tags=["transactions"])

SessionDep = Annotated[Session, Depends(get_session)]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_transaction(
    body: TransactionCreate,
    user: CurrentUserForWrite,
    session: SessionDep,
    clock: ClockDep,
    response: Response,
) -> TransactionOut:
    created = service.create(session, user, clock, body)
    response.headers["Location"] = f"{router.prefix}/{created.id}"  # D5 G-10
    return created


@router.get("")
def list_transactions(
    user: CurrentUser, session: SessionDep, query: Annotated[TransactionQuery, Query()]
) -> Page[TransactionOut]:
    return service.list_transactions(session, user, query)


@router.get("/{transaction_id}")
def get_transaction(
    transaction_id: uuid.UUID, user: CurrentUser, session: SessionDep
) -> TransactionOut:
    return service.get(session, user, transaction_id)


@router.patch("/{transaction_id}")
def update_transaction(
    transaction_id: uuid.UUID,
    body: TransactionUpdate,
    user: CurrentUserForWrite,
    session: SessionDep,
    clock: ClockDep,
) -> TransactionOut:
    return service.update(session, user, clock, transaction_id, body)


@router.delete("/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(
    transaction_id: uuid.UUID, user: CurrentUserForWrite, session: SessionDep
) -> None:
    service.delete(session, user, transaction_id)
