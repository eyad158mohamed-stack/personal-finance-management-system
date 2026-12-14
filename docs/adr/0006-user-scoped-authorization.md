# ADR-0006: Central current-user dependency and user-scoped repositories

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Source AD | AD-06 |

## Context

Every request must verify that a resource belongs to the signed-in user (SEC-AUTHZ-01), and another user's resource must return 404, not 403 (SEC-AUTHZ-02). Authorization must use one central, reusable mechanism that can later support an administrator role (NFR-MNT-06, SEC-AUTHZ-03). Clients must not set server-controlled fields such as owner, role or status (SEC-AUTHZ-04). Identifiers are UUIDs (SEC-AUTHZ-05).

## Decision

- One FastAPI dependency, `current_user`, authenticates the access token (ADR-0005) and loads the user. Every protected endpoint uses it.
- Every repository method for user-owned data takes the owner's ID, and every query filters by it. Looking up a resource by ID always means by ID **and** owner.
- A lookup that finds nothing, whether the resource does not exist or belongs to someone else, raises `NotFound`, which maps to 404 (ADR-0009).
- System categories are the only shared data; repositories return them read-only alongside the user's own categories.
- The `current_user` dependency is the single place where role checks will be added when the administrator role arrives.
- **Mass-assignment protection:** request schemas contain only client-settable fields and reject unknown fields. Owner, role, status, timestamps, IDs and balances are never read from requests.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Ownership checks in each route or service after loading | Easy to forget in one endpoint; loads other users' data before refusing. |
| PostgreSQL Row-Level Security | Strong defence in depth, but needs per-request database settings with connection pooling and complicates migrations and tests. Too heavy for v1.0. |

## Consequences

- "Not yours" and "does not exist" behave identically, so resource existence is never revealed.
- Correctness depends on every repository method following the pattern. Enforced by code review and by AC-03 tests for every resource type.
- Adding an administrator role later changes the dependency, not every endpoint.

## Related Requirements

SEC-AUTHZ-01 to SEC-AUTHZ-05, NFR-MNT-06, FR-AUTH-01, FR-AUTH-06, FR-CAT-02, AC-03, AC-14.
