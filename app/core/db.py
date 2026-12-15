"""Database engine, sessions and transaction ownership (ADR-0002, ADR-0020, ADR-0021, D6 §4).

- One pooled engine per process, created without connecting and disposed at shutdown.
- `get_session`: one Session per request; closing it rolls back; it never commits.
- `transaction`: the only place a request's work is committed (ADR-0020 rule 4).
- Repositories only flush; a service method another service calls joins the caller's
  transaction and never opens `transaction` itself (rules 5 and 6).
"""

import functools
import logging
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from datetime import datetime
from decimal import Decimal
from typing import Annotated, NoReturn

from fastapi import Depends, Request
from sqlalchemy import (
    CHAR,
    CheckConstraint,
    DateTime,
    Engine,
    MetaData,
    Numeric,
    create_engine,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Session, mapped_column

from app.core.config import Settings

logger = logging.getLogger(__name__)

# D6 §4.4 / DR-34: stable constraint names, which the error mapping of app.core.errors uses.
NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
}


class Base(DeclarativeBase):
    """Declarative base every model imports (ADR-0019 item 2)."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


# Column types shared by the models (D3 §1.3).
UuidPk = Annotated[
    uuid.UUID, mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
]
Timestamp = Annotated[datetime, mapped_column(DateTime(timezone=True), server_default=func.now())]
CurrencyCode = Annotated[str, mapped_column(CHAR(3))]
MoneyValue = Annotated[Decimal, mapped_column(Numeric(14, 2))]  # D3 §1.4: never float


def currency_format_check(column: str = "currency") -> CheckConstraint:
    """D3 C-21: upper-case three letters; the allow-list is the application's (DP-05)."""
    return CheckConstraint(f"{column} ~ '^[A-Z]{{3}}$'", name=f"{column}_format")


class TransactionUsageError(RuntimeError):
    """A programming error in transaction handling. It fails tests and becomes a 500."""


def create_db_engine(settings: Settings) -> Engine:
    """The application's pooled engine (D6 §4.1, DR-33). Creating it opens no connection.

    - pool_pre_ping replaces a connection the database dropped before it is used.
    - hide_parameters keeps bound values (password hashes, personal data) out of error
      messages and logs.
    - Isolation stays PostgreSQL's default, READ COMMITTED. No statement or lock timeout
      (DR-28); the readiness engine of app.core.health has its own short timeouts.
    """
    return create_engine(
        settings.database_url.get_secret_value(),
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_pre_ping=True,
        hide_parameters=True,
    )


def get_engine(request: Request) -> Engine:
    engine: Engine = request.app.state.engine
    return engine


def get_session(engine: Annotated[Engine, Depends(get_engine)]) -> Iterator[Session]:
    """One Session per request (ADR-0020 rules 1 and 2). FastAPI caches it per request, so
    every dependency of one request shares it. Closing rolls back whatever was not committed;
    this dependency never commits."""
    with Session(engine, expire_on_commit=False) as session:
        yield session


_ACTIVE_OPERATION = "pfms.transaction_active"


@contextmanager
def transaction(session: Session) -> Iterator[Session]:
    """ADR-0020 rule 4: the use case's single commit.

    - Entering while an operation is active raises TransactionUsageError (no nesting). It
      never calls begin() and never makes a savepoint: an autobegun transaction is joined.
    - Normal exit commits once. A failed commit rolls back and re-raises.
    - An exception inside the block rolls back and propagates unchanged.
    """
    if session.info.get(_ACTIVE_OPERATION):
        raise TransactionUsageError("transaction() is already active on this Session")
    session.info[_ACTIVE_OPERATION] = True
    try:
        try:
            yield session
        except BaseException:
            _rollback_quietly(session)
            raise
        try:
            session.commit()
        except BaseException:
            _rollback_quietly(session)
            raise
    finally:
        session.info.pop(_ACTIVE_OPERATION, None)


def _rollback_quietly(session: Session) -> None:
    """Roll back without replacing the exception being raised. If the rollback itself fails
    (the connection is gone), closing the Session at request end discards the connection."""
    try:
        session.rollback()
    except Exception:
        logger.warning("db.rollback_failed", exc_info=True)


def end_read_transaction(session: Session) -> None:
    """ADR-0020 rule 9 (c): end a read-only transaction, returning its connection to the
    pool. Copy what you need from ORM objects first: rollback expires them."""
    if session.info.get(_ACTIVE_OPERATION):
        raise TransactionUsageError("end_read_transaction() inside transaction()")
    session.rollback()


def assert_no_transaction(session: Session) -> None:
    """ADR-0020 rule 9 (d): guard before work that must not hold a transaction (Argon2)."""
    if session.in_transaction():
        raise TransactionUsageError("a transaction is open where none may be")


SecurityStateAction = Callable[[Session], None]
_ALLOWLISTED_ACTIONS: set[Callable[..., None]] = set()


def allowlisted_security_state[F: Callable[..., None]](action: F) -> F:
    """Mark one of the ADR-0021 item 1 updates (S1 to S3). Adding one needs a new ADR.
    Its arguments, if any, are bound with `functools.partial`; the Session comes last."""
    _ALLOWLISTED_ACTIONS.add(action)
    return action


def persist_security_state_then_raise(
    session: Session, action: SecurityStateAction, error: Exception
) -> NoReturn:
    """ADR-0021 item 2: (a) roll back everything pending, (b) run only the allowlisted
    update in a fresh transaction, (c) commit it, (d) raise the domain error.

    A failure in (b) or (c) rolls back and propagates, so the client gets a generic 500
    (item 6) and never an error that claims state was recorded.
    """
    target = action.func if isinstance(action, functools.partial) else action
    if target not in _ALLOWLISTED_ACTIONS:
        raise TransactionUsageError("security-state action is not allowlisted (ADR-0021)")
    session.rollback()
    try:
        action(session)
        session.commit()
    except BaseException:
        _rollback_quietly(session)
        raise
    raise error


@contextmanager
def background_session(engine: Engine) -> Iterator[Session]:
    """ADR-0020 rule 11: a background task's own Session, never the request's."""
    with Session(engine, expire_on_commit=False) as session:
        yield session


def get_background_sessions(request: Request) -> Callable[[], AbstractContextManager[Session]]:
    """Dependency: how a background task scheduled by this request opens its own Session."""
    return functools.partial(background_session, request.app.state.engine)
