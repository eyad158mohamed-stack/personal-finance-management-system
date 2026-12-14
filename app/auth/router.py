"""Registration and profile endpoints (D5 E-01, E-08, E-09). HTTP only."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.auth import service
from app.auth.dependencies import CurrentUser
from app.auth.schemas import ProfileUpdate, RegisterRequest, UserProfile
from app.core.config import Settings, get_settings
from app.core.db import get_session

auth_router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
users_router = APIRouter(prefix="/api/v1/users", tags=["users"])

SessionDep = Annotated[Session, Depends(get_session)]
PROFILE_PATH = "/api/v1/users/me"


def get_credentials(request: Request) -> service.Credentials:
    credentials: service.Credentials = request.app.state.credentials
    return credentials


@auth_router.post("/register", status_code=status.HTTP_201_CREATED)
def register(
    body: RegisterRequest,
    session: SessionDep,
    settings: Annotated[Settings, Depends(get_settings)],
    credentials: Annotated[service.Credentials, Depends(get_credentials)],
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
