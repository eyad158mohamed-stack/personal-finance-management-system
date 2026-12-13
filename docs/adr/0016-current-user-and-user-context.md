# ADR-0016: current_user in the auth module, and an immutable UserContext for other features

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Source AD | D2 proposal P-02, with the owner's correction to exception E2 |

## Context

ADR-0006 requires one central `current_user` dependency that authenticates the access token and loads the user. The User entity belongs to `auth`, and `core` must not import any feature (ADR-0001). Other features need a few facts about the signed-in user: the owner ID for scoping (ADR-0006), the time zone for the user's today (FR-TXN-08), and the default currency (FR-ACC-01). Passing the `auth` ORM User object into other features would couple them to `auth`'s models.

## Decision

1. **Token verification primitives** (HS256, `kid`, `iss`, `aud`, `exp`, `iat`, `typ`, as in ADR-0005) stay in `core.security`.
2. **The `current_user` dependency lives in `auth`** (`auth.dependencies`), because it loads the User entity through `auth.repository`.
3. **`UserContext`** is a small immutable value object in `core.identity` with exactly three fields: `user_id`, `time_zone` and `default_currency`. It has no ORM link and no feature knowledge.
4. `auth.dependencies` builds a `UserContext` from the freshly loaded User on every request, so profile changes take effect immediately.
5. **Routers pass the `UserContext` to services.** Services and repositories outside `auth` receive only this value object, or the plain values inside it. They never import `auth.models` and never call the `auth` service.
6. Only `auth`'s own use cases (profile, password change, account deletion and similar) work with the full User entity.
7. **Background work.** For password reset, the `auth` router schedules the background task after the request-path service call, so services do not depend on FastAPI. Everything else about the task (token creation, sending, failure logging, crash limitation) is defined by ADR-0011 and not repeated here.
8. A future administrator role (NFR-MNT-06) would add one field to `UserContext` and its checks to `auth.dependencies`.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| `current_user` in `core` | `core` would import the `auth` User model, breaking ADR-0001's rule that `core` knows no feature. |
| `current_user` returning only the user ID | Every service that needs the time zone or default currency would reload the user. |
| Passing the ORM User object to every service | Couples every feature to `auth.models`, and makes lazy loading after commit possible. |

## Consequences

- Other features depend on `core.identity`, not on `auth`.
- Python import cycles between `auth` and other features cannot arise from user handling.
- Adding a field to the context is a conscious decision, which keeps the shared surface small.

## Related Requirements

SEC-AUTHZ-01 to 03, NFR-MNT-06, FR-AUTH-06, FR-TXN-08, FR-ACC-01; ADR-0001, ADR-0005, ADR-0006, ADR-0011.
