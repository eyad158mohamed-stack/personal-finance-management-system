"""T-SEC-1 (D6 §13): every access-token failure is the same AuthenticationFailed."""

import base64
import hashlib
import hmac
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest

from app.core.errors import AuthenticationFailed
from app.core.security import (
    ACCESS_TOKEN_LIFETIME,
    KeyRing,
    issue_access_token,
    verify_access_token,
)
from tests.support import TEST_JWT_KEY, TEST_JWT_KID, make_settings

pytestmark = pytest.mark.unit

RING = KeyRing.from_settings(
    make_settings(jwt_previous_keys={"old": "previous-key-still-accepted-32-bytes!!"})
)
USER = uuid.uuid4()
KEY = TEST_JWT_KEY.encode()


def claims(**overrides: Any) -> dict[str, Any]:
    now = datetime.now(UTC)
    values: dict[str, Any] = {
        "sub": str(USER),
        "iss": "pfms",
        "aud": "pfms-api",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=15)).timestamp()),
        "jti": str(uuid.uuid4()),
        "typ": "access",
    }
    values.update(overrides)
    return {k: v for k, v in values.items() if v is not None}


def sign(payload: dict[str, Any], key: bytes = KEY, **headers: Any) -> str:
    return jwt.encode(payload, key, algorithm="HS256", headers={"kid": TEST_JWT_KID, **headers})


def _part(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def unsigned(payload: dict[str, Any]) -> str:
    header = {"alg": "none", "kid": TEST_JWT_KID}
    return f"{_part(json.dumps(header).encode())}.{_part(json.dumps(payload).encode())}."


def hand_signed(header: dict[str, Any], payload: dict[str, Any]) -> str:
    """A correctly signed token with a header PyJWT itself refuses to produce."""
    signing_input = f"{_part(json.dumps(header).encode())}.{_part(json.dumps(payload).encode())}"
    signature = hmac.new(KEY, signing_input.encode(), hashlib.sha256).digest()
    return f"{signing_input}.{_part(signature)}"


def test_issued_token_round_trips_with_only_the_rule_7_claims() -> None:
    now = datetime.now(UTC)
    token = issue_access_token(RING, USER, now)

    assert verify_access_token(RING, token) == USER
    payload = jwt.decode(token, options={"verify_signature": False})
    assert set(payload) == {"sub", "iss", "aud", "iat", "exp", "jti", "typ"}
    assert payload["exp"] - payload["iat"] == ACCESS_TOKEN_LIFETIME.total_seconds()
    assert jwt.get_unverified_header(token)["kid"] == TEST_JWT_KID


def test_a_previous_key_still_verifies() -> None:
    token = jwt.encode(
        claims(),
        b"previous-key-still-accepted-32-bytes!!",
        algorithm="HS256",
        headers={"kid": "old"},
    )

    assert verify_access_token(RING, token) == USER


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(
            jwt.encode(claims(), KEY * 2, algorithm="HS512", headers={"kid": TEST_JWT_KID}),
            id="hs512",
        ),
        pytest.param(unsigned(claims()), id="alg-none"),
        pytest.param(jwt.encode(claims(), KEY, algorithm="HS256"), id="missing-kid"),
        pytest.param(sign(claims(), kid="unknown"), id="unknown-kid"),
        pytest.param(hand_signed({"alg": "HS256", "kid": 7}, claims()), id="non-string-kid"),
        pytest.param(
            sign(claims(), key=b"another-key-of-at-least-32-bytes!!!!"), id="bad-signature"
        ),
        pytest.param(sign(claims(iss="other")), id="wrong-iss"),
        pytest.param(sign(claims(aud="other")), id="wrong-aud"),
        pytest.param(sign(claims(typ="refresh")), id="wrong-typ"),
        pytest.param(sign(claims(typ=None)), id="missing-typ"),
        pytest.param(
            sign(claims(exp=int((datetime.now(UTC) - timedelta(seconds=31)).timestamp()))),
            id="expired-beyond-leeway",
        ),
        pytest.param(sign(claims(iat=None)), id="missing-iat"),
        pytest.param(sign(claims(exp=None)), id="missing-exp"),
        pytest.param(sign(claims(jti=None)), id="missing-jti"),
        pytest.param(sign(claims(sub="not-a-uuid")), id="bad-sub"),
        pytest.param("not.a.jwt", id="garbage"),
        pytest.param("", id="empty"),
    ],
)
def test_t_sec_1_every_failure_is_the_same_error(token: str) -> None:
    with pytest.raises(AuthenticationFailed) as exc_info:
        verify_access_token(RING, token)

    assert exc_info.value.code == "authentication_failed"


def test_expiry_within_leeway_is_accepted() -> None:
    token = sign(claims(exp=int((datetime.now(UTC) - timedelta(seconds=10)).timestamp())))

    assert verify_access_token(RING, token) == USER


def test_password_hasher_is_argon2id_with_the_configured_parameters() -> None:
    """D6 §3.2, DR-35: the PHC string records type and parameters."""
    from app.core.security import make_password_hasher

    hasher = make_password_hasher(make_settings(argon2_memory_kib=19456, argon2_time_cost=2))
    phc = hasher.hash("a long and unusual passphrase")

    assert phc.startswith("$argon2id$v=19$m=19456,t=2,p=1$")
    assert hasher.verify(phc, "a long and unusual passphrase")


def test_opaque_tokens_store_the_hash_of_the_raw_bytes() -> None:
    """D6 §3.5."""
    import base64
    import hashlib

    from app.core.security import new_opaque_token, opaque_token_hash

    token, stored = new_opaque_token()
    raw = base64.urlsafe_b64decode(token + "=")

    assert len(token) == 43 and len(raw) == 32
    assert stored == hashlib.sha256(raw).digest() == opaque_token_hash(token)
    assert opaque_token_hash("not base64 !") == hashlib.sha256(b"not base64 !").digest()
    assert opaque_token_hash(token[:-1] + "!") != stored


@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("203.0.113.7", "203.0.113.7"),
        ("::ffff:203.0.113.7", "203.0.113.7"),
        ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
        ("testclient", "unknown"),
        (None, "unknown"),
    ],
)
def test_client_address_dr_06(host: str | None, expected: str) -> None:
    from types import SimpleNamespace
    from typing import cast

    from fastapi import Request

    from app.core.rate_limit import client_address

    client = None if host is None else SimpleNamespace(host=host)
    assert client_address(cast(Request, SimpleNamespace(client=client))) == expected
