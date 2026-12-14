"""T-DEP-4 and T-DEL-2 in a disposable database, so the shared test schema is never touched.

The migration history must build the schema from empty, agree with the models (the same
comparison as `alembic check`), and downgrade cleanly for development use (D7 §5).
"""

import uuid
from collections.abc import Iterator

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, create_engine, make_url, text

from alembic import command
from app.core.db import Base
from tests.db.schema.support import build_graph
from tests.support import alembic_config, migrate

pytestmark = pytest.mark.db

NO_ACTION_KEYS = (
    ("budgets", "fk_budgets_category_id_category_type_categories"),
    ("transfers", "fk_transfers_from_account_id_user_id_currency_accounts"),
    ("transfers", "fk_transfers_to_account_id_user_id_currency_accounts"),
    ("ledger_entries", "fk_ledger_entries_account_id_user_id_currency_accounts"),
    ("ledger_entries", "fk_ledger_entries_category_id_kind_categories"),
)


@pytest.fixture
def empty_database(database_url: str) -> Iterator[Engine]:
    name = f"pfms_mig_{uuid.uuid4().hex[:12]}"
    admin = create_engine(database_url, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{name}"'))
        engine = create_engine(make_url(database_url).set(database=name))
        try:
            yield engine
        finally:
            engine.dispose()
            with admin.connect() as connection:
                connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
    finally:
        admin.dispose()


def _tables(engine: Engine) -> set[str]:
    with engine.connect() as connection:
        return set(
            connection.execute(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            ).scalars()
        )


def test_upgrade_from_empty_matches_the_models(empty_database: Engine) -> None:
    migrate(empty_database)
    with empty_database.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), Base.metadata) == []
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == (
            "0002"
        )
    assert _tables(empty_database) == set(Base.metadata.tables) | {"alembic_version"}


def test_downgrade_to_base_and_upgrade_again(empty_database: Engine) -> None:
    migrate(empty_database)
    with empty_database.begin() as connection:
        command.downgrade(alembic_config(connection), "0001")
        assert connection.execute(text("SELECT count(*) FROM categories")).scalar_one() == 0
        command.downgrade(alembic_config(connection), "base")
    assert _tables(empty_database) == {"alembic_version"}
    migrate(empty_database)
    with empty_database.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM categories")).scalar_one() == 10


def test_t_del_2_user_deletion_with_restrict_keys(empty_database: Engine) -> None:
    """D3 §7.2 T-DEL-2, as a characterisation of PostgreSQL 16.

    D3 expects RESTRICT keys to be able to break user deletion. On PostgreSQL 16 they do not
    for this data: the cascaded deletes' RI checks run after every cascade of the statement,
    so the user deletion still succeeds (finding F-5 in docs/implementation/task-05-schema.md).
    The keys stay NO ACTION as D3 decides; a change to RESTRICT is caught by
    test_schema_guard.py::test_foreign_keys_match_d3_exactly, which pins every ON DELETE action.
    If this test starts failing, PostgreSQL's behaviour has changed and D3's reasoning applies.
    """
    migrate(empty_database)
    with empty_database.begin() as connection:
        for table, name in NO_ACTION_KEYS:
            definition = connection.execute(
                text("SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = :n"),
                {"n": name},
            ).scalar_one()
            # Names and definitions come from the catalogue and the constant above.
            connection.execute(text(f"ALTER TABLE {table} DROP CONSTRAINT {name}"))
            connection.execute(
                text(f"ALTER TABLE {table} ADD CONSTRAINT {name} {definition} ON DELETE RESTRICT")
            )
        user_id = build_graph(connection).user_id
    with empty_database.begin() as connection:
        connection.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
        remaining = connection.execute(
            text("SELECT count(*) FROM ledger_entries WHERE user_id = :u"), {"u": user_id}
        ).scalar_one()
    assert remaining == 0
