# ADR-0011: Injectable clock, currency registry, email backend and validated configuration; background delivery of reset emails

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Source AD | AD-11 (changed by owner) |

## Context

Tests that depend on "today" need a controllable clock (NFR-TST-06), and "today" is the date in the user's time zone (FR-AUTH-06, FR-TXN-08). Currency validation must live in one place and be configuration-driven (FR-CUR-01 to 04). Email uses a pluggable backend: SMTP, with Mailpit in development, and in-memory in tests. Production must refuse the in-memory backend or the Mailpit host (FR-AUTH-11). Configuration comes from validated environment variables (NFR-MNT-03). A password reset request must give the same response whether or not the email exists (FR-AUTH-09). Reset tokens must never appear in logs or responses (SEC-AUTH-07, NFR-OBS-02).

## Decision

**Cross-cutting services**

- **Clock:** a `Clock` interface injected as a dependency. Production uses the system clock and tests use a fixed clock. "User's today" is computed by one function from the clock and the user's IANA time zone.
- **Currency:** one `CurrencyRegistry` built from configuration at startup. It validates codes against ISO 4217 and the two-decimal rule, and every schema that accepts a currency uses it.
- **Email:** an `EmailSender` interface with `SmtpEmailSender` and `InMemoryEmailSender`, selected by configuration.
- **Configuration:** one Pydantic Settings object validated at startup. The application refuses to start on an invalid currency list, or, in production, on the in-memory backend or the Mailpit host.

**Password reset request: immediate response**

The request path does the same work for every email, then returns:

1. Validate the input.
2. Check and update the per-email rate-limit counter (ADR-0007).
3. Look up the user.
4. If the user exists, schedule the background task.
5. Return the same **202 Accepted** response with the same body.

No token is created in the request path, so a registered email does not make the response slower.

**Password reset request: background task (FastAPI background tasks, after the response)**

1. **Create the reset token:**
   - cryptographically random, at least 256 bits;
   - stored only as a hash;
   - single-use, expiring after 30 minutes;
   - any previous unused token for the user is invalidated (SEC-AUTH-06).
2. **Send the email** through the configured `EmailSender`.

**Rules**

1. **Delivery failures are logged safely.** A failed send is logged as a structured event with the request ID, the user's UUID and the error type. The log never contains the reset token, its hash, the reset link, the email body or the email address.
2. **Users can request another reset email.** Issuing a new token invalidates the previous one, so a lost or delayed email is fixed by asking again.
3. **Repeated requests are rate-limited** per email address. The limit counts requests for unregistered emails too, so a 429 response does not reveal whether an account exists.
4. **Account existence is not exposed by response content or timing.** Status and body are identical, and token creation and sending happen after the response. This is a design rule checked in review; integration tests check identical status and body.
5. **Accepted v1.0 limitation:** if the process crashes after the 202 response and before the background task finishes, the token may not be created or the email may be lost. The user recovers by requesting again (rule 2).
6. **Future option:** a durable email outbox (a table written in the request transaction and processed by a worker with retries) may replace background tasks in a later release, through a new ADR.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Patching `datetime` in tests | Fragile and library-dependent. |
| Currency validation in each feature | Violates FR-CUR-03. |
| Calling `smtplib` directly from the auth service | Not pluggable and not testable. |
| Sending the email inside the request | The extra time for registered emails reveals that an account exists. |
| Job queue (for example Celery with Redis) | Reliable retries, but adds services that v1.0 does not need. |
| Durable outbox in v1.0 | Removes the crash-loss limitation, but adds a worker process; deferred as a future option. |
| Reading `os.environ` ad hoc | No validation and scattered configuration. |

## Consequences

- Time-dependent and email-dependent behaviour is fully testable.
- Currencies can be added by configuration only (AC-15).
- Misconfiguration fails at startup, not at runtime.
- Reset responses are uniform. A small window exists in which a crash loses a reset email; this is accepted and recoverable by the user.

## Related Requirements

FR-AUTH-06, FR-AUTH-09, FR-AUTH-11, FR-CUR-01 to FR-CUR-04, FR-TXN-08, FR-TRF-07, SEC-AUTH-04, SEC-AUTH-05, SEC-AUTH-06, SEC-AUTH-07, NFR-MNT-03, NFR-OBS-02, NFR-TST-06, AC-12, AC-13, AC-15.
