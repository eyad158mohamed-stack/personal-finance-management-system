"""Fixtures for the schema tests (helpers live in support.py)."""

import pytest
from sqlalchemy import Connection

from tests.db.schema.support import Graph, build_graph


@pytest.fixture
def graph(db_connection: Connection) -> Graph:
    return build_graph(db_connection)
