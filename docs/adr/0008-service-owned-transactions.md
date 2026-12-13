# ADR-0008: Session per request with service-owned transaction boundaries

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Source AD | AD-08 |

## Context

Every multi-step write, for example a transfer or a category reassignment, must run inside a single database transaction (NFR-REL-01, FR-TRF-02, FR-TRF-05, FR-CAT-05). Changes must be reflected in affected balances in the same transaction (FR-ACC-08). Integrity is also enforced by database constraints (NFR-REL-02).

## Decision

- One SQLAlchemy session is created per request by a FastAPI dependency and closed at the end of the request.
- The **service method** opens the transaction for a business operation and commits once at the end. Any exception rolls the whole operation back.
- **Repositories never commit.** They add, query and flush only.
- A small shared helper is used by all services to open the transaction, so the pattern is uniform.
- Documented exception: the refresh-token reuse revocation in ADR-0005 commits in its own transaction, so it survives the failed request.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Repositories commit after each operation | A transfer would be two commits; a failure between them breaks FR-TRF-02. |
| Automatic commit at the end of every request (middleware) | Transaction scope becomes invisible and failure paths are harder to reason about and test. |

## Consequences

- Multi-step writes are atomic by default.
- Transaction scope is visible in the service, where the business rule lives.
- With database constraints as a last line of defence, a service bug produces a rolled-back request, not corrupted data.
- Services must consistently use the helper; this is a review checklist item.

## Related Requirements

NFR-REL-01, NFR-REL-02, FR-ACC-08, FR-TRF-02, FR-TRF-05, FR-CAT-05, AC-04, AC-06.
