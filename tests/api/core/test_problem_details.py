"""Every error is RFC 9457 Problem Details (ADR-0009, D5 §3, §4.1; T-API-2 shape)."""

from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from tests.api.core.conftest import SECRET_IN_MESSAGE
from tests.conftest import CapturedLogs

pytestmark = pytest.mark.api

D5_MEMBERS = {"type", "title", "status", "detail", "code"}


def assert_problem(response: httpx2.Response, status: int, code: str) -> dict[str, Any]:
    """T-API-2: media type, members, `type`, `title`, and the request ID header."""
    assert response.status_code == status
    assert response.headers["content-type"] == "application/problem+json"
    assert response.headers["x-request-id"]
    body: dict[str, Any] = response.json()
    assert set(body) in (D5_MEMBERS, D5_MEMBERS | {"errors"})
    assert body["type"] == "about:blank"
    assert body["status"] == status
    assert body["code"] == code
    assert isinstance(body["title"], str) and body["title"]
    assert isinstance(body["detail"], str) and body["detail"]
    return body


def test_unknown_route_is_404_not_found(client: TestClient) -> None:
    body = assert_problem(client.get("/no/such/route"), 404, "not_found")

    assert body["title"] == "Not Found"


def test_wrong_method_is_405_with_allow(client: TestClient) -> None:
    response = client.delete("/t/ok")

    assert_problem(response, 405, "method_not_allowed")
    assert response.headers["allow"] == "GET"


def test_body_validation_lists_each_field(client: TestClient) -> None:
    response = client.post("/t/items", json={"amount": "not-a-number-s3cret", "extra": 1})

    body = assert_problem(response, 422, "validation_error")
    assert body["title"] == "Unprocessable Content"
    entries = {(e["location"], e["field"], e["code"]) for e in body["errors"]}
    assert entries == {
        ("body", "name", "missing"),
        ("body", "amount", "int_parsing"),
        ("body", "extra", "extra_forbidden"),
    }
    assert "not-a-number-s3cret" not in response.text  # input values are never echoed


def test_path_and_query_validation_name_their_location(client: TestClient) -> None:
    path = assert_problem(client.get("/t/items/not-a-uuid"), 422, "validation_error")
    query = assert_problem(
        client.get("/t/items/0f8a3c2e-1b4d-4c6e-9a1b-2c3d4e5f6a7b?page=x"), 422, "validation_error"
    )

    assert [(e["location"], e["field"]) for e in path["errors"]] == [("path", "item_id")]
    assert [(e["location"], e["field"]) for e in query["errors"]] == [("query", "page")]


def test_malformed_json_is_422(client: TestClient) -> None:
    response = client.post(
        "/t/items", content=b'{"name": "x",', headers={"content-type": "application/json"}
    )

    body = assert_problem(response, 422, "validation_error")
    assert body["errors"][0]["code"] == "json_invalid"
    assert body["errors"][0]["field"] == ""


def test_invalid_utf8_body_is_422_not_400(client: TestClient) -> None:
    response = client.post(
        "/t/items", content=b'{"name": "\xff\xfe"}', headers={"content-type": "application/json"}
    )

    body = assert_problem(response, 422, "validation_error")
    assert body["errors"] == [
        {
            "location": "body",
            "field": "",
            "code": "json_invalid",
            "message": "The body is not valid JSON.",
        }
    ]


@pytest.mark.parametrize(
    ("kind", "status", "code"),
    [
        ("not_found", 404, "not_found"),
        ("conflict", 409, "concurrent_modification"),
        ("rule", 422, "account_name_taken"),
        ("aggregate", 422, "aggregate_out_of_range"),
        ("auth", 401, "authentication_failed"),
        ("rate", 429, "rate_limited"),
    ],
)
def test_domain_errors_map_to_their_status_and_code(
    client: TestClient, kind: str, status: int, code: str
) -> None:
    response = client.get(f"/t/domain/{kind}")

    body = assert_problem(response, status, code)
    assert "errors" not in body
    # D5 §4.1: Retry-After only on 429.
    assert ("retry-after" in response.headers) is (status == 429)
    if status == 429:
        assert response.headers["retry-after"] == "17"


def test_unexpected_error_is_a_generic_500_logged_with_the_request_id(
    client: TestClient, captured_logs: CapturedLogs
) -> None:
    response = client.get("/t/boom", headers={"X-Request-ID": "trace-500"})

    body = assert_problem(response, 500, "internal_error")
    assert body["detail"] == "An unexpected error occurred."
    assert SECRET_IN_MESSAGE not in response.text
    assert "Traceback" not in response.text
    [logged] = captured_logs.events("unhandled_exception")
    assert logged["level"] == "ERROR"
    assert logged["request_id"] == "trace-500" == response.headers["x-request-id"]
    assert logged["exc_type"] == "RuntimeError"
    assert "Traceback" in logged["stack"]
    assert "in boom" in logged["stack"]  # frames are kept
    assert SECRET_IN_MESSAGE not in captured_logs.text()  # the message is not


def test_nested_exception_logs_every_type_and_no_message(
    client: TestClient, captured_logs: CapturedLogs
) -> None:
    response = client.get("/t/boom-nested")

    assert_problem(response, 500, "internal_error")
    [logged] = captured_logs.events("unhandled_exception")
    assert logged["exc_type"] == "ValueError"
    assert "KeyError" in logged["stack"] and "ValueError" in logged["stack"]
    assert SECRET_IN_MESSAGE not in captured_logs.text()
    assert SECRET_IN_MESSAGE not in response.text


def test_unmapped_http_exception_is_a_500(client: TestClient, captured_logs: CapturedLogs) -> None:
    assert_problem(client.get("/t/unmapped-http"), 500, "internal_error")

    [logged] = captured_logs.events("http.unmapped_exception")
    assert logged["status"] == 418
