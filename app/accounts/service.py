"""Account use cases (D5 E-12 to E-18). Each write runs in one `transaction()` (ADR-0020); the
route's `current_user_for_write` has already locked the user `FOR KEY SHARE` (ADR-0024 item 4).
"""

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.accounts import repository
from app.accounts.models import Account
from app.accounts.schemas import AccountCreate, AccountOut, AccountUpdate
from app.core.db import transaction
from app.core.errors import (
    BusinessRuleViolation,
    DomainError,
    NotFound,
    register_constraint_error,
)
from app.core.http import Page, PageParams
from app.core.identity import UserContext
from app.core.money import check_aggregate
from app.ledger import service as ledger


class AccountNotFound(NotFound):
    code = "account_not_found"
    detail = "The account was not found."


class AccountNameTaken(DomainError):
    status = 409
    code = "account_name_taken"
    detail = "An account with this name already exists."


class AccountInUse(DomainError):
    status = 409
    code = "account_in_use"
    detail = "The account has transactions or transfers. Archive it instead."


class AccountArchived(BusinessRuleViolation):
    code = "account_archived"
    detail = "The account is archived. Unarchive it to add or change its transactions."


class AccountCurrencyLocked(DomainError):
    status = 409
    code = "account_currency_locked"
    detail = "The currency cannot change after the account has transactions or transfers."


# D6 §4.4. The foreign keys into accounts mean "in use" on delete but "currency locked" on a
# currency update, so they are translated where each statement runs, not registered globally.
register_constraint_error("uq_accounts_user_id_name", AccountNameTaken)
_ACCOUNT_FOREIGN_KEYS = frozenset(
    {
        "fk_ledger_entries_account_id_user_id_currency_accounts",
        "fk_transfers_from_account_id_user_id_currency_accounts",
        "fk_transfers_to_account_id_user_id_currency_accounts",
    }
)


def _is_account_reference(error: IntegrityError) -> bool:
    diag = getattr(error.orig, "diag", None)
    return getattr(diag, "constraint_name", None) in _ACCOUNT_FOREIGN_KEYS


def _views(session: Session, user: UserContext, accounts: list[Account]) -> list[AccountOut]:
    """FR-ACC-04: opening balance plus the signed entries; DR-04 for an out-of-range total."""
    totals = ledger.entry_totals(session, user.user_id, [a.id for a in accounts])
    views = []
    for account in accounts:
        balance = check_aggregate(account.opening_balance + totals.get(account.id, Decimal(0)))
        views.append(
            AccountOut.model_validate(
                {
                    **{c: getattr(account, c) for c in AccountOut.model_fields if c != "balance"},
                    "balance": balance,
                }
            )
        )
    return views


def _view(session: Session, user: UserContext, account: Account) -> AccountOut:
    return _views(session, user, [account])[0]


def _get(session: Session, user: UserContext, account_id: uuid.UUID, **lock: bool) -> Account:
    account = repository.get(session, user.user_id, account_id, **lock)
    if account is None:
        raise AccountNotFound
    return account


def create(session: Session, user: UserContext, body: AccountCreate) -> AccountOut:
    with transaction(session):
        account = repository.add(
            session,
            user_id=user.user_id,
            name=body.name,
            type=body.type,
            currency=body.currency or user.default_currency,
            opening_balance=body.opening_balance,
        )
        view = _view(session, user, account)  # inside: a 422 here leaves nothing written
    return view


def get(session: Session, user: UserContext, account_id: uuid.UUID) -> AccountOut:
    return _view(session, user, _get(session, user, account_id))


def list_accounts(
    session: Session, user: UserContext, archived: bool | None, paging: PageParams
) -> Page[AccountOut]:
    accounts, total = repository.list_page(
        session, user.user_id, archived, paging.offset, paging.page_size
    )
    return Page(
        items=_views(session, user, accounts),
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


def update(
    session: Session, user: UserContext, account_id: uuid.UUID, body: AccountUpdate
) -> AccountOut:
    """ADR-0027, ADR-0033 r2: only supplied fields, written even when equal to the stored value;
    an empty body writes nothing (DR-05)."""
    changes: dict[str, Any] = body.model_dump(exclude_unset=True)
    if not changes:
        return get(session, user, account_id)
    with transaction(session):
        if "currency" in changes:
            # FR-ACC-07. The lock makes the check authoritative: a new entry or transfer needs
            # the account FOR SHARE (ADR-0024 item 6). An unchanged currency is no change.
            account = _get(session, user, account_id, for_update=True)
            if changes["currency"] != account.currency and ledger.account_has_entries(
                session, user.user_id, account_id
            ):
                raise AccountCurrencyLocked
        try:
            changed = repository.update_columns(session, user.user_id, account_id, changes)
        except IntegrityError as error:
            if _is_account_reference(error):  # backstop of the check above (D6 §4.4)
                raise AccountCurrencyLocked from None
            raise
        if changed != 1:
            raise AccountNotFound
        view = _view(session, user, _get(session, user, account_id))
    return view


def set_archived(
    session: Session, user: UserContext, account_id: uuid.UUID, archived: bool
) -> AccountOut:
    """E-16, E-17: idempotent. Only a real state change writes (archived_at kept otherwise)."""
    with transaction(session):
        state = Account.archived_at.is_(None) if archived else Account.archived_at.is_not(None)
        values: dict[str, Any] = {"archived_at": func.now() if archived else None}
        repository.update_columns(session, user.user_id, account_id, values, state)
        view = _view(session, user, _get(session, user, account_id))
    return view


def delete(session: Session, user: UserContext, account_id: uuid.UUID) -> None:
    """E-18, ADR-0024 item 7 (DP-16): lock FOR UPDATE, then the in-use check, then delete."""
    with transaction(session):
        _get(session, user, account_id, for_update=True)
        if ledger.account_has_entries(session, user.user_id, account_id):
            raise AccountInUse
        try:
            repository.remove(session, user.user_id, account_id)
        except IntegrityError as error:
            if _is_account_reference(error):  # the NO ACTION backstop (D3 §7.2)
                raise AccountInUse from None
            raise


def lock_active(session: Session, user: UserContext, account_id: uuid.UUID) -> Account:
    """For transactions and transfers (ADR-0024 item 6): the account `FOR SHARE`, which must
    exist, be the requester's and be active (FR-ACC-05). Archiving waits on this lock."""
    account = _get(session, user, account_id, for_share=True)
    if account.archived_at is not None:
        raise AccountArchived
    return account
