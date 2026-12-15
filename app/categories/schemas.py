"""Category request and response bodies (D5 §6.5)."""

import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

from app.core.clock import UtcTimestamp
from app.core.http import reject_null

CategoryType = Literal["income", "expense"]  # D3 C-09
# D5 G-13: surrounding whitespace removed, then 1 to 100 characters (D3 C-25).
CategoryName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]


class CategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: CategoryName
    type: CategoryType


class CategoryUpdate(BaseModel):
    """E-32: only the name; the type never changes, so `type` is an unknown field."""

    model_config = ConfigDict(extra="forbid")

    name: CategoryName | None = None

    _not_null = field_validator("name", mode="before")(reject_null)


class CategoryOut(BaseModel):
    id: uuid.UUID
    name: str
    type: CategoryType
    is_system: bool
    created_at: UtcTimestamp
    updated_at: UtcTimestamp
