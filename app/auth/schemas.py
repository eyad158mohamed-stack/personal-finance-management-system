"""Registration and profile bodies (D5 §6.1)."""

import uuid
from typing import Annotated, Any

from email_validator import EmailNotValidError, validate_email
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    StringConstraints,
    field_validator,
    model_validator,
)
from pydantic_core import PydanticCustomError

from app.core.clock import TimeZone, UtcTimestamp
from app.core.currency import Currency
from app.core.http import reject_null
from app.core.identity import normalize_email


def _check_email(raw: str) -> str:
    """D6 §3.3: syntax checked on the input (surrounding whitespace aside) with
    email-validator, no DNS; the stored form is `normalize_email`, at most 254 characters."""
    try:
        validate_email(raw.strip(), check_deliverability=False)
    except EmailNotValidError:
        raise PydanticCustomError("email", "Enter a valid email address.") from None
    email = normalize_email(raw)
    if len(email) > 254:
        raise PydanticCustomError("email", "The email address is too long.")
    return email


Email = Annotated[str, StringConstraints(max_length=320), AfterValidator(_check_email)]
FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
# Shape only (D5 N-6): the policy, including the length rules, runs in the service so that
# every failed rule is reported with its PWD code. 1024 only bounds the body.
Password = Annotated[str, StringConstraints(min_length=1, max_length=1024)]


class _DropsRoleAndStatus(BaseModel):
    """ADR-0034: `role` and `status` are discarded before validation and never applied.
    Every other unknown member is still a 422 (extra="forbid")."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def _drop_role_and_status(cls, data: Any) -> Any:
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if k not in ("role", "status")}
        return data


class RegisterRequest(_DropsRoleAndStatus):
    email: Email
    password: Password
    full_name: FullName
    country: Annotated[str, StringConstraints(max_length=64)] | None = None  # any string
    default_currency: Currency | None = None


class ProfileUpdate(_DropsRoleAndStatus):
    full_name: FullName | None = None
    default_currency: Currency | None = None
    time_zone: TimeZone | None = None

    _not_null = field_validator("full_name", "default_currency", "time_zone", mode="before")(
        reject_null
    )


class UserProfile(BaseModel):
    """Never contains the password hash, role or status (D5 E-01 note)."""

    id: uuid.UUID
    email: str
    full_name: str
    default_currency: str
    time_zone: str
    created_at: UtcTimestamp
    updated_at: UtcTimestamp
