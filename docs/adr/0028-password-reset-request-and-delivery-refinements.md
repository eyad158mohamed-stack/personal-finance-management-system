# ADR-0028: Password-reset request and delivery refinements

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Complements | ADR-0011 (password-reset request path step 2, and the background task), ADR-0016 (rule 7) |
| Records | — (no D3 storage decision; the reset-token storage is recorded in ADR-0031) |
| Source AD | D4 scope v0.7 (approved 2026-12-13): MD-4, C-1 (background-task lock). D4 v0.2 (approved 2026-12-13): OD-9 items N-3 and N-10; SD-10. D4 follow-up governance report v0.4 (approved): NA-5. Owner decision Q-7 of 2026-12-13 (test identifiers left to D8). |

## Context

ADR-0011 defines the password-reset request: the request path does the same work for every email and returns 202, and a background task creates the token and sends the email. Its step 2 reads "Check and update the per-email rate-limit counter (ADR-0007)". It does not fix the order inside that step, whether a refused request writes a counter, or what the task does when the user has gone.

The D4 review found four gaps:
- the order of check and increment, and whether a 429 writes anything (MD-4);
- the task upserts the reset-token row with no lock on the user row, so it is outside the global lock order (C-1);
- the task's behaviour when the user was deleted, and the order of the token commit and the send (N-3);
- MD-4 listed "schedule the task" before "commit", while ADR-0016 rule 7 has the router schedule after the service call (N-10).

The owner approved MD-4 and C-1 (scope v0.7), and N-3 and N-10 (OD-9). None of them changes an accepted ADR's decision, so this ADR complements ADR-0011 (G-1).

## Decision

**1. Request path (MD-4, N-10)**

1. Validate the input.
2. **Read-only check:** sum the `reset_request` counter for the email's HMAC subject across key versions (ADR-0023 items 2, 6 and 8). If the limit is reached, return **429 and write nothing**.
3. **Only if the check passed:** one atomic upsert increment under the current key, with the bounded sweep (ADR-0023 items 5 and 9). This applies to registered and unregistered emails alike (ADR-0011 rule 3).
4. Look up the user by normalised email (plain read).
5. The service commits (one helper transaction, autobegun at the check).
6. **After the service commit**, the `auth` router schedules the background task, only if the user exists (ADR-0016 rule 7).
7. Return the same 202 with the same body for every email.

MD-4 listed "schedule" before "commit". Those two steps are not an execution order: the task runs only after the response either way, and ADR-0016 rule 7 applies (N-10).

This fixes the order inside ADR-0011 request-path step 2. Every other part of ADR-0011 is unchanged, including identical responses, the background task, token replacement, safe failure logging and the crash limitation.

**2. Background task (C-1, N-3)**

The task uses its own Session and transaction from `core.db` (ADR-0020 rule 11).

1. `SELECT` the user by ID `FOR KEY SHARE` (ADR-0024 item 2). The transaction autobegins here.
2. **User gone** (0 rows, deleted meanwhile): roll back and end the task. No token is created and no email is sent. A structured log event records the request ID and the reason only, with no user data.
3. Create the token as ADR-0011 requires (random, at least 256 bits, stored only as a SHA-256 hash, expiring after 30 minutes) and upsert the user's reset-token row, replacing any previous one (DP-08, ADR-0031).
4. **Commit the token.**
5. **Then send** the email through the configured `EmailSender`, outside any transaction. A delivery failure is logged as ADR-0011 rule 1 requires (request ID, user UUID and error type only).

**Why commit before send (N-3).** A delivered link then always refers to a committed token. A send failure after the commit leaves an unused token that expires in 30 minutes and is replaced by the next request (ADR-0011 rule 2). The opposite order could deliver a link to a token that was never committed. A crash between the commit and the send is the accepted ADR-0011 rule 5 limitation.

**3. Secrets.** The reset token, its hash, the link, the email body and the email address never appear in logs or responses (ADR-0011 rule 1, SEC-AUTH-07).

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Increment first, then compare | A refused request would still write a counter; MD-4 decided that 429 writes nothing. |
| Upsert the token without a user lock | Outside the global lock order (C-1); a concurrent user deletion would not serialise with the upsert. |
| Send the email, then commit the token | Could deliver a link to a token that was never committed (N-3). |
| Retry delivery or keep a durable outbox | Not in v1.0. An outbox remains the future option of ADR-0011 rule 6. |

## Consequences

- Reset responses stay identical for every email, and a refused request leaves no trace in the database.
- The task serialises with user deletion and password change through the user row (ADR-0024 item 3).
- **Not decided here:** the reset-request limit values and windows (configuration with the SRS examples as defaults, ADR-0007); test identifiers for items 1 and 2. The approved sources name no dedicated test IDs for MD-4, N-3 or N-10; the owner left them to D8 (owner decision Q-7).

## Related Requirements

FR-AUTH-09 (a) and (b), FR-AUTH-11, SEC-AUTH-04, SEC-AUTH-05, SEC-AUTH-06, SEC-AUTH-07, NFR-OBS-02, AC-13; ADR-0007, ADR-0011, ADR-0016, ADR-0020, ADR-0023, ADR-0024, ADR-0031.
