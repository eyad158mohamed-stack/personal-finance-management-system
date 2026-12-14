"""Domain errors, Problem Details bodies and the constraint registry (ADR-0009, D5 §3)."""

import pytest

from app.core import errors
from app.core.errors import (
    AggregateOutOfRange,
    AuthenticationFailed,
    BusinessRuleViolation,
    Conflict,
    NotFound,
    RateLimited,
    constraint_error_for,
    problem_body,
    register_constraint_error,
    title_for,
    validation_entries,
)

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (NotFound(), 404, "not_found"),
        (Conflict(), 409, "concurrent_modification"),
        (BusinessRuleViolation(code="account_name_taken"), 422, "account_name_taken"),
        (AggregateOutOfRange(), 422, "aggregate_out_of_range"),
        (AuthenticationFailed(), 401, "authentication_failed"),
        (RateLimited(retry_after=30), 429, "rate_limited"),
    ],
)
def test_each_error_carries_its_status_and_code(
    error: errors.DomainError, status: int, code: str
) -> None:
    assert (error.status, error.code) == (status, code)
    assert error.detail


def test_business_rule_violation_needs_a_code() -> None:
    with pytest.raises(TypeError):
        BusinessRuleViolation()


def test_rate_limited_sets_retry_after_and_only_it_does() -> None:
    assert RateLimited(retry_after=12).headers() == {"Retry-After": "12"}
    assert NotFound().headers() is None
    with pytest.raises(ValueError):
        RateLimited(retry_after=0)


def test_problem_body_has_exactly_the_d5_members() -> None:
    assert problem_body(404, "not_found", "Gone.") == {
        "type": "about:blank",
        "title": "Not Found",
        "status": 404,
        "detail": "Gone.",
        "code": "not_found",
    }
    assert set(problem_body(422, "validation_error", "x", errors=[])) == {
        "type",
        "title",
        "status",
        "detail",
        "code",
        "errors",
    }


@pytest.mark.parametrize(
    ("status", "title"),
    [
        (413, "Content Too Large"),
        (422, "Unprocessable Content"),
        (415, "Unsupported Media Type"),
        (500, "Internal Server Error"),
    ],
)
def test_titles_are_rfc_9110_reason_phrases(status: int, title: str) -> None:
    assert title_for(status) == title


def test_validation_entries_map_location_and_dotted_field_without_input() -> None:
    raw = [
        {
            "type": "missing",
            "loc": ("body", "items", 0, "amount"),
            "msg": "Field required",
            "input": "s3cret",
        },
        {"type": "int_parsing", "loc": ("query", "page"), "msg": "Input should be a valid integer"},
        {
            "type": "uuid_parsing",
            "loc": ("path", "account_id"),
            "msg": "Input should be a valid UUID",
        },
        {"type": "json_invalid", "loc": ("body", 17), "msg": "JSON decode error"},
    ]

    entries = validation_entries(raw)

    assert entries == [
        {
            "location": "body",
            "field": "items.0.amount",
            "code": "missing",
            "message": "Field required",
        },
        {
            "location": "query",
            "field": "page",
            "code": "int_parsing",
            "message": "Input should be a valid integer",
        },
        {
            "location": "path",
            "field": "account_id",
            "code": "uuid_parsing",
            "message": "Input should be a valid UUID",
        },
        {"location": "body", "field": "", "code": "json_invalid", "message": "JSON decode error"},
    ]
    assert "s3cret" not in str(entries)


def test_constraint_registry_maps_and_refuses_duplicates(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(errors, "_CONSTRAINT_ERRORS", {})

    register_constraint_error(
        "uq_accounts_user_id_name", lambda: Conflict(code="account_name_taken")
    )

    mapped = constraint_error_for("uq_accounts_user_id_name")
    assert mapped is not None and mapped.code == "account_name_taken"
    assert constraint_error_for("uq_unknown") is None
    assert constraint_error_for(None) is None
    with pytest.raises(ValueError):
        register_constraint_error("uq_accounts_user_id_name", Conflict)
