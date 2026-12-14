"""Transfer endpoints E-24 to E-28 (D5 §6.4). HTTP only; rules live in the service."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.auth.dependencies import CurrentUser, CurrentUserForWrite
from app.core.clock import ClockDep
from app.core.db import get_session
from app.core.http import Page
from app.transfers import service
from app.transfers.schemas import TransferCreate, TransferOut, TransferQuery, TransferUpdate

router = APIRouter(prefix="/api/v1/transfers", tags=["transfers"])

SessionDep = Annotated[Session, Depends(get_session)]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_transfer(
    body: TransferCreate,
    user: CurrentUserForWrite,
    session: SessionDep,
    clock: ClockDep,
    response: Response,
) -> TransferOut:
    created = service.create(session, user, clock, body)
    response.headers["Location"] = f"{router.prefix}/{created.id}"  # D5 G-10
    return created


@router.get("")
def list_transfers(
    user: CurrentUser, session: SessionDep, query: Annotated[TransferQuery, Query()]
) -> Page[TransferOut]:
    return service.list_transfers(session, user, query)


@router.get("/{transfer_id}")
def get_transfer(transfer_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> TransferOut:
    return service.get(session, user, transfer_id)


@router.patch("/{transfer_id}")
def update_transfer(
    transfer_id: uuid.UUID,
    body: TransferUpdate,
    user: CurrentUserForWrite,
    session: SessionDep,
    clock: ClockDep,
) -> TransferOut:
    return service.update(session, user, clock, transfer_id, body)


@router.delete("/{transfer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transfer(transfer_id: uuid.UUID, user: CurrentUserForWrite, session: SessionDep) -> None:
    service.delete(session, user, transfer_id)
