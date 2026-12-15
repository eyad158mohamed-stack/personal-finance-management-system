from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, text

from app.main import create_app
from tests.commit.concurrency.harness import World, build_world
from tests.support import make_settings


@pytest.fixture
def world(database_url: str, db_engine: Engine) -> Iterator[World]:
    """Committed data, removed afterwards with every rate-limit counter the test created
    (sign-in, reset and per-IP counters would otherwise leak into later tests)."""
    counters = "SELECT scope, key_version, subject, window_start FROM rate_limit_counters"
    with db_engine.connect() as connection:
        before = set(connection.execute(text(counters)).all())
    app = create_app(make_settings(database_url))
    built = build_world(app)
    try:
        yield built
    finally:
        with db_engine.begin() as connection:
            connection.execute(text("DELETE FROM users WHERE id = :u"), {"u": built.user_id})
            for row in set(connection.execute(text(counters)).all()) - before:
                connection.execute(
                    text(
                        "DELETE FROM rate_limit_counters WHERE scope = :s AND key_version = :k "
                        "AND subject = :j AND window_start = :w"
                    ),
                    {"s": row[0], "k": row[1], "j": row[2], "w": row[3]},
                )
        app.state.engine.dispose()
