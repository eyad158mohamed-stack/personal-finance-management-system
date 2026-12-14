"""Registration and profile endpoints (D5 E-01, E-08, E-09). HTTP only."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.auth import service, token_service
from app.auth.dependencies import CurrentUser, get_key_ring
from app.auth.schemas import (
    PasswordChangeRequest,
    ProfileUpdate,
    RefreshTokenRequest,
    RegisterRequest,
    SignInRequest,
    TokenPair,
    UserProfile,
)
from app.core.clock import Clock, get_clock
from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.core.http import no_store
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
    clock: ClockDep,
) -> TokenPair:
    return token_service.sign_in(session, ring, credentials, body.email, body.password, clock.now())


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
