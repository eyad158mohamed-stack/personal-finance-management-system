"""`current_user` (A-R) and `current_user_for_write` (A-W): D5 §2.1, ADR-0005 rule 4,
ADR-0016, ADR-0024 item 4.

One path with two lock modes. Every failure, a missing or bad token or a user who is gone,
is the same 401 (ADR-0005 rule 6; N-4). Both also set `Cache-Control: no-store` (D5 G-14).
"""

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.auth import repository
from app.core.db import get_session
from app.core.errors import AuthenticationFailed
from app.core.http import no_store
from app.core.identity import UserContext
from app.core.security import KeyRing, verify_access_token

_bearer = HTTPBearer(auto_error=False)  # our own 401 body, not FastAPI's 403


def get_key_ring(request: Request) -> KeyRing:
    ring: KeyRing = request.app.state.key_ring
    return ring


def _load_user(
    session: Session,
    ring: KeyRing,
    credentials: HTTPAuthorizationCredentials | None,
    *,
    for_write: bool,
) -> UserContext:
    if credentials is None:
        raise AuthenticationFailed
    user_id = verify_access_token(ring, credentials.credentials)
    user = repository.get_user(session, user_id, key_share=for_write)
    if user is None:
        raise AuthenticationFailed
    return UserContext(
        user_id=user.id, time_zone=user.time_zone, default_currency=user.default_currency
    )


Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]
SessionDep = Annotated[Session, Depends(get_session)]
RingDep = Annotated[KeyRing, Depends(get_key_ring)]


def current_user(
    session: SessionDep, ring: RingDep, credentials: Credentials, _: None = Depends(no_store)
) -> UserContext:
    """Read-only routes and `auth` flows: no user lock."""
    return _load_user(session, ring, credentials, for_write=False)


def current_user_for_write(
    session: SessionDep, ring: RingDep, credentials: Credentials, _: None = Depends(no_store)
) -> UserContext:
    """Write routes: the user `FOR KEY SHARE`, the first statement of the transaction."""
    return _load_user(session, ring, credentials, for_write=True)


CurrentUser = Annotated[UserContext, Depends(current_user)]
CurrentUserForWrite = Annotated[UserContext, Depends(current_user_for_write)]
