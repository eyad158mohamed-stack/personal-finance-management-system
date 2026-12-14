"""Request IDs on every response and in every log line; the access event (D6 §6, §7, §10;
NFR-OBS-01 to 03)."""

import json
import uuid
from collections.abc import MutableMapping
from typing import Any

import anyio
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.request_id import current_request_id
from tests.api.core.conftest import build_app
from tests.conftest import CapturedLogs

pytestmark = pytest.mark.api


@pytest.mark.parametrize(
    ("method", "path", "kwargs", "status"),
    [
        ("GET", "/t/ok", {}, 200),
        ("GET", "/missing", {}, 404),
        ("DELETE", "/t/ok", {}, 405),
        ("GET", "/t/ok?unknown=1", {}, 422),
        (
            "POST",
            "/t/items",
            {"content": b"x" * 5000, "headers": {"content-type": "application/json"}},
            413,
        ),
        ("POST", "/t/items", {"content": b"x", "headers": {"content-type": "text/plain"}}, 415),
        ("GET", "/t/boom", {}, 500),
        ("GET", "/t/domain/rate", {}, 429),
    ],
)
def test_every_response_carries_a_request_id(
    client: TestClient, method: str, path: str, kwargs: dict[str, Any], status: int
) -> None:
    response = client.request(method, path, **kwargs)

    assert response.status_code == status
    assert uuid.UUID(response.headers["x-request-id"]).version == 4


def test_valid_incoming_id_is_echoed(client: TestClient) -> None:
    assert (
        client.get("/t/ok", headers={"X-Request-ID": "edge-7f3a.1"}).headers["x-request-id"]
        == "edge-7f3a.1"
    )


def test_invalid_incoming_id_is_replaced_and_never_logged(
    client: TestClient, captured_logs: CapturedLogs
) -> None:
    forged = 'x" level=ERROR forged'
    response = client.get("/t/ok", headers={"X-Request-ID": forged})

    assert uuid.UUID(response.headers["x-request-id"]).version == 4
    assert forged not in captured_logs.text()


def test_log_lines_of_a_request_share_its_id_sync_and_async(
    client: TestClient, captured_logs: CapturedLogs
) -> None:
    sync_id = client.get("/t/ok").headers["x-request-id"]
    async_id = client.get("/t/async-ok").headers["x-request-id"]

    # A sync endpoint runs in the thread pool, which copies the context.
    assert [e["request_id"] for e in captured_logs.events("probe.sync")] == [sync_id]
    assert [e["request_id"] for e in captured_logs.events("probe.async")] == [async_id]
    access_ids = [e["request_id"] for e in captured_logs.events("http.request")]
    assert access_ids == [sync_id, async_id]
    assert current_request_id() is None  # nothing leaks out of the request


def test_concurrent_requests_keep_separate_ids(app: FastAPI, captured_logs: CapturedLogs) -> None:
    """Many requests interleaved on one event loop: each log line keeps its own request's ID."""

    async def one_request(request_id: str, results: dict[str, str]) -> None:
        sent: list[MutableMapping[str, Any]] = []
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/t/ok",
            "raw_path": b"/t/ok",
            "query_string": b"",
            "root_path": "",
            "headers": [(b"host", b"test"), (b"x-request-id", request_id.encode())],
            "client": ("127.0.0.1", 5000),
            "server": ("test", 80),
        }

        async def receive() -> dict[str, Any]:
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message: MutableMapping[str, Any]) -> None:
            sent.append(message)

        await app(scope, receive, send)
        start = next(m for m in sent if m["type"] == "http.response.start")
        results[request_id] = dict(start["headers"])[b"x-request-id"].decode()

    async def run_all() -> dict[str, str]:
        results: dict[str, str] = {}
        async with anyio.create_task_group() as group:
            for n in range(20):
                group.start_soon(one_request, f"concurrent-{n}", results)
        return results

    results = anyio.run(run_all)

    assert results == {f"concurrent-{n}": f"concurrent-{n}" for n in range(20)}
    probe_ids = sorted(e["request_id"] for e in captured_logs.events("probe.sync"))
    assert probe_ids == sorted(f"concurrent-{n}" for n in range(20))


# Access event.


def test_access_event_has_the_route_template_and_no_request_data(
    client: TestClient, captured_logs: CapturedLogs
) -> None:
    item = "0f8a3c2e-1b4d-4c6e-9a1b-2c3d4e5f6a7b"
    response = client.get(
        f"/t/items/{item}?page=3",
        headers={"Authorization": "Bearer tok_s3cret", "Cookie": "sid=cookie_s3cret"},
    )
    client.post(
        "/t/items",
        json={"name": "body_s3cret", "amount": 1},
        headers={"Authorization": "Bearer tok_s3cret"},
    )

    first, second = captured_logs.events("http.request")
    assert first["method"] == "GET"
    assert first["route"] == "/t/items/{item_id}"
    assert first["status"] == 200
    assert isinstance(first["duration_ms"], float)
    assert first["request_id"] == response.headers["x-request-id"]
    assert first["level"] == "INFO"
    assert second["route"] == "/t/items"
    everything = captured_logs.text()
    for leaked in (item, "page=3", "tok_s3cret", "cookie_s3cret", "body_s3cret", "Bearer"):
        assert leaked not in everything


def test_unmatched_path_logs_no_route(client: TestClient, captured_logs: CapturedLogs) -> None:
    client.get("/secret-path/abc123")

    [entry] = captured_logs.events("http.request")
    assert entry["route"] is None
    assert entry["status"] == 404
    assert "secret-path" not in captured_logs.text()


def test_rejections_are_logged_with_their_status(
    client: TestClient, captured_logs: CapturedLogs
) -> None:
    client.post("/t/items", content=b"x" * 5000, headers={"content-type": "application/json"})
    client.get("/t/boom")

    assert [e["status"] for e in captured_logs.events("http.request")] == [413, 500]


def test_health_success_is_quiet_at_info(captured_logs: CapturedLogs) -> None:
    with TestClient(build_app()) as client:
        assert client.get("/health/live").status_code == 200

    assert captured_logs.events("http.request") == []


def test_health_success_is_visible_at_debug(captured_logs: CapturedLogs) -> None:
    with TestClient(build_app(log_level="DEBUG")) as client:
        client.get("/health/live")

    [entry] = captured_logs.events("http.request")
    assert entry["level"] == "DEBUG"


def test_health_failure_is_logged(captured_logs: CapturedLogs) -> None:
    with TestClient(build_app()) as client:
        response = client.get("/health/ready")

    assert response.status_code == 503
    [failure] = captured_logs.events("health.db_unavailable")
    assert failure["request_id"] == response.headers["x-request-id"]
    assert captured_logs.events("http.request")[0]["status"] == 503


def test_every_captured_line_is_one_json_object(
    client: TestClient, captured_logs: CapturedLogs
) -> None:
    client.get("/t/ok")
    client.get("/t/boom")

    for entry in captured_logs:
        assert json.loads(json.dumps(entry)) == entry
        assert {"timestamp", "level", "event", "logger", "request_id"} <= set(entry)
