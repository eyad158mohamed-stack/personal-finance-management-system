"""Transfer use cases (D5 E-24 to E-28; FR-TRF-01 to 07; ADR-0004, ADR-0024 items 6 and 9,
ADR-0033 item 4). Both accounts are locked `FOR SHARE` by separate statements in ascending
ID order; an edit then locks the header `FOR UPDATE` and writes header, out leg, in leg."""

import logging
import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.accounts import service as accounts
from app.core.clock import Clock, user_today
from app.core.db import transaction
from app.core.errors import BusinessRuleViolation, NotFound
from app.core.http import Page
from app.core.identity import UserContext
from app.ledger import service as ledger
from app.transfers import repository
from app.transfers.models import Transfer
from app.transfers.schemas import TransferCreate, TransferOut, TransferQuery, TransferUpdate

logger = logging.getLogger(__name__)


class TransferNotFound(NotFound):
    code = "transfer_not_found"
    detail = "The transfer was not found."


class SameAccount(BusinessRuleViolation):
    code = "same_account"
    detail = "A transfer needs two different accounts."


class DateInFuture(BusinessRuleViolation):
    code = "date_in_future"
    detail = "The date cannot be later than today in your time zone."


class CurrencyMismatch(BusinessRuleViolation):
    code = "currency_mismatch"
    detail = "Both accounts of a transfer must have the same currency."


class LegInvariantBroken(RuntimeError):
    """ADR-0024 item 9 step 5: a statement did not affect exactly one row (generic 500)."""


def _out(transfer: Transfer) -> TransferOut:
    return TransferOut(
        id=transfer.id,
        from_account_id=transfer.from_account_id,
        to_account_id=transfer.to_account_id,
        amount=transfer.amount,
        currency=transfer.currency,
        date=transfer.transfer_date,
        description=transfer.description,
        created_at=transfer.created_at,
        updated_at=transfer.updated_at,
    )


def _check_date(clock: Clock, user: UserContext, day: Any) -> None:
    if day > user_today(clock, user.time_zone):  # FR-TRF-07
        raise DateInFuture


def _lock_accounts(session: Session, user: UserContext, *account_ids: uuid.UUID) -> None:
    for account_id in sorted(account_ids):  # one statement per row, ascending (ADR-0024)
        accounts.lock_active(session, user, account_id)


def create(session: Session, user: UserContext, clock: Clock, body: TransferCreate) -> TransferOut:
    if body.from_account_id == body.to_account_id:
        raise SameAccount
    _check_date(clock, user, body.date)
    with transaction(session):
        locked = {}
        for account_id in sorted((body.from_account_id, body.to_account_id)):
            locked[account_id] = accounts.lock_active(session, user, account_id)
        currency = locked[body.from_account_id].currency
        if locked[body.to_account_id].currency != currency:  # FR-TRF-03
            raise CurrencyMismatch
        transfer = repository.add(
            session,
            {
                "user_id": user.user_id,
                "from_account_id": body.from_account_id,
                "to_account_id": body.to_account_id,
                "currency": currency,
                "amount": body.amount,
                "transfer_date": body.date,
                "description": body.description,
            },
        )
        ledger.add_transfer_legs(
            session,
            user.user_id,
            transfer.id,
            {"transfer_out": body.from_account_id, "transfer_in": body.to_account_id},
            currency,
            body.amount,
            body.date,
        )
        view = _out(transfer)
    return view


def get(session: Session, user: UserContext, transfer_id: uuid.UUID) -> TransferOut:
    transfer = repository.get(session, user.user_id, transfer_id)
    if transfer is None:
        raise TransferNotFound
    return _out(transfer)


def list_transfers(session: Session, user: UserContext, query: TransferQuery) -> Page[TransferOut]:
    conditions: list[Any] = []
    if query.date_from is not None:
        conditions.append(Transfer.transfer_date >= query.date_from)
    if query.date_to is not None:
        conditions.append(Transfer.transfer_date <= query.date_to)
    if query.account_id is not None:
        conditions.append(repository.either_account(query.account_id))
    rows, total = repository.list_page(
        session, user.user_id, conditions, query.sort, query.offset, query.page_size
    )
    return Page(
        items=[_out(t) for t in rows], total=total, page=query.page, page_size=query.page_size
    )


def update(
    session: Session,
    user: UserContext,
    clock: Clock,
    transfer_id: uuid.UUID,
    body: TransferUpdate,
) -> TransferOut:
    """ADR-0024 item 9; `{}` writes nothing (ADR-0033)."""
    changes: dict[str, Any] = body.model_dump(exclude_unset=True)
    if not changes:
        return get(session, user, transfer_id)
    if "date" in changes:
        _check_date(clock, user, changes["date"])
    with transaction(session):
        read = repository.get(session, user.user_id, transfer_id)  # 1. no lock
        if read is None:
            raise TransferNotFound
        _lock_accounts(session, user, read.from_account_id, read.to_account_id)  # 2.
        if repository.get(session, user.user_id, transfer_id, for_update=True) is None:  # 3.
            raise TransferNotFound
        header = {
            {"date": "transfer_date"}.get(name, name): value for name, value in changes.items()
        }
        legs = {
            {"date": "entry_date"}.get(name, name): value
            for name, value in changes.items()
            if name in ("amount", "date")
        }
        counts = [
            repository.update_header(session, user.user_id, transfer_id, header),
            ledger.update_transfer_leg(session, transfer_id, "transfer_out", legs),
            ledger.update_transfer_leg(session, transfer_id, "transfer_in", legs),
        ]
        if counts != [1, 1, 1]:  # 5. each statement affects exactly one row
            logger.error("transfers.leg_invariant_broken", extra={"counts": counts})
            raise LegInvariantBroken
        view = get(session, user, transfer_id)
    return view


def delete(session: Session, user: UserContext, transfer_id: uuid.UUID) -> None:
    """E-28: no account lock; the legs cascade."""
    with transaction(session):
        if repository.remove(session, user.user_id, transfer_id) != 1:
            raise TransferNotFound
