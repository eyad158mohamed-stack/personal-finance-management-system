"""The category-reference interface (ADR-0018, D2 E4). `ledger` and `budgets` implement it
structurally without importing `categories`; `app.main` registers them in this order."""

import uuid
from typing import Protocol

from sqlalchemy.orm import Session


class CategoryReferences(Protocol):
    def in_use(self, session: Session, user_id: uuid.UUID, category_id: uuid.UUID) -> bool: ...

    def reassign(
        self, session: Session, user_id: uuid.UUID, from_id: uuid.UUID, to_id: uuid.UUID
    ) -> None: ...
