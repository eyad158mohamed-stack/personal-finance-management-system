from collections.abc import Iterator

import pytest

from tests.conftest import CapturedLogs


@pytest.fixture(autouse=True)
def no_deadlock_or_server_error(captured_logs: CapturedLogs) -> Iterator[None]:
    """A deadlock or serialisation failure is logged as `db.conflict` before it becomes a 409
    (DR-03); every race here must finish without one, and without an unhandled error."""
    yield
    bad = [e for e in captured_logs if e["event"] in {"db.conflict", "unhandled_exception"}]
    assert not bad, bad
