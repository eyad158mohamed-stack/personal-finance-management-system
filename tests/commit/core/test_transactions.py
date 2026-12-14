"""Transaction ownership against real PostgreSQL (ADR-0020, ADR-0021, D6 §4.4 to §4.6, D8 §3.2).

Each test commits for real into its own scratch table, dropped afterwards. T-ERR-1 and T-ERR-2.
"""

import threading
from collections.abc import Iterator
from typing import Annotated, Any

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.core import db, errors
from app.core.db import (
    SecurityStateAction,
    TransactionUsageError,
    allowlisted_security_state,
    assert_no_transaction,
    background_session,
    end_read_transaction,
    get_session,
    persist_security_state_then_raise,
    transaction,
)
from app.core.errors import AuthenticationFailed, Conflict
from app.main import create_app
from tests.conftest import CapturedLogs
from tests.support import count_rows, make_settings, wait_until

pytestmark = pytest.mark.commit

SessionDep = Annotated[Session, Depends(get_session)]

ROW_VALUE = "row_value_s3cret"


def insert_row(session: Session, table: str, row_id: int, label: str = "a") -> None:
    session.execute(
        text(f"INSERT INTO {table} (id, label) VALUES (:id, :label)"),  # noqa: S608
        {"id": row_id, "label": label},
    )


def scratch_app(database_url: str, table: str, calls: list[str]) -> FastAPI:
    """An app with routes that write to `table` the way a use case will (ADR-0020 rule 4)."""
    router = APIRouter(prefix="/w")

    @router.post("/flush-only/{row_id}")
    def flush_only(row_id: int, session: SessionDep) -> None:
        insert_row(session, table, row_id)  # never committed: get_session never commits

    @router.post("/commit/{row_id}/{label}")
    def commit(row_id: int, label: str, session: SessionDep) -> None:
        with transaction(session):
            insert_row(session, table, row_id, label)

    @router.post("/two-then-fail")
    def two_then_fail(session: SessionDep) -> None:
        with transaction(session):
            insert_row(session, table, 1, "a")
            insert_row(session, table, 2, "a")  # unique label: the first row must vanish too

    @router.post("/bad-cast")
    def bad_cast(session: SessionDep) -> None:
        # A name, not the literal: the logged stack shows this source line.
        session.execute(text("SELECT CAST(:v AS integer)"), {"v": ROW_VALUE})

    @router.post("/lock-order")
    def lock_order(session: SessionDep) -> None:
        calls.append("lock-order")
        with transaction(session):
            session.execute(text(f"UPDATE {table} SET label = 'x1' WHERE id = 1"))  # noqa: S608
            session.execute(text(f"UPDATE {table} SET label = 'x2' WHERE id = 2"))  # noqa: S608

    app = create_app(make_settings(database_url))
    app.include_router(router)
    return app


@pytest.fixture
def calls() -> list[str]:
    return []


@pytest.fixture
def client(database_url: str, scratch_table: str, calls: list[str]) -> Iterator[TestClient]:
    app = scratch_app(database_url, scratch_table, calls)
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def registry(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(errors, "_CONSTRAINT_ERRORS", {})


def test_flush_without_the_helper_is_rolled_back(
    client: TestClient, db_engine: Engine, scratch_table: str
) -> None:
    assert client.post("/w/flush-only/1").status_code == 200

    assert count_rows(db_engine, scratch_table) == 0


def test_helper_commits_once(client: TestClient, db_engine: Engine, scratch_table: str) -> None:
    assert client.post("/w/commit/1/a").status_code == 200

    assert count_rows(db_engine, scratch_table) == 1


def test_t_err_1_mapped_constraint_violation_rolls_back_and_maps(
    client: TestClient, db_engine: Engine, scratch_table: str, registry: None
) -> None:
    errors.register_constraint_error(
        f"uq_{scratch_table}_label", lambda: Conflict(code="account_name_taken", detail="Taken.")
    )

    response = client.post("/w/two-then-fail")

    assert response.status_code == 409
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["code"] == "account_name_taken"
    assert count_rows(db_engine, scratch_table) == 0  # no partial write


def test_unmapped_constraint_is_500_and_an_invariant_breach(
    client: TestClient,
    db_engine: Engine,
    scratch_table: str,
    registry: None,
    captured_logs: CapturedLogs,
) -> None:
    assert client.post("/w/commit/1/a").status_code == 200

    response = client.post("/w/commit/1/b")  # primary key, not registered

    assert response.status_code == 500
    assert response.json()["code"] == "internal_error"
    assert scratch_table not in response.text  # no constraint or table names leak
    assert "duplicate" not in response.text.lower()
    [breach] = captured_logs.events("invariant.breach")
    assert breach["level"] == "ERROR"
    assert breach["sqlstate"] == "23505"
    assert breach["constraint"] == f"{scratch_table}_pkey"
    assert breach["request_id"] == response.headers["x-request-id"]
    assert count_rows(db_engine, scratch_table) == 1


def test_other_database_errors_are_500_and_log_no_values(
    client: TestClient, captured_logs: CapturedLogs
) -> None:
    response = client.post("/w/bad-cast")

    assert response.status_code == 500
    assert response.json()["code"] == "internal_error"
    [logged] = captured_logs.events("unhandled_exception")
    assert logged["exc_type"] == "DataError"
    assert logged["sqlstate"] == "22P02"
    assert logged["route"] == "/w/bad-cast"
    assert "bad_cast" in logged["stack"]
    assert ROW_VALUE not in captured_logs.text()
    assert ROW_VALUE not in response.text


def test_t_err_2_deadlock_is_409_without_retry(
    client: TestClient,
    db_engine: Engine,
    scratch_table: str,
    calls: list[str],
    captured_logs: CapturedLogs,
) -> None:
    """The holder takes row 2, the request takes row 1 and waits for row 2, then the holder
    asks for row 1. The holder's long deadlock_timeout makes the request side the one
    PostgreSQL aborts with 40P01."""
    with db_engine.begin() as setup:
        setup.execute(text(f"INSERT INTO {scratch_table} VALUES (1, 'a'), (2, 'b')"))  # noqa: S608

    responses: list[Any] = []
    with db_engine.connect() as holder:
        holder.execute(text("SET deadlock_timeout = '30s'"))
        holder.execute(text(f"UPDATE {scratch_table} SET label = 'h2' WHERE id = 2"))  # noqa: S608
        holder_pid = holder.execute(text("SELECT pg_backend_pid()")).scalar_one()
        request = threading.Thread(target=lambda: responses.append(client.post("/w/lock-order")))
        request.start()

        def request_waits_on_holder() -> bool:
            with db_engine.connect() as probe:
                waiting = probe.execute(
                    text(
                        "SELECT count(*) FROM pg_stat_activity "
                        "WHERE CAST(:holder AS integer) = ANY(pg_blocking_pids(pid))"
                    ),
                    {"holder": holder_pid},
                ).scalar_one()
            return bool(waiting)

        wait_until(request_waits_on_holder)
        holder.execute(text(f"UPDATE {scratch_table} SET label = 'h1' WHERE id = 1"))  # noqa: S608
        holder.rollback()
        request.join(timeout=30)

    [response] = responses
    assert response.status_code == 409
    assert response.json()["code"] == "concurrent_modification"
    assert calls == ["lock-order"]  # D6 §4.6: no automatic retry
    [conflict] = captured_logs.events("db.conflict")
    assert conflict["level"] == "WARNING"
    assert conflict["sqlstate"] == "40P01"
    assert conflict["route"] == "/w/lock-order"


# Helper semantics on a real Session (ADR-0020 rules 4, 9 and 11; ADR-0021).


@pytest.fixture
def session(db_engine: Engine) -> Iterator[Session]:
    with Session(db_engine, expire_on_commit=False) as test_session:
        yield test_session


def test_exception_inside_rolls_back_and_propagates_unchanged(
    session: Session, db_engine: Engine, scratch_table: str
) -> None:
    error = ValueError("use-case failure")
    with pytest.raises(ValueError) as raised, transaction(session):
        insert_row(session, scratch_table, 1)
        raise error

    assert raised.value is error
    assert not session.in_transaction()
    assert count_rows(db_engine, scratch_table) == 0


def test_rollback_failure_keeps_the_original_error_and_logs_no_message(
    session: Session, captured_logs: CapturedLogs, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken_rollback() -> None:
        raise OSError(ROW_VALUE)  # as if the connection died mid-rollback

    error = ValueError("use-case failure")
    with pytest.raises(ValueError) as raised, transaction(session):
        session.execute(text("SELECT 1"))
        monkeypatch.setattr(session, "rollback", broken_rollback)
        raise error

    assert raised.value is error  # the rollback failure does not replace it
    [logged] = captured_logs.events("db.rollback_failed")
    assert logged["level"] == "WARNING"
    assert logged["exc_type"] == "OSError"
    assert "broken_rollback" in logged["stack"]
    assert ROW_VALUE not in captured_logs.text()


def test_nesting_is_refused(session: Session) -> None:
    with transaction(session), pytest.raises(TransactionUsageError), transaction(session):
        pass


def test_helper_is_reusable_after_success_and_failure(
    session: Session, db_engine: Engine, scratch_table: str
) -> None:
    with pytest.raises(RuntimeError), transaction(session):
        raise RuntimeError
    with transaction(session):
        insert_row(session, scratch_table, 1)
    with transaction(session):
        insert_row(session, scratch_table, 2, "b")

    assert count_rows(db_engine, scratch_table) == 2


def test_helper_joins_an_autobegun_read_and_never_uses_savepoints(
    session: Session, db_engine: Engine, scratch_table: str
) -> None:
    session.execute(text("SELECT 1"))  # autobegins, as a validation read would
    with transaction(session):
        assert session.get_nested_transaction() is None
        insert_row(session, scratch_table, 1)

    assert count_rows(db_engine, scratch_table) == 1


def test_failed_commit_rolls_back_and_re_raises(
    session: Session, db_engine: Engine, scratch_table: str
) -> None:
    """A deferred constraint fails only at COMMIT; the helper must roll back and re-raise."""
    with db_engine.begin() as setup:
        setup.execute(text(f"ALTER TABLE {scratch_table} DROP CONSTRAINT uq_{scratch_table}_label"))
        setup.execute(
            text(
                f"ALTER TABLE {scratch_table} ADD CONSTRAINT uq_{scratch_table}_label "
                "UNIQUE (label) DEFERRABLE INITIALLY DEFERRED"
            )
        )

    with pytest.raises(IntegrityError) as raised, transaction(session):
        insert_row(session, scratch_table, 1, "same")
        insert_row(session, scratch_table, 2, "same")  # accepted until COMMIT

    assert raised.value.orig is not None
    assert raised.value.orig.sqlstate == "23505"  # type: ignore[attr-defined]
    assert not session.in_transaction()
    assert count_rows(db_engine, scratch_table) == 0


def test_end_read_transaction_releases_the_connection(session: Session) -> None:
    session.execute(text("SELECT 1"))
    assert session.in_transaction()

    end_read_transaction(session)

    assert not session.in_transaction()
    assert_no_transaction(session)


def test_end_read_transaction_is_refused_inside_the_helper(session: Session) -> None:
    with transaction(session), pytest.raises(TransactionUsageError):
        end_read_transaction(session)


def test_assert_no_transaction_detects_an_open_one(session: Session) -> None:
    session.execute(text("SELECT 1"))

    with pytest.raises(TransactionUsageError):
        assert_no_transaction(session)


@pytest.fixture
def empty_allowlist(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(db, "_ALLOWLISTED_ACTIONS", set())


def test_security_state_is_committed_alone_then_the_error_raised(
    session: Session, db_engine: Engine, scratch_table: str, empty_allowlist: None
) -> None:
    @allowlisted_security_state
    def record_failure(s: Session) -> None:
        insert_row(s, scratch_table, 99, "failed-sign-in")

    insert_row(session, scratch_table, 1, "pending-work")  # must not survive
    error = AuthenticationFailed()

    with pytest.raises(AuthenticationFailed) as raised:
        persist_security_state_then_raise(session, record_failure, error)

    assert raised.value is error
    with db_engine.connect() as check:
        labels = check.execute(text(f"SELECT label FROM {scratch_table}")).scalars().all()  # noqa: S608
    assert labels == ["failed-sign-in"]


def test_security_state_failure_propagates_and_records_nothing(
    session: Session, db_engine: Engine, scratch_table: str, empty_allowlist: None
) -> None:
    @allowlisted_security_state
    def broken(s: Session) -> None:
        insert_row(s, scratch_table, 1)
        s.execute(text("SELECT 1/0"))

    # A database error, not AuthenticationFailed: the handler turns it into a generic 500.
    with pytest.raises(DBAPIError):
        persist_security_state_then_raise(session, broken, AuthenticationFailed())

    assert count_rows(db_engine, scratch_table) == 0


def test_security_state_refuses_an_action_not_allowlisted(
    session: Session, empty_allowlist: None
) -> None:
    def not_listed(s: Session) -> None:
        pass

    action: SecurityStateAction = not_listed
    with pytest.raises(TransactionUsageError):
        persist_security_state_then_raise(session, action, AuthenticationFailed())


def test_background_session_is_separate_from_the_request_session(
    db_engine: Engine, scratch_table: str, session: Session
) -> None:
    insert_row(session, scratch_table, 1)  # uncommitted request work
    with background_session(db_engine) as background:
        assert background is not session
        with transaction(background):
            insert_row(background, scratch_table, 2, "b")
    session.rollback()

    assert count_rows(db_engine, scratch_table) == 1
