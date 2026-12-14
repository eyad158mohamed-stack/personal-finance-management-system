"""Request ID rule (D6 §6, NFR-OBS-01)."""

import uuid

import pytest

from app.core.request_id import (
    bind_request_id,
    current_request_id,
    reset_request_id,
    resolve_request_id,
)

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("value", ["abc", "A-Z_a.z-0.9", "x" * 64, "0f8a3c2e-1b4d"])
def test_valid_incoming_id_is_kept(value: str) -> None:
    assert resolve_request_id([value.encode()]) == value


@pytest.mark.parametrize(
    "value",
    [
        b"",
        b"x" * 65,
        b"has space",
        b"line\r\nX-Injected: 1",
        b"new\nline",
        b'quote"d',
        b"semi;colon",
        "café".encode(),
        b"tab\t",
    ],
)
def test_invalid_incoming_id_is_replaced_by_a_uuid4(value: bytes) -> None:
    resolved = resolve_request_id([value])

    assert uuid.UUID(resolved).version == 4
    assert resolved != value.decode("latin-1")


def test_missing_id_is_generated() -> None:
    assert uuid.UUID(resolve_request_id([])).version == 4


def test_two_incoming_ids_are_ambiguous_and_replaced() -> None:
    resolved = resolve_request_id([b"first", b"second"])

    assert resolved not in ("first", "second")
    assert uuid.UUID(resolved).version == 4


def test_generated_ids_are_unique() -> None:
    assert len({resolve_request_id([]) for _ in range(100)}) == 100


def test_context_is_reset_after_use() -> None:
    assert current_request_id() is None
    token = bind_request_id("req-1")
    assert current_request_id() == "req-1"
    reset_request_id(token)
    assert current_request_id() is None
