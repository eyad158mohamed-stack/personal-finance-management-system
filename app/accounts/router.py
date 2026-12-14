"""Account endpoints E-12 to E-18 (D5 §6.2). HTTP only; rules live in the service."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.accounts import service
from app.accounts.schemas import AccountCreate, AccountOut, AccountUpdate
from app.auth.dependencies import CurrentUser, CurrentUserForWrite
from app.core.db import get_session
from app.core.http import Page, PageParams

router = APIRouter(prefix="/api/v1/accounts", tags=["accounts"])

SessionDep = Annotated[Session, Depends(get_session)]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_account(
    body: AccountCreate, user: CurrentUserForWrite, session: SessionDep, response: Response
) -> AccountOut:
    account = service.create(session, user, body)
    response.headers["Location"] = f"{router.prefix}/{account.id}"  # D5 G-10
    return account


@router.get("")
def list_accounts(
    user: CurrentUser,
    session: SessionDep,
    paging: Annotated[PageParams, Query()],
    archived: bool | None = None,
) -> Page[AccountOut]:
    return service.list_accounts(session, user, archived, paging)


@router.get("/{account_id}")
def get_account(account_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> AccountOut:
    return service.get(session, user, account_id)


@router.patch("/{account_id}")
def update_account(
    account_id: uuid.UUID, body: AccountUpdate, user: CurrentUserForWrite, session: SessionDep
) -> AccountOut:
    return service.update(session, user, account_id, body)


@router.post("/{account_id}/archive")
def archive_account(
    account_id: uuid.UUID, user: CurrentUserForWrite, session: SessionDep
) -> AccountOut:
    return service.set_archived(session, user, account_id, archived=True)


@router.post("/{account_id}/unarchive")
def unarchive_account(
    account_id: uuid.UUID, user: CurrentUserForWrite, session: SessionDep
) -> AccountOut:
    return service.set_archived(session, user, account_id, archived=False)


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(account_id: uuid.UUID, user: CurrentUserForWrite, session: SessionDep) -> None:
    service.delete(session, user, account_id)
