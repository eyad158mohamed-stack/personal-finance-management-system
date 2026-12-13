# ADR-0009: Domain errors mapped to RFC 9457 Problem Details

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Source AD | AD-09 |

## Context

Errors must use one consistent JSON shape with a machine-readable code, a human-readable message, and field details for validation errors (NFR-API-04). Unhandled errors must be logged with a stack trace and return a generic 500 (NFR-OBS-03). Some errors must deliberately reveal nothing: sign-in failures (SEC-AUTH-05) and other users' resources (SEC-AUTHZ-02).

## Decision

- Services raise **domain errors**, never HTTP exceptions: `NotFound`, `Conflict`, `BusinessRuleViolation`, `AuthenticationFailed`, `RateLimited`.
- One set of exception handlers in the API layer maps domain errors to HTTP status codes and to **RFC 9457 Problem Details** (`application/problem+json`): `type`, `title`, `status`, `detail`, plus two extension members:
  - `code`: a stable machine-readable error code;
  - `errors`: a list of field-level details for validation errors.
- FastAPI's default request-validation errors are converted into the same shape, so 422 responses look like every other error.
- Unexpected exceptions are logged server-side with a stack trace and the request ID, and return a generic 500 Problem Details body with no internal information.
- Error messages never include tokens or other secrets (NFR-OBS-02).

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Custom envelope, for example `{"error": {"code", "message", "details"}}` | Home-grown; every client has to learn it. |
| Raising `HTTPException` inside services | Couples business logic to the web layer and makes services harder to test and reuse. |

## Consequences

- Clients and tools get a recognised standard format.
- Business code stays independent of HTTP.
- Responses carry a few more fields (`type`, `title`, `status`) than strictly needed.
- The list of error codes must be documented in the API design deliverable (D5).

## Related Requirements

NFR-API-01, NFR-API-04, NFR-OBS-02, NFR-OBS-03, SEC-AUTH-05, SEC-AUTHZ-02, PWD-07.
