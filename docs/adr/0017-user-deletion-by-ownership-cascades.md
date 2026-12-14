# ADR-0017: User deletion through ownership cascades

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Source AD | D2 proposal P-03 (approved with conditions) |

## Context

A user can delete their own account, and all of their personal and financial data must be removed, including tokens and pending reset tokens (FR-AUTH-08, SEC-DATA-07). If `auth` had to call a delete operation in every feature, it would depend on every module (ADR-0001, ADR-0019). System categories are shared by all users and must never be deleted (FR-CAT-02).

## Decision

1. Every user-owned record has a NOT NULL ownership foreign key to the user with `ON DELETE CASCADE`, either directly or through a parent that has one. This covers accounts, ledger entries, transfers, user categories, budgets, token families, refresh tokens and password reset tokens.
2. Deleting the user row in one transaction removes all of that user's data in that same transaction. `auth` does not import any other feature to do this.
3. **System categories are never deleted.** They have no owner, so no cascade from a user can reach them. References from user data to a category never cascade from the category side.
4. References between rows of the same user (for example, entry to account) must not block the cascade partway through. Their exact `ON DELETE` behaviour (for example `NO ACTION` rather than `RESTRICT`) is defined in D3 and proved by tests against PostgreSQL.
5. Composite foreign keys that force a child row to have the same owner as its parent are designed in D3 wherever the parent always has an owner. Category references, which may point at system categories, are checked by the service (ADR-0006).
6. Rate-limit counters have no foreign key to the user. They are deleted explicitly, in the same transaction, as described in ADR-0022.
7. **Conditions from the owner review.** D3 must define, for every relationship:
   - ownership foreign keys;
   - composite foreign keys;
   - `ON DELETE` behaviour;
   - protection of system categories.

   D8 must include:
   - a two-user deletion test;
   - tests that prove the `NO ACTION` versus `RESTRICT` behaviour on real PostgreSQL.

   The cascade design is not considered working until those tests pass.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| `auth` calls a delete operation in every feature | Makes `auth` depend on all modules and creates cycles; easy to forget a new feature. |
| A registry of "user data eraser" implementations | Works, but repeats what the database already guarantees atomically. |
| Soft delete (marking the user deleted) | Does not satisfy the right to erasure (SEC-DATA-07). |

## Consequences

- Erasure is atomic, complete by construction, and independent of application code paths.
- Every new user-owned table must carry a cascading ownership key. A schema test that reads the database catalogue and fails on any owner column without a cascading foreign key catches mistakes (D8).
- Deletion test, from D8:
  - Create users A and B with every kind of data, then delete A through the API.
  - A has zero rows in every user-owned table.
  - B's row counts are unchanged.
  - System categories are unchanged and still usable by B.
  - A's refresh tokens are rejected.
  - A's rate-limit counters are gone.

## Related Requirements

FR-AUTH-08, SEC-DATA-07, FR-CAT-02, NFR-REL-02, AC-03; ADR-0001, ADR-0006, ADR-0019, ADR-0022.
