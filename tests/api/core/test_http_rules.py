"""D6 §6 HTTP rules: T-HDR-1 (headers, CORS, 413), 415 (D5 G-3), unknown query parameters
(D5 G-9) and trusted proxy headers (D6 §3.6)."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from tests.api.core.conftest import build_app

pytestmark = pytest.mark.api

ORIGIN = "https://app.example.com"

SECURITY_HEADERS = {
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "x-frame-options": "DENY",
}
CSP = "default-src 'none'; frame-ancestors 'none'"


# Security headers.


@pytest.mark.parametrize(
    ("method", "path", "status"),
    [("GET", "/t/ok", 200), ("GET", "/missing", 404), ("GET", "/t/boom", 500)],
)
def test_t_hdr_1_security_headers_on_every_response(
    client: TestClient, method: str, path: str, status: int
) -> None:
    response = client.request(method, path)

    assert response.status_code == status
    for name, value in SECURITY_HEADERS.items():
        assert response.headers[name] == value
    assert response.headers["content-security-policy"] == CSP
    assert "strict-transport-security" not in response.headers  # not production


def test_t_hdr_1_security_headers_on_413(client: TestClient) -> None:
    response = client.post(
        "/t/items", content=b"x" * 5000, headers={"content-type": "application/json"}
    )

    assert response.status_code == 413
    for name, value in SECURITY_HEADERS.items():
        assert response.headers[name] == value


def test_hsts_only_in_production() -> None:
    with TestClient(build_app(environment="production")) as production:
        response = production.get("/t/ok")

    assert response.headers["strict-transport-security"] == "max-age=31536000"


def test_docs_load_without_csp_and_the_schema_keeps_it(client: TestClient) -> None:
    docs = client.get("/docs")
    redoc = client.get("/redoc")
    schema = client.get("/openapi.json")

    assert docs.status_code == redoc.status_code == schema.status_code == 200
    assert "content-security-policy" not in docs.headers
    assert "content-security-policy" not in redoc.headers
    assert docs.headers["x-content-type-options"] == "nosniff"
    assert schema.headers["content-security-policy"] == CSP


def test_no_store_is_set_by_the_dependency_on_success_and_error(client: TestClient) -> None:
    assert client.get("/t/no-store").headers["cache-control"] == "no-store"
    error = client.get("/t/no-store-error")
    assert error.status_code == 404
    assert error.headers["cache-control"] == "no-store"
    assert "cache-control" not in client.get("/t/ok").headers


# CORS (SEC-DATA-05).


def test_cors_allowed_origin_gets_the_headers(client: TestClient) -> None:
    response = client.get("/t/ok", headers={"Origin": ORIGIN})

    assert response.headers["access-control-allow-origin"] == ORIGIN
    exposed = {
        h.strip().lower() for h in response.headers["access-control-expose-headers"].split(",")
    }
    assert exposed == {"location", "retry-after", "x-request-id"}
    assert "access-control-allow-credentials" not in response.headers


def test_cors_refused_origin_gets_no_allow_header(client: TestClient) -> None:
    response = client.get("/t/ok", headers={"Origin": "https://evil.example"})

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_cors_preflight_allowed(client: TestClient) -> None:
    response = client.options(
        "/t/items",
        headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type, x-request-id",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ORIGIN
    methods = {m.strip() for m in response.headers["access-control-allow-methods"].split(",")}
    assert methods == {"GET", "POST", "PATCH", "DELETE"}
    assert response.headers["x-request-id"]
    assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
        {"Origin": ORIGIN, "Access-Control-Request-Method": "PUT"},
        {
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "x-custom",
        },
    ],
)
def test_cors_preflight_refused_still_carries_request_id(
    client: TestClient, headers: dict[str, str]
) -> None:
    response = client.options("/t/ok", headers=headers)

    assert response.status_code == 400
    assert response.headers.get("access-control-allow-origin") != "https://evil.example"
    assert response.headers["x-request-id"]
    assert response.headers["x-content-type-options"] == "nosniff"


def test_cors_never_reflects_an_origin_when_none_is_configured() -> None:
    with TestClient(build_app()) as no_cors:
        response = no_cors.get("/t/ok", headers={"Origin": ORIGIN})

    assert "access-control-allow-origin" not in response.headers


# Body size (DR-40).


def test_t_hdr_1_declared_length_above_limit_is_413_before_routing(client: TestClient) -> None:
    for path in ("/t/items", "/no/such/route"):
        response = client.post(
            path, content=b"x" * 4097, headers={"content-type": "application/json"}
        )

        assert response.status_code == 413
        assert response.headers["content-type"] == "application/problem+json"
        assert response.json()["code"] == "payload_too_large"
        assert response.json()["title"] == "Content Too Large"


def test_body_at_the_limit_is_accepted(client: TestClient) -> None:
    response = client.post(
        "/t/body-size", content=b"1" * 4096, headers={"content-type": "application/json"}
    )

    assert response.status_code == 200
    assert response.json() == {"size": 4096}


def test_chunked_body_is_counted_while_streaming(client: TestClient) -> None:
    def chunks() -> Iterator[bytes]:
        for _ in range(5):
            yield b"1" * 1000

    response = client.post(
        "/t/body-size", content=chunks(), headers={"content-type": "application/json"}
    )

    assert response.status_code == 413
    assert response.json()["code"] == "payload_too_large"
    assert response.headers["x-request-id"]


def test_chunked_body_under_the_limit_passes(client: TestClient) -> None:
    def chunks() -> Iterator[bytes]:
        yield b"1" * 2000
        yield b"1" * 2000

    response = client.post(
        "/t/body-size", content=chunks(), headers={"content-type": "application/json"}
    )

    assert response.json() == {"size": 4000}


# 415 (D5 G-3).


@pytest.mark.parametrize(
    "headers",
    [{"content-type": "text/plain"}, {"content-type": "application/x-www-form-urlencoded"}, {}],
)
def test_non_json_body_is_415(client: TestClient, headers: dict[str, str]) -> None:
    response = client.post("/t/items", content=b'{"name": "a", "amount": 1}', headers=headers)

    assert response.status_code == 415
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["code"] == "unsupported_media_type"


def test_json_with_charset_is_accepted(client: TestClient) -> None:
    response = client.post(
        "/t/items",
        content=b'{"name": "a", "amount": 1}',
        headers={"content-type": "Application/JSON; charset=utf-8"},
    )

    assert response.status_code == 200


def test_request_without_body_needs_no_content_type(client: TestClient) -> None:
    assert client.get("/t/ok").status_code == 200


# Unknown query parameters (D5 G-9).


@pytest.mark.parametrize(
    "path",
    [
        "/t/ok?debug=1",
        "/health/live?x=1",
        "/t/items/0f8a3c2e-1b4d-4c6e-9a1b-2c3d4e5f6a7b?page=1&sort=name",
    ],
)
def test_unknown_query_parameter_is_422(client: TestClient, path: str) -> None:
    response = client.get(path)

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert all(e["location"] == "query" and e["code"] == "extra_forbidden" for e in body["errors"])


def test_unknown_query_parameters_are_each_listed(client: TestClient) -> None:
    body = client.get("/t/ok?b=1&a=2").json()

    assert [e["field"] for e in body["errors"]] == ["a", "b"]


def test_declared_query_parameters_pass_including_sub_dependencies(client: TestClient) -> None:
    assert client.get("/t/items/0f8a3c2e-1b4d-4c6e-9a1b-2c3d4e5f6a7b?page=2").json()["page"] == 2
    assert client.get("/t/limited?limit=3").json() == {"limit": 3}


# Trusted proxy headers (D6 §3.6; the IPv6 /64 subject rule waits for Task 9).

FORWARDED = {"X-Forwarded-For": "203.0.113.9", "X-Forwarded-Proto": "https"}


def test_forwarded_headers_from_a_trusted_proxy_are_used() -> None:
    app = build_app(trusted_proxies=["10.0.0.0/8"])
    with TestClient(app, client=("10.1.2.3", 40000)) as proxied:
        body = proxied.get("/t/client", headers=FORWARDED).json()

    assert body == {"host": "203.0.113.9", "scheme": "https"}


def test_forwarded_headers_from_an_untrusted_peer_are_ignored() -> None:
    app = build_app(trusted_proxies=["10.0.0.0/8"])
    with TestClient(app, client=("198.51.100.7", 40000)) as direct:
        body = direct.get("/t/client", headers=FORWARDED).json()

    assert body == {"host": "198.51.100.7", "scheme": "http"}
