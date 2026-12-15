"""Auth and user endpoints (D5 E-01 to E-11). HTTP only."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.auth import reset_service, service, token_service
from app.auth.dependencies import CurrentUser, get_key_ring
from app.auth.schemas import (
    CurrencySuggestion,
    DeletionRequest,
    PasswordChangeRequest,
    ProfileUpdate,
    RefreshTokenRequest,
    RegisterRequest,
    ResetCompletion,
    ResetRequest,
    SignInRequest,
    TokenPair,
    UserProfile,
)
from app.core.clock import Clock, get_clock
from app.core.config import Settings, get_settings
from app.core.currency import resolve_registration_currency
from app.core.db import get_background_sessions, get_session
from app.core.email import EmailSender, get_email_sender
from app.core.http import no_store
from app.core.rate_limit import RateLimiter, client_address, get_rate_limiter
from app.core.security import KeyRing

auth_router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
users_router = APIRouter(prefix="/api/v1/users", tags=["users"])

SessionDep = Annotated[Session, Depends(get_session)]
PROFILE_PATH = "/api/v1/users/me"


def get_credentials(request: Request) -> service.Credentials:
    credentials: service.Credentials = request.app.state.credentials
    return credentials


CredentialsDep = Annotated[service.Credentials, Depends(get_credentials)]
RingDep = Annotated[KeyRing, Depends(get_key_ring)]
ClockDep = Annotated[Clock, Depends(get_clock)]
LimiterDep = Annotated[RateLimiter, Depends(get_rate_limiter)]
NO_STORE = [Depends(no_store)]  # responses carry tokens (D5 G-14)


@auth_router.post("/register", status_code=status.HTTP_201_CREATED)
def register(
    body: RegisterRequest,
    session: SessionDep,
    settings: Annotated[Settings, Depends(get_settings)],
    credentials: CredentialsDep,
    response: Response,
) -> UserProfile:
    """Does not sign in (D5 E-01 note)."""
    profile = service.register(session, settings, credentials, body)
    response.headers["Location"] = PROFILE_PATH
    response.headers["Cache-Control"] = "no-store"
    return profile


@auth_router.get("/currency-suggestion")
def suggest_currency(
    settings: Annotated[Settings, Depends(get_settings)], country: str | None = None
) -> CurrencySuggestion:
    """E-02, FR-AUTH-12: the same resolution as registration without an explicit currency;
    a missing, malformed or unmapped country gets the fallback. Public, no session."""
    return CurrencySuggestion(
        currency=resolve_registration_currency(
            None, country, settings.country_currency_map, settings.fallback_currency
        )
    )


@users_router.get("/me")
def get_profile(user: CurrentUser, session: SessionDep) -> UserProfile:
    return service.get_profile(session, user.user_id)


@users_router.patch("/me")
def update_profile(body: ProfileUpdate, user: CurrentUser, session: SessionDep) -> UserProfile:
    return service.update_profile(session, user.user_id, body)


@auth_router.post("/sign-in", dependencies=NO_STORE)
def sign_in(
    body: SignInRequest,
    session: SessionDep,
    ring: RingDep,
    credentials: CredentialsDep,
    limiter: LimiterDep,
    clock: ClockDep,
) -> TokenPair:
    return token_service.sign_in(
        session, ring, credentials, limiter, body.email, body.password, clock.now()
    )


@auth_router.post("/refresh", dependencies=NO_STORE)
def refresh(
    body: RefreshTokenRequest, session: SessionDep, ring: RingDep, clock: ClockDep
) -> TokenPair:
    return token_service.refresh(session, ring, body.refresh_token, clock.now())


@auth_router.post("/sign-out", status_code=status.HTTP_204_NO_CONTENT, dependencies=NO_STORE)
def sign_out(body: RefreshTokenRequest, session: SessionDep, clock: ClockDep) -> None:
    token_service.sign_out(session, body.refresh_token, clock.now())


@users_router.post("/me/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    body: PasswordChangeRequest,
    user: CurrentUser,
    session: SessionDep,
    credentials: CredentialsDep,
    clock: ClockDep,
) -> None:
    token_service.change_password(
        session, credentials, user.user_id, body.current_password, body.new_password, clock.now()
    )


RESET_ACCEPTED = {"detail": "If the email is registered, a reset message will be sent."}


@auth_router.post(
    "/password-reset/request", status_code=status.HTTP_202_ACCEPTED, dependencies=NO_STORE
)
def request_password_reset(
    body: ResetRequest,
    background: BackgroundTasks,
    session: SessionDep,
    limiter: LimiterDep,
    clock: ClockDep,
    settings: Annotated[Settings, Depends(get_settings)],
    sender: Annotated[EmailSender, Depends(get_email_sender)],
    sessions: Annotated[
        Callable[[], AbstractContextManager[Session]], Depends(get_background_sessions)
    ],
) -> dict[str, str]:
    now = clock.now()
    user_id = reset_service.request_reset(session, limiter, body.email, now)
    if user_id is not None:  # scheduled after the commit; runs after the response
        background.add_task(
            reset_service.deliver_reset, sessions, sender, settings.password_reset_url, user_id, now
        )
    return RESET_ACCEPTED


@auth_router.post(
    "/password-reset/complete", status_code=status.HTTP_204_NO_CONTENT, dependencies=NO_STORE
)
def complete_password_reset(
    body: ResetCompletion,
    request: Request,
    session: SessionDep,
    credentials: CredentialsDep,
    limiter: LimiterDep,
    clock: ClockDep,
) -> None:
    reset_service.complete_reset(
        session,
        credentials,
        limiter,
        body.token,
        body.new_password,
        client_address(request),
        clock.now(),
    )


@users_router.post("/me/deletion", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    body: DeletionRequest,
    user: CurrentUser,
    session: SessionDep,
    credentials: CredentialsDep,
    limiter: LimiterDep,
) -> None:
    reset_service.delete_account(session, credentials, limiter, user.user_id, body.password)
