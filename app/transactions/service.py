"""Transaction use cases (D5 E-19 to E-23; FR-TXN-01 to 09). Writes run in one
`transaction()` after `current_user_for_write` locked the user (ADR-0024 item 4); then the
category `FOR KEY SHARE`, the resulting account `FOR SHARE`, and for an edit the entry
`FOR UPDATE` last (ADR-0024 items 1, 5, 6, 8)."""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.accounts import service as accounts
from app.categories import service as categories
from app.categories.service import CategoryTypeMismatch
from app.core.clock import Clock, user_today
from app.core.db import transaction
from app.core.errors import BusinessRuleViolation, Conflict, NotFound
from app.core.http import Page
from app.core.identity import UserContext
from app.ledger import service as ledger
from app.ledger.models import LedgerEntry
from app.transactions.schemas import (
    TransactionCreate,
    TransactionOut,
    TransactionQuery,
    TransactionUpdate,
)


class TransactionNotFound(NotFound):
    code = "transaction_not_found"
    detail = "The transaction was not found."


class DateInFuture(BusinessRuleViolation):
    code = "date_in_future"
    detail = "The date cannot be later than today in your time zone."


class CurrencyMismatch(BusinessRuleViolation):
    code = "currency_mismatch"
    detail = "The account's currency differs from the transaction's currency."


_COLUMNS = {"type": "kind", "date": "entry_date"}  # API name -> column


def _out(entry: LedgerEntry) -> TransactionOut:
    return TransactionOut(
        id=entry.id,
        account_id=entry.account_id,
        type=entry.kind,
        amount=entry.amount,
        currency=entry.currency,
        date=entry.entry_date,
        category_id=entry.category_id,
        description=entry.description,
        notes=entry.notes,
        created_at=entry.created_at,
        updated_at=entry.updated_at,
    )


def _check_date(clock: Clock, user: UserContext, day: Any) -> None:
    if day > user_today(clock, user.time_zone):  # FR-TXN-08
        raise DateInFuture


def create(
    session: Session, user: UserContext, clock: Clock, body: TransactionCreate
) -> TransactionOut:
    _check_date(clock, user, body.date)
    with transaction(session):
        category = categories.lock_reference(session, user, body.category_id)
        account = accounts.lock_active(session, user, body.account_id)
        if category.type != body.type:  # FR-TXN-02
            raise CategoryTypeMismatch
        entry = ledger.add_transaction(
            session,
            {
                "user_id": user.user_id,
                "account_id": account.id,
                "currency": account.currency,  # FR-TXN-03: the account's currency
                "kind": body.type,
                "amount": body.amount,
                "entry_date": body.date,
                "category_id": category.id,
                "description": body.description,
                "notes": body.notes,
            },
        )
        view = _out(entry)
    return view


def get(session: Session, user: UserContext, entry_id: uuid.UUID) -> TransactionOut:
    entry = ledger.get_transaction(session, user.user_id, entry_id)
    if entry is None:
        raise TransactionNotFound
    return _out(entry)


def list_transactions(
    session: Session, user: UserContext, query: TransactionQuery
) -> Page[TransactionOut]:
    where = ledger.TransactionFilter(
        date_from=query.date_from,
        date_to=query.date_to,
        account_id=query.account_id,
        category_id=query.category_id,
        kind=query.type,
        amount_min=query.amount_min,
        amount_max=query.amount_max,
        text=query.q,
    )
    rows, total = ledger.list_transactions(
        session, user.user_id, where, query.sort, query.offset, query.page_size
    )
    return Page(
        items=[_out(e) for e in rows], total=total, page=query.page, page_size=query.page_size
    )


def update(
    session: Session,
    user: UserContext,
    clock: Clock,
    entry_id: uuid.UUID,
    body: TransactionUpdate,
) -> TransactionOut:
    """ADR-0024 item 8 and ADR-0027: only supplied fields are written; `{}` writes nothing."""
    changes: dict[str, Any] = body.model_dump(exclude_unset=True)
    if not changes:
        return get(session, user, entry_id)
    if "date" in changes:
        _check_date(clock, user, changes["date"])
    with transaction(session):
        read = ledger.get_transaction(session, user.user_id, entry_id)  # 1. no lock
        if read is None:
            raise TransactionNotFound
        read_account, read_kind = read.account_id, read.kind
        category = None
        if "category_id" in changes:  # 2.
            category = categories.lock_reference(session, user, changes["category_id"])
        account = accounts.lock_active(  # 3. the resulting account
            session, user, changes.get("account_id", read_account)
        )
        locked = ledger.get_transaction(session, user.user_id, entry_id, for_update=True)  # 4.
        if locked is None:
            raise TransactionNotFound
        # 5. a validation field the request did not supply must not have changed meanwhile
        if ("account_id" not in changes and locked.account_id != read_account) or (
            "type" not in changes and locked.kind != read_kind
        ):
            raise Conflict
        # 6. validate the resulting state
        if account.currency != locked.currency:  # MD-2, RC-01: a move keeps the currency
            raise CurrencyMismatch
        kind = changes.get("type", locked.kind)
        # A kept category has the stored kind's type (DP-03 composite key).
        category_type = category.type if category is not None else locked.kind
        if category_type != kind:
            raise CategoryTypeMismatch
        ledger.update_transaction(  # 7.
            session,
            user.user_id,
            entry_id,
            {_COLUMNS.get(name, name): value for name, value in changes.items()},
        )
        view = get(session, user, entry_id)
    return view


def delete(session: Session, user: UserContext, entry_id: uuid.UUID) -> None:
    """E-23 (ADR-0024 item 10): by ID and requester, no account lock."""
    with transaction(session):
        if ledger.delete_transaction(session, user.user_id, entry_id) != 1:
            raise TransactionNotFound
