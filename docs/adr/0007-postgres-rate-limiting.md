# ADR-0007: Rate limiting with PostgreSQL-backed counters

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Source AD | AD-07 |

## Context

Sign-in, password reset request and password reset completion must be rate-limited (for example 5 failed sign-ins per email per 15 minutes, and 3 reset requests per email per hour) (SEC-AUTH-04). Counters must live in PostgreSQL so the API stays stateless and can scale horizontally (NFR-PERF-04).

## Decision

- Rate limits use **fixed-window counters stored in PostgreSQL**, checked and updated by the auth service.
- Limits apply to sign-in, password reset request and password reset completion only.
- Limit values and window lengths come from configuration, defaulting to the SRS examples.
- Time comes from the injectable clock (ADR-0011), so tests can control windows.
- Expired windows are cleaned up periodically; they never affect correctness because expired windows are ignored when checked.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Redis-backed limiter | Adds a service the SRS does not require; the SRS asks for counters in PostgreSQL. |
| In-process limiter (for example slowapi with memory storage) | Breaks with more than one container, violating NFR-PERF-04. |

## Consequences

- Works across any number of API containers with no new infrastructure.
- Each limited request performs a small database write.
- Fixed windows allow short bursts at window boundaries; acceptable for these endpoints.
- A cleanup routine for expired counters is needed.

## Related Requirements

SEC-AUTH-04, NFR-PERF-04, FR-AUTH-03, FR-AUTH-09, AC-13.
