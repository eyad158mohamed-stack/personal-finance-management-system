"""Access tokens (ADR-0005 rules 1 to 9, 27 to 31; D6 §3.1).

HS256 JWTs signed with the current key of a key ring and verified against any key in it, chosen
by the `kid` header. Every verification failure raises the same AuthenticationFailed, so the
401 never says why (rule 6).
"""

import base64
import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

import jwt
from argon2 import PasswordHasher, Type

from app.core.config import Settings
from app.core.errors import AuthenticationFailed

ACCESS_TOKEN_LIFETIME = timedelta(minutes=15)  # SEC-AUTH-02: a constant, not a setting
ALGORITHM = "HS256"
ACCESS_TYPE = "access"


@dataclass(frozen=True)
class KeyRing:
    current_kid: str
    keys: dict[str, bytes]  # kid -> key, current included
    issuer: str
    audience: str
    leeway_seconds: int

    @classmethod
    def from_settings(cls, settings: Settings) -> "KeyRing":
        keys = {
            kid: key.get_secret_value().encode() for kid, key in settings.jwt_previous_keys.items()
        }
        keys[settings.jwt_current_kid] = settings.jwt_current_key.get_secret_value().encode()
        return cls(
            current_kid=settings.jwt_current_kid,
            keys=keys,
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            leeway_seconds=settings.jwt_leeway_seconds,
        )


def issue_access_token(ring: KeyRing, user_id: uuid.UUID, now: datetime) -> str:
    """Rule 7: only sub, iss, aud, iat, exp, jti, typ and the kid header."""
    claims = {
        "sub": str(user_id),
        "iss": ring.issuer,
        "aud": ring.audience,
        "iat": int(now.timestamp()),
        "exp": int((now + ACCESS_TOKEN_LIFETIME).timestamp()),
        "jti": str(uuid.uuid4()),
        "typ": ACCESS_TYPE,
    }
    return jwt.encode(
        claims, ring.keys[ring.current_kid], algorithm=ALGORITHM, headers={"kid": ring.current_kid}
    )


def verify_access_token(ring: KeyRing, token: str) -> uuid.UUID:
    """Rule 4: algorithm pinned, known kid, iss, aud, exp, iat, typ; returns the user id."""
    try:
        kid = jwt.get_unverified_header(token).get("kid")
        key = ring.keys.get(kid) if isinstance(kid, str) else None
        if key is None:
            raise AuthenticationFailed
        claims = jwt.decode(
            token,
            key,
            algorithms=[ALGORITHM],
            issuer=ring.issuer,
            audience=ring.audience,
            leeway=ring.leeway_seconds,
            options={"require": ["exp", "iat", "sub", "jti"]},
        )
        if claims.get("typ") != ACCESS_TYPE:
            raise AuthenticationFailed
        return uuid.UUID(claims["sub"])
    except (jwt.PyJWTError, ValueError, TypeError, AttributeError):
        raise AuthenticationFailed from None


def make_password_hasher(settings: Settings) -> PasswordHasher:
    """D6 §3.2: Argon2id; the PHC string records the parameters (DR-35)."""
    return PasswordHasher(
        time_cost=settings.argon2_time_cost,
        memory_cost=settings.argon2_memory_kib,
        parallelism=settings.argon2_parallelism,
        type=Type.ID,
    )


def new_opaque_token() -> tuple[str, bytes]:
    """D6 §3.5: 256 random bits, sent as base64url without padding (43 characters), stored
    only as SHA-256 of the raw bytes. Returns (token for the client, hash to store)."""
    raw = secrets.token_bytes(32)
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode(), hashlib.sha256(raw).digest()


def opaque_token_hash(token: str) -> bytes:
    """The stored-hash form of a submitted token. One that does not decode is hashed anyway
    and simply matches no row: no special error, no timing branch (D6 §3.5)."""
    try:
        raw = base64.b64decode(token + "=" * (-len(token) % 4), altchars=b"-_", validate=True)
    except ValueError:
        raw = token.encode()
    return hashlib.sha256(raw).digest()
