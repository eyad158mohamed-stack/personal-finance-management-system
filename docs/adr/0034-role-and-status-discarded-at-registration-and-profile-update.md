# ADR-0034: `role` and `status` discarded at registration and profile update

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-14 |
| Complements | ADR-0006 (central current-user dependency and user-scoped repositories) |
| Source | Decision register DR-50 (architecture-decision-register.md); final audit finding AF-01. Accepted by the owner on 2026-12-14. Governance rule G-1: a complementary ADR, because ADR-0006 stays valid. |

## Context

SRS AC-01 says: given a registration request that also sends `role: "admin"` or `status: "inactive"`, the created user has role `user` and status `active`. The request must therefore succeed.

ADR-0006 (accepted) says request schemas "reject unknown fields". `role` and `status` are not client-settable, so under ADR-0006 alone the same request returns 422 and creates no user. AC-01 is part of the v1.0 Definition of Done (SRS §9.2). SEC-AUTHZ-04 allows the server to ignore or reject such fields. Neither the SRS nor ADR-0006 may be edited.

## Decision

On `POST /api/v1/auth/register` (D5 E-01) and `PATCH /api/v1/users/me` (D5 E-09), the members `role` and `status`, if present, are discarded before schema validation and never applied. Any other unknown member is rejected with 422.

- The exception covers exactly these two member names on exactly these two endpoints.
- `role` and `status` are not declared in the request schemas, so they do not appear in the OpenAPI document (AC-14).
- ADR-0006 applies unchanged everywhere else, including its mass-assignment rule that role and status are never read from requests.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Keep 422 and read AC-01 as satisfied | Changes the meaning of an approved acceptance criterion; would need a requirements-change register entry. |
| Ignore every unknown field on these endpoints | Weakens ADR-0006 more than AC-01 requires. |
| Declare `role` and `status` as ignored schema fields | They would appear in the OpenAPI schema as if client-settable. |

## Consequences

- AC-01 passes as written, and ADR-0006 stays in force.
- A client sending `role` or `status` on these two endpoints gets no error, which it could misread as acceptance. The response always shows the stored values.
- Tests: AC-01 (D8); T-API-4 excludes these two names on E-01 and E-09 only.

## Related Requirements

FR-AUTH-01, FR-AUTH-06, SEC-AUTHZ-04, AC-01, AC-14; ADR-0006.
