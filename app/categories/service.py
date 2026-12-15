"""Category use cases (D5 E-29 to E-33; FR-CAT-01 to 05). Writes run in one `transaction()`
after the route's `current_user_for_write` locked the user `FOR KEY SHARE` (ADR-0024 item 4).
Deletion follows ADR-0026 and calls the registered reference holders (ADR-0018)."""

import uuid
from collections.abc import Sequence

from sqlalchemy.orm import Session

from app.categories import repository
from app.categories.models import Category
from app.categories.references import CategoryReferences
from app.categories.schemas import CategoryCreate, CategoryOut, CategoryUpdate
from app.core.db import transaction
from app.core.errors import BusinessRuleViolation, DomainError, NotFound, register_constraint_error
from app.core.http import Page, PageParams
from app.core.identity import UserContext


class CategoryNotFound(NotFound):
    code = "category_not_found"
    detail = "The category was not found."


class CategoryNameTaken(DomainError):
    status = 409
    code = "category_name_taken"
    detail = "A category with this name and type already exists."


class CategoryInUse(DomainError):
    status = 409
    code = "category_in_use"
    detail = "The category is used by transactions or budgets. Give a replacement category."


class ReplacementIsSameCategory(BusinessRuleViolation):
    code = "replacement_is_same_category"
    detail = "The replacement category must differ from the deleted category."


class CategoryTypeMismatch(BusinessRuleViolation):
    code = "category_type_mismatch"
    detail = "The category type does not match."


register_constraint_error("uq_categories_user_name", CategoryNameTaken)  # C-08 backstop


def _out(category: Category) -> CategoryOut:
    return CategoryOut.model_validate(category, from_attributes=True)


def list_categories(
    session: Session, user: UserContext, type: str | None, paging: PageParams
) -> Page[CategoryOut]:
    rows, total = repository.list_page(session, user.user_id, type, paging.offset, paging.page_size)
    return Page(
        items=[_out(c) for c in rows], total=total, page=paging.page, page_size=paging.page_size
    )


def get(session: Session, user: UserContext, category_id: uuid.UUID) -> CategoryOut:
    category = repository.get_visible(session, user.user_id, category_id)
    if category is None:
        raise CategoryNotFound
    return _out(category)


def create(session: Session, user: UserContext, body: CategoryCreate) -> CategoryOut:
    with transaction(session):
        if repository.system_name_exists(session, body.name, body.type):
            raise CategoryNameTaken
        view = _out(repository.add(session, user.user_id, body.name, body.type))
    return view


def update(
    session: Session, user: UserContext, category_id: uuid.UUID, body: CategoryUpdate
) -> CategoryOut:
    """E-32. A system or another user's category is 404 (DR-10). An empty body writes
    nothing (DR-05)."""
    if body.name is None:
        return get(session, user, category_id)
    with transaction(session):
        current = repository.get_visible(session, user.user_id, category_id)
        if current is None or current.is_system:
            raise CategoryNotFound
        if repository.system_name_exists(session, body.name, current.type):  # type is fixed
            raise CategoryNameTaken
        if repository.rename(session, user.user_id, category_id, body.name) != 1:
            raise CategoryNotFound  # deleted meanwhile
        view = get(session, user, category_id)
    return view


def delete(
    session: Session,
    user: UserContext,
    category_id: uuid.UUID,
    replacement_id: uuid.UUID | None,
    holders: Sequence[CategoryReferences],
) -> None:
    """E-33, ADR-0026. Without a replacement: lock, in-use check, delete. With one: reject the
    same ID before any lock, lock both in ascending ID order, re-check, reassign, delete."""
    if replacement_id == category_id:
        raise ReplacementIsSameCategory  # item 1.1: before any category lock
    with transaction(session):
        if replacement_id is None:
            if repository.lock_own(session, user.user_id, category_id) is None:
                raise CategoryNotFound
            if any(h.in_use(session, user.user_id, category_id) for h in holders):
                raise CategoryInUse
        else:
            locked: dict[uuid.UUID, Category | None] = {}
            for target in sorted((category_id, replacement_id)):  # item 1.2: one statement each
                lock = repository.lock_own if target == category_id else repository.lock_visible
                locked[target] = lock(session, user.user_id, target)
            deleted, replacement = locked[category_id], locked[replacement_id]
            if deleted is None or replacement is None:  # item 1.3: the re-check
                raise CategoryNotFound
            if deleted.type != replacement.type:
                raise CategoryTypeMismatch
            for holder in holders:  # item 1.4: entries first, then budgets
                holder.reassign(session, user.user_id, category_id, replacement_id)
        repository.remove(session, user.user_id, category_id)


def try_lock_reference(
    session: Session, user: UserContext, category_id: uuid.UUID
) -> Category | None:
    """As `lock_reference`, but a missing category is `None` (budget copy skips it)."""
    return repository.lock_visible(session, user.user_id, category_id)


def lock_reference(session: Session, user: UserContext, category_id: uuid.UUID) -> Category:
    """For a write that sets a category reference (ADR-0024 item 5): own or system,
    `FOR KEY SHARE`; a category being deleted makes this wait, then 404."""
    category = repository.lock_visible(session, user.user_id, category_id)
    if category is None:
        raise CategoryNotFound
    return category
