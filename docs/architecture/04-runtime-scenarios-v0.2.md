# D4: Runtime Scenarios (sequence diagrams)

| Field | Value |
|---|---|
| Document | D4, runtime scenarios: 19 Mermaid sequence diagrams (SD-01 to SD-19) |
| Phase | 2: System Architecture, deliverable D4 |
| Version | 0.2 (approved by the owner on 2026-12-13; v0.1 is kept unchanged as the historical baseline in `04-runtime-scenarios.md`) |
| Status | **Approved** by the owner on 2026-12-13, after the final independent review. The diagrams restate approved behaviour plus the nine decisions the owner approved on 2026-12-13 for the v0.1 open items (decision report `04-runtime-scenarios-v0.2-decision-report.md`, section 4). Where those decisions touch approved wording, section 6.2 lists the proposed changes; no approved document or ADR is changed and no ADR is created. Remaining open details are assigned in section 6.3. |
| Date | 2026-12-13 |
| Binding scope | `docs/architecture/04-runtime-scenarios-scope-v0.7.md` (approved 2026-12-13), with the owner decisions OD-1 to OD-9 of 2026-12-13 (section 6.1) |
| Baseline | SRS v0.3; D1 v0.2; D2 v0.6; D3 v0.7; ADR-0000 to ADR-0022 |
| Author | Eyad Mohamed Hosni (owner), drafted with Claude |

---

## 1. Purpose and scope

This document shows, step by step, how the components of D2 and the data of D3 behave at runtime for the 19 scenarios that the approved scope v0.7 (section 5) selected. It concentrates on what the static documents cannot show: transaction boundaries, lock order and lock modes, concurrency, and error paths.

**Out of scope** (scope v0.1 section 4, unchanged): simple CRUD, profile view and update, budget CRUD and copy, the transaction list, the other reports, the health endpoint (D6, D7), key rotations and the migration job procedure (D7), and the rate-limit sweep as a separate flow (it appears inside each counter write). API paths, request and response schemas, status codes not already fixed, and error codes belong to **D5**.

## 2. Conventions

**Notation**

- Mermaid `sequenceDiagram` with `autonumber`. Each diagram is followed by a table that maps its step numbers to requirements and decisions.
- **Participants** are the client, the D2 components involved, PostgreSQL, and the Clock or EmailSender where used. Repositories appear only where a lock or a specific statement matters; elsewhere the service's arrow to PostgreSQL stands for "service through its repository".
- **Transactions** are shaded boxes. The note at the top of each box says how the transaction starts and how it ends.

  | Shade | Meaning |
  |---|---|
  | Blue | An ordinary database transaction (autobegun at its first statement, completed by the `core.db` helper or closed by the Session) |
  | Orange | A failure-persistent security transaction of ADR-0021 (S1, S2 or S3): roll back, fresh transaction with only the allowlisted change, commit, then raise |
  | Green | Work done **outside** any transaction (credential work of MD-1, startup, background delivery) |

- **Locks** are written in capitals with their mode, followed by the rule that requires them, for example `SELECT user FOR KEY SHARE [C-2]`. "Plain read" means a `SELECT` without a row lock.
- **Errors** are drawn in `alt` blocks. All error responses use RFC 9457 (ADR-0009). Status codes fixed by approved documents are written as numbers (401, 404, 409, 422, 429, 500, and 202 for the reset request). Every other status or error code is written "**code in D5**".
- **Markers for open points:** `[OPEN: …]` in a diagram means the approved documents do not decide the detail. Every `OPEN` marker has an entry in section 6.3, which names who decides it. `[OD-n]` cites an owner decision of 2026-12-13 (section 6.1).
- **Decision references:**
  - ADR-nnnn r*k* = rule *k* of that ADR;
  - DP-*nn* and DQ-*nn* = D3 decisions;
  - C-1, C-2, C-3, MD-1 to MD-5, L-1, CR-1, CR-2 = decisions and change requests of the approved scope v0.7;
  - T-LOCK-*n*, T-CAT-*n* = concurrency tests of scope v0.7 (inputs to D8).

**Lock order (C-1) used in every diagram:** user row → auth rows (reset token, then token families; refresh tokens only after their family) → categories in ascending `id` → accounts in ascending `id`, one statement each → existing rows changed by the operation. An operation takes only the locks it needs. An edit locks the existing row **last** and re-checks it (OD-1, OD-4).

---

## 3. Diagram index

| ID | Diagram | Mermaid blocks |
|---|---|---|
| SD-01 | Protected request lifecycle and error paths | 1 |
| SD-02 | Application startup | 1 |
| SD-03 | Registration and currency suggestion | 1 |
| SD-04 | Sign-in | 1 |
| SD-05 | Sign-in racing a password change | 1 |
| SD-06 | Token refresh and rotation | 1 |
| SD-07 | Refresh-token reuse and concurrent refresh | 2 (a: concurrent refresh with S3 detail; b: reuse racing rotation) |
| SD-08 | Sign-out | 1 |
| SD-09 | Password change | 1 |
| SD-10 | Password-reset request and background delivery | 1 |
| SD-11 | Password-reset completion | 1 |
| SD-12 | Account deletion, with a racing financial write | 2 (a: deletion; b: racing write) |
| SD-13 | Create a transaction | 1 |
| SD-14 | Edit, move and delete a transaction | 1 |
| SD-15 | Create a transfer | 1 |
| SD-16 | Edit and delete a transfer | 1 |
| SD-17 | Archive versus a concurrent write; account deletion | 2 (a: archive race; b: account deletion) |
| SD-18 | Delete a category with reassignment, with racing edits and a racing deletion | 2 (a: deletion; b: races) |
| SD-19 | Dashboard | 1 |

---

## 4. Diagrams

### SD-01: Protected request lifecycle and error paths

**Purpose.** The common path of every protected, database-backed request (D2 §7.2 steps 1 to 10): JWT validation, the Session and transaction lifecycle, user-scoped data access, and every generic error exit. Feature diagrams below assume this frame and show only what differs.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant MW as Middleware (core.http, core.logging)
    participant R as Feature router
    participant CU as auth.current_user
    participant S as Feature service
    participant RP as Feature repository
    participant DB as PostgreSQL
    participant EH as core.errors handlers

    C->>MW: HTTPS request, Authorization Bearer access token
    MW->>MW: request ID, trusted proxy headers, CORS, structured log context
    MW->>R: dispatch to route
    R->>R: get_session creates one Session (no SQL yet), Clock injected
    R->>CU: resolve current_user (same Session)
    CU->>CU: verify JWT: alg pinned to HS256, kid known, iss, aud, exp with leeway, iat present, typ = access
    alt any JWT check fails (including an opaque refresh token sent as Bearer)
        CU-->>EH: unauthenticated
        EH-->>C: 401, identical for every cause
    end
    rect rgb(225, 236, 252)
    Note over CU,DB: Transaction autobegins at the first SQL statement (READ COMMITTED). It ends at the helper commit (writes) or at Session close with rollback (reads, errors).
    CU->>DB: SELECT user by sub (plain read)
    alt no user row (for example deleted)
        CU-->>EH: unauthenticated
        EH-->>C: 401
    end
    CU-->>R: UserContext (user_id, time_zone, default_currency)
    R->>R: validate path, query and body: unknown fields rejected, Money only as JSON strings, central currency type
    alt schema validation fails
        R-->>EH: validation error
        EH-->>C: 422 with field details
    end
    R->>S: use case (UserContext, data, Session, Clock)
    opt write use case
        Note over S: enter core.db helper: marks the operation active, never calls begin, refuses nesting
    end
    S->>RP: user-scoped operation
    RP->>DB: SQL filtered by user_id, row locks only where a rule requires them, flush only
    alt resource missing or owned by another user
        RP-->>S: no row
        S-->>EH: NotFound
        EH-->>C: 404 (never 403)
    else business rule violated
        S-->>EH: domain error (helper rolls back first)
        EH-->>C: 4xx (code in D5)
    end
    opt write use case: helper exit
        S->>DB: COMMIT once
        alt commit fails on a known constraint (unique, foreign key, check)
            S->>DB: ROLLBACK
            S-->>EH: mapped domain error
            EH-->>C: 409 or other 4xx (code in D5)
        end
    end
    S-->>R: result
    R-->>C: 2xx response schema, money as two-decimal strings with currency
    alt unexpected exception at any step, including deadlock SQLSTATE 40P01 [OPEN: U-2]
        S-->>EH: exception (helper rolls back if active)
        EH->>EH: log with stack trace, redacted
        EH-->>C: 500 generic body
    end
    R->>DB: teardown: get_session closes the Session, rolls back anything uncommitted, never commits
    end
    MW->>MW: security headers, one redacted request log line
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–2 | Middleware: request ID, proxy headers, log context | NFR-OBS-01 | D2 §7.2 step 1; ADR-0012 (trusted proxies) |
| 4 | One Session per request, no SQL yet | — | ADR-0020 r1–2 |
| 5–7 | JWT checks; one identical 401; refresh tokens cannot pass | SEC-AUTH-02 | ADR-0005 r4–9; ADR-0016 |
| 9–12 | User load autobegins the transaction; `UserContext` built | SEC-AUTHZ-01 | ADR-0016 r3–4; ADR-0020 r3 |
| 13–14 | Schema validation, Money contract | SEC-DATA-03, SEC-AUTHZ-04, NFR-API-04 | D2 §4.3, §7.2 step 3; ADR-0009 |
| 16–19 | Helper entry; user-scoped SQL; another user's resource gives 404 | SEC-AUTHZ-01, 02 | ADR-0006; ADR-0008; ADR-0020 r4–6 |
| 22 | Domain errors as RFC 9457 | NFR-API-04 | ADR-0009 |
| 24–25 | One commit; constraint failures mapped | — | ADR-0020 r4; D3 §11.1 |
| 28 | Response, money as strings | NFR-API-05 | D2 §4.3 items 5–6 |
| 30 | Generic 500 with server-side stack trace; deadlock handling open | NFR-OBS-02, 03 | ADR-0009; scope U-2 |
| 33 | Session close rolls back, never commits | — | ADR-0020 r1, r7 |

---

### SD-02: Application startup

**Purpose.** What the process validates and builds before it serves any request, and the rule that migrations are a separate step.

```mermaid
sequenceDiagram
    autonumber
    participant OP as Operator or platform
    participant MIG as Migration command (alembic)
    participant UV as Uvicorn process
    participant M as app.main (composition root)
    participant CFG as core.config Settings
    participant CUR as core.currency
    participant SEC as core.security
    participant EM as core.email
    participant DBM as core.db
    participant CAT as categories.service
    participant DB as PostgreSQL

    rect rgb(226, 244, 228)
    Note over OP,DB: Deploy step before the new version starts. Never part of application startup. Procedure in D7.
    OP->>MIG: run "alembic upgrade head" (same image, one-off command)
    MIG->>DB: apply migrations, including seeded system categories
    end
    OP->>UV: start container (one Uvicorn process)
    UV->>M: build the application
    M->>CFG: load Settings from environment variables
    CFG->>CFG: types and required values
    CFG->>CUR: allow-list: known ISO 4217 codes, at most 2 decimal places
    CFG->>CUR: fallback currency (initially EGP) and every country-to-currency entry must be on the allow-list
    CFG->>SEC: JWT keys: current key present, at least 32 bytes, not a development default in production, kid per key
    CFG->>SEC: HMAC rate-limit keys: separate from JWT keys, at least 32 bytes, at most one previous key
    CFG->>EM: email backend: not in-memory and not the Mailpit host in production
    CFG->>CFG: trusted proxy addresses and remaining settings
    CFG->>SEC: load the PWD-05 breached-password list: file present, version metadata present, not empty [OD-9, N-11]
    alt any check fails (an invalid entry is never skipped or replaced)
        CFG-->>M: configuration error (secret values never logged)
        M-->>UV: abort
        UV-->>OP: process exits, no request is served
    end
    M->>CUR: build CurrencyRegistry
    M->>M: create system Clock and the configured EmailSender
    M->>DBM: create engine, connection pool and session factory, no database connection required [OD-9, N-11]
    M->>CAT: register ledger and budgets reassigners (Protocol)
    M->>M: install middleware, exception handlers and routers
    UV-->>OP: process live, accepting requests
    Note over UV,DB: Liveness does not require PostgreSQL. Readiness reflects database availability through the health endpoint (mechanism in D6 and D7).
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1 | Migrations are a separate explicit step | NFR-DEP-04 | ADR-0012 |
| 3–5 | One process; Settings from the environment | NFR-MNT-03 | ADR-0011; ADR-0012 |
| 7 | Allow-list validation | FR-CUR-01, 02 | ADR-0011 |
| 8 | Fallback and **every** mapping entry validated | CR-2 (proposed FR-CUR-05) | MD-5 with R-1 |
| 9 | JWT key checks | SEC-DATA-02 | ADR-0005 r27–29 |
| 10 | HMAC key checks | SEC-DATA-02 | ADR-0022 items 3, 7 |
| 11 | Email backend checks | FR-AUTH-11 | ADR-0011 |
| 12 | Trusted proxies | — | ADR-0012 |
| 13 | Breached-password list loaded and validated, otherwise startup fails | PWD-05, PWD-08 | OD-9 (N-11); D6 |
| 14 | Fail fast, nothing served | FR-CUR-02, NFR-MNT-03 | ADR-0005 r28; ADR-0011 |
| 17–19 | Cross-cutting services and the database layer; no database connection at startup | NFR-TST-06 | ADR-0011; ADR-0020; OD-9 (N-11) |
| 20 | Reassigner registration | FR-CAT-05 | ADR-0018 item 3 |
| 21–22 | Application live; readiness via the health endpoint | NFR-REL-06 | D2 §6; OD-9 (N-11); D6, D7 |

---

### SD-03: Registration and currency suggestion

**Purpose.** Registration with the MD-5 currency resolution, and the public suggestion endpoint that uses the same resolution function.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant R as Router (registration, suggestion)
    participant S as auth.service
    participant RES as Currency resolution function
    participant CUR as core.currency
    participant PW as core.security (Argon2id)
    participant DB as PostgreSQL

    Note over C,DB: Part 1: registration (public endpoint, path and schema in D5)
    C->>R: register: email, password, full_name, optional country, optional default_currency
    R->>R: schema: email at most 254, full_name at most 100, unknown fields such as role or status rejected, country accepted as any string
    alt schema validation fails
        R-->>C: 422
    end
    R->>S: register(data)
    S->>S: normalize_email (trim, Unicode lower-case)
    S->>RES: resolve(default_currency, country)
    alt default_currency supplied
        RES->>CUR: central validation including the allow-list
        alt not supported
            RES-->>S: invalid currency
            S-->>C: 422, never falls back
        end
    else country is a valid code with a mapping entry
        RES->>RES: mapped currency
    else country missing, malformed or unmapped
        RES->>RES: configured fallback currency (initially EGP), not an error
    end
    RES-->>S: default currency
    rect rgb(226, 244, 228)
    Note over S,PW: No SQL has run yet, so no transaction is open. No uniqueness pre-check. [OD-9, N-1]
    S->>PW: NFKC, then PWD-01 to PWD-07 (PWD-06 against the normalised email)
    alt policy fails
        PW-->>S: rule failed
        S-->>C: 422 naming the failed rule (code in D5)
    end
    S->>PW: Argon2id hash
    end
    rect rgb(225, 236, 252)
    Note over S,DB: Enter core.db helper. Transaction autobegins at the INSERT, ends with the helper commit or rollback.
    S->>DB: INSERT user: normalised email, hash, full_name, default_currency, time_zone UTC, role user, status active
    alt unique violation on email at flush or commit
        S->>DB: ROLLBACK (helper)
        S-->>C: 409 (code in D5)
    end
    S->>DB: COMMIT
    end
    S-->>R: created user (country is not stored)
    R-->>C: success (status and body in D5)

    Note over C,DB: Part 2: currency suggestion (public, read-only, no Session, no database)
    C->>R: suggest currency for a country (path and schema in D5)
    R->>RES: resolve(no explicit currency, country)
    RES->>RES: mapped currency, or the fallback for a missing, malformed or unmapped country
    RES-->>R: currency
    R-->>C: 200 suggested currency
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–3 | Input and mass-assignment protection; country never rejected by the schema | FR-AUTH-01, SEC-AUTHZ-04, SEC-DATA-03 | D3 DQ-02; MD-5 with R-3 |
| 5 | Canonical email normalisation | FR-AUTH-01 | ADR-0022 item 1; D3 DQ-04, DP-11 |
| 6–11 | One resolution function: explicit (422 if unsupported), mapped, fallback | CR-2 (FR-AUTH-01 change), FR-CUR-03 | D3 DQ-03; MD-5 with R-3 |
| 13–14 | Password policy | FR-AUTH-02, PWD-01 to 07 | — |
| 16 | Argon2id before the first SQL statement | SEC-AUTH-01 | OD-9 (N-1) |
| 17–20 | One insert; uniqueness decided by the database | FR-AUTH-01 | ADR-0020 r4; D3 §11.1 |
| 21 | Country not stored | CR-2 | MD-5; D3 §14.2 |
| 23–27 | Suggestion endpoint, same function, no Session | CR-2 (proposed FR-AUTH-12) | MD-5; D2 §7.2 (endpoints without a Session) |

---

### SD-04: Sign-in

**Purpose.** The two-transaction sign-in of ADR-0020 rule 9: read, Argon2id outside any transaction, then a locked write, with the failure counter persisted through ADR-0021 S1.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant R as auth.router
    participant S as auth.service
    participant RL as core.rate_limit
    participant H as core.db helper
    participant PW as core.security
    participant DB as PostgreSQL

    C->>R: sign in: email, password
    R->>R: schema validation (422 on failure)
    R->>S: sign_in(data)
    S->>S: normalize_email, read now once from the Clock
    rect rgb(225, 236, 252)
    Note over S,DB: Transaction 1 (read). Autobegins at the rate-limit check. Ends with "end read transaction" (rollback).
    S->>RL: check sign_in counter for the email's HMAC subject (read-only, summed over key versions)
    RL->>DB: SELECT counts for the current window
    alt limit reached
        RL-->>S: limited
        S-->>C: 429, no Argon2id, nothing written
    end
    S->>DB: SELECT user by normalised email (plain read)
    S->>S: copy user_id, stored hash, exists flag into locals
    S->>H: end read transaction (rollback)
    end
    rect rgb(226, 244, 228)
    Note over S,PW: No transaction, connection or lock held
    S->>H: guard: assert no active transaction
    S->>PW: Argon2id verify against the local hash (a dummy hash for an unknown email)
    end
    alt verification fails or email unknown
        rect rgb(253, 236, 214)
        Note over S,DB: ADR-0021 S1: persist security state, then raise. Fresh transaction holding only the increment.
        S->>RL: increment sign_in counter (atomic upsert under the current key)
        RL->>DB: INSERT ... ON CONFLICT add 1, delete a bounded batch of expired rows
        S->>DB: COMMIT
        end
        S-->>C: 401, the same for known and unknown emails
    else verified
        rect rgb(225, 236, 252)
        Note over S,DB: Transaction 2. Enter helper. Autobegins at the user lock, ends with the helper commit.
        S->>DB: SELECT user FOR SHARE [ADR-0005 r25, C-1]
        S->>S: stored hash still equals the verified hash?
        alt hash changed (concurrent password change) or user row gone
            S->>DB: ROLLBACK (helper)
            S-->>C: 401 generic, no S1 increment [OD-9, N-2]
        end
        S->>DB: INSERT token family, INSERT first refresh token (SHA-256 hash only, expires now + 7 days)
        S->>DB: COMMIT
        end
        S->>PW: issue access JWT (HS256, current kid, 15 minutes)
        S-->>C: 200 access token and refresh token in the JSON body
    end
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–4 | Input; one `now` per request | FR-AUTH-03 | ADR-0005 r14; ADR-0022 item 1 |
| 5–7 | Read-only check; 429 writes nothing | SEC-AUTH-04 | ADR-0022 items 2, 6, 8; D2 §7.4 |
| 9–11 | Read, copy to locals, end the read transaction | — | ADR-0020 r9 (a)–(c) |
| 12–13 | Argon2id with nothing held; dummy hash | SEC-AUTH-01, 05 | ADR-0020 r9 (d)–(e); ADR-0005 r25 |
| 14–17 | Failed attempt persisted (S1), generic 401 | SEC-AUTH-04, 05 | ADR-0021 S1; ADR-0022 items 5, 9, 11 |
| 18–20 | User `FOR SHARE`, hash re-check; not counted as a failed attempt | SEC-AUTH-03, 05 | ADR-0005 r25; C-1; OD-9 (N-2) |
| 22–23 | New family and first refresh token | FR-AUTH-03, SEC-AUTH-03 | ADR-0005 r2, r10; D3 DP-07 |
| 24–25 | Tokens in the body | FR-AUTH-03, SEC-AUTH-02 | ADR-0005 r1, r3, r7 |

---

### SD-05: Sign-in racing a password change

**Purpose.** Why a session created with the old password cannot survive a concurrent password change. Both requests have already done their Argon2id work outside any transaction (SD-04, SD-09).

```mermaid
sequenceDiagram
    autonumber
    participant CA as Client A (sign-in)
    participant SI as auth.service (sign-in)
    participant DB as PostgreSQL
    participant PC as auth.service (password change)
    participant CB as Client B (password change)

    Note over SI: verified the OLD password outside any transaction (SD-04)
    Note over PC: verified the current password and hashed the new one outside any transaction (MD-1, SD-09)
    alt Order 1: the password change locks first
        rect rgb(225, 236, 252)
        PC->>DB: SELECT user FOR UPDATE [ADR-0005 r24, C-1]
        SI->>DB: SELECT user FOR SHARE [r25] waits (conflicts with FOR UPDATE)
        PC->>DB: re-check stored hash = copied hash, UPDATE hash, DELETE reset-token row, revoke every family
        PC->>DB: COMMIT (lock released)
        PC-->>CB: success (status in D5)
        DB-->>SI: FOR SHARE granted, returns the NEW hash (READ COMMITTED)
        SI->>SI: stored hash differs from the verified hash
        SI->>DB: ROLLBACK
        SI-->>CA: 401, no family created
        end
    else Order 2: sign-in locks first
        rect rgb(225, 236, 252)
        SI->>DB: SELECT user FOR SHARE [r25]
        PC->>DB: SELECT user FOR UPDATE [r24] waits
        SI->>SI: stored hash equals the verified hash
        SI->>DB: INSERT family and first refresh token, COMMIT
        SI-->>CA: 200 tokens (a session created with the old password)
        DB-->>PC: FOR UPDATE granted
        PC->>DB: re-check hash, UPDATE hash, DELETE reset-token row
        PC->>DB: UPDATE every family of the user SET revoked (fresh snapshot sees the new family)
        PC->>DB: COMMIT
        PC-->>CB: success (status in D5)
        end
        Note over CA,CB: The new family is revoked atomically with the hash change, so its refresh token is unusable. Its access token stays valid until expiry, at most 15 minutes (ADR-0005 r26).
    end
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–4 | Password change holds `FOR UPDATE`; sign-in waits | FR-AUTH-07 | ADR-0005 r24, r25; C-1 lock modes; MD-1 (re-check of the copied hash) |
| 6–9 | Sign-in sees the new hash and fails; no family | SEC-AUTH-03 | ADR-0005 r25 (b) |
| 10–14 | Sign-in first creates its family | FR-AUTH-03 | ADR-0005 r25 |
| 15–18 | Password change revokes every family, including the new one | FR-AUTH-07, SEC-AUTH-03 | ADR-0005 r22 (as refined by C-1), r24; D3 DP-08 |

Lock order in both orders: user row first, then auth rows (reset token, families). There is no cycle (C-1). Test: T-LOCK-6 covers the related reset-completion race.

---

### SD-06: Token refresh and rotation

**Purpose.** One refresh transaction decided under the family lock, in the fixed classification order of ADR-0005 rule 15. Refresh takes no user lock (C-1).

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant R as auth.router
    participant S as auth.service
    participant PW as core.security
    participant DB as PostgreSQL

    C->>R: refresh: opaque refresh token in the JSON body
    R->>R: schema validation (422 on failure)
    R->>S: refresh(token)
    S->>S: SHA-256 of the token, read now once
    rect rgb(225, 236, 252)
    Note over S,DB: One transaction. Enter helper. Autobegins at the lookup, ends with the helper commit or rollback.
    S->>DB: SELECT refresh token by hash (plain read)
    alt no row (unknown, or removed with its user)
        S-->>C: 401
    end
    S->>DB: SELECT token family FOR UPDATE [ADR-0005 r13, r15 b] (no user lock, C-1)
    alt family row gone (user deleted after the lookup)
        S-->>C: 401, nothing written [OD-9, N-12]
    end
    S->>DB: SELECT the token again (family lock held)
    alt 1. family revoked
        S->>DB: ROLLBACK (helper)
        S-->>C: 401
    else 2. expires_at at or before now (used or not)
        S->>DB: ROLLBACK (helper)
        S-->>C: 401
    else 3. token already used: genuine reuse
        S->>S: copy family ID, continue with ADR-0021 S3 (SD-07)
        S-->>C: 401 after the revocation has committed
    else 4. unused, unexpired, family active
        S->>DB: UPDATE token SET used (one-way)
        S->>DB: INSERT successor token in the same family (one unused token per family, DP-07)
        S->>DB: COMMIT
        S->>PW: issue access JWT
        S-->>C: 200 new access token and new refresh token
    end
    end
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–4 | Refresh token only in the body; one `now` | FR-AUTH-04 | ADR-0005 r3, r8, r14 |
| 5–6 | Lookup by hash; unknown gives 401 | SEC-AUTH-03 | ADR-0005 r2, r15 (a) |
| 7–8 | Family lock; no user lock; family gone gives 401 | SEC-AUTH-03 | ADR-0005 r13; C-1; OD-9 (N-12) |
| 9–12 | Classification cases 1 and 2, identical 401 | SEC-AUTH-03 | ADR-0005 r15 (c)–(d), r16–17 |
| 14 | Case 3: reuse handled by S3 | SEC-AUTH-03 | ADR-0005 r15, r18; ADR-0021 item 4 |
| 16–20 | Case 4: rotate in one transaction | FR-AUTH-04, SEC-AUTH-02, 03 | ADR-0005 r10–12; D3 DP-07 |

---

### SD-07: Refresh-token reuse and concurrent refresh

**Purpose.** (a) Two requests with the same valid token, including the full ADR-0021 S3 procedure. (b) Reuse of an old token racing rotation of the current token, in both orders.

**SD-07a: two concurrent refreshes with the same token**

```mermaid
sequenceDiagram
    autonumber
    participant CA as Client request A
    participant SA as auth.service (A)
    participant DB as PostgreSQL
    participant SB as auth.service (B)
    participant CB as Client request B

    CA->>SA: refresh with token T1
    CB->>SB: refresh with the same token T1
    SA->>DB: SELECT T1 by hash
    SB->>DB: SELECT T1 by hash
    SA->>DB: SELECT family FOR UPDATE (granted) [ADR-0005 r13]
    SB->>DB: SELECT family FOR UPDATE waits
    SA->>DB: re-read T1: unused, unexpired, family active (case 4)
    SA->>DB: mark T1 used, INSERT successor T2, COMMIT
    SA-->>CA: 200 with T2
    DB-->>SB: family lock granted
    SB->>DB: re-read T1: used, so genuine reuse (case 3)
    SB->>SB: copy the family ID into a local variable
    rect rgb(253, 236, 214)
    Note over SB,DB: ADR-0021 S3. Roll back, reacquire the lock in a fresh transaction, re-read, commit the revocation alone.
    SB->>DB: ROLLBACK (discards pending work, releases the family lock)
    SB->>DB: SELECT family FOR UPDATE by the saved ID (new transaction autobegins)
    alt family row gone (user deleted)
        SB->>DB: ROLLBACK, nothing to revoke
    else family already revoked
        SB->>DB: ROLLBACK, nothing to change
    else family active
        SB->>DB: UPDATE family SET revoked (one-way)
        SB->>DB: COMMIT before responding (a failed commit gives a generic 500)
    end
    end
    SB-->>CB: 401
    Note over CA,CB: T2 is now unusable too, because usability checks the family state (ADR-0005 r11)
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–6 | Both look up T1; the family lock serialises them | SEC-AUTH-03 | ADR-0005 r13, r19 |
| 7–9 | A rotates and commits | FR-AUTH-04 | ADR-0005 r12, r15 case 4 |
| 10–12 | B finds T1 used: genuine reuse | SEC-AUTH-03 | ADR-0005 r15 case 3, r16; ADR-0021 item 4 (i) |
| 13–18 | S3: rollback, reacquire, re-read, revoke, commit alone | SEC-AUTH-03 | ADR-0021 items 2, 4 (ii)–(v), 5, 6 |
| 19 | 401 after the commit; the successor is dead too | SEC-AUTH-03 | ADR-0005 r11, r17–19; ADR-0021 item 4 (vi) |

Tests: ADR-0021 C1 to C6.

**SD-07b: reuse of an old token racing rotation of the current token**

```mermaid
sequenceDiagram
    autonumber
    participant CA as Client A (replays used token T0)
    participant SA as auth.service (A)
    participant DB as PostgreSQL
    participant SB as auth.service (B)
    participant CB as Client B (presents current token T1)

    Note over CA,CB: T0 and T1 belong to the same family. T0 was already rotated (used).
    alt Order 1: B locks the family first
        SB->>DB: SELECT family FOR UPDATE, T1 valid, mark T1 used, INSERT T2, COMMIT
        SB-->>CB: 200 with T2
        SA->>DB: SELECT family FOR UPDATE (granted after B commits), re-read T0: used
        SA->>DB: ADR-0021 S3: ROLLBACK, re-lock family, still active, SET revoked, COMMIT
        SA-->>CA: 401
        Note over CA,CB: T2 is unusable from this moment (family revoked)
    else Order 2: A locks the family first
        SA->>DB: SELECT family FOR UPDATE, re-read T0: used
        SA->>DB: ADR-0021 S3: ROLLBACK, re-lock family, SET revoked, COMMIT
        SA-->>CA: 401
        SB->>DB: SELECT family FOR UPDATE (granted), family revoked (case 1)
        SB->>DB: ROLLBACK
        SB-->>CB: 401, nothing issued
        Note over SA,SB: If B takes the lock in the gap between S3 rollback and re-lock, B rotates first, then A still finds the family active and revokes it (ADR-0021 item 4, test C3). No usable token remains.
    end
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–5 | Rotation first, then reuse revokes the family including T2 | SEC-AUTH-03 | ADR-0005 r20 (B first), r11; ADR-0021 S3 |
| 6–10 | Reuse first, rotation finds the family revoked | SEC-AUTH-03 | ADR-0005 r20 (A first), r15 case 1; ADR-0021 item 4, C2–C3 |

---

### SD-08: Sign-out

**Purpose.** Sign-out revokes the presented token's family under the family lock. No user lock (C-1).

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant R as auth.router
    participant S as auth.service
    participant DB as PostgreSQL

    C->>R: sign out: refresh token in the JSON body [OPEN: D2 assumption 9, whether an access token is also required]
    R->>R: schema validation (422 on failure)
    R->>S: sign_out(token)
    rect rgb(225, 236, 252)
    Note over S,DB: One transaction. Enter helper. Autobegins at the lookup, ends with the helper commit.
    S->>DB: SELECT refresh token by hash (plain read)
    alt no row
        S-->>C: the same success response, nothing changed [OD-9, N-9]
    end
    Note over S,DB: A token row in any state (unused, used or expired) revokes its family [OD-9, N-9]
    S->>DB: SELECT token family FOR UPDATE [ADR-0005 r13, r23] (no user lock, C-1)
    S->>DB: UPDATE family SET revoked (one-way, no change if already revoked)
    S->>DB: COMMIT
    end
    S-->>C: success (status in D5)
    Note over C,DB: The access token stays valid until it expires, at most 15 minutes (ADR-0005 r26)
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1 | Refresh token accepted only here and at refresh | FR-AUTH-05 | ADR-0005 r3, r8; D2 assumption 9 (open, D5) |
| 4–5 | Lookup; unknown token gets the same response | FR-AUTH-05 | OD-9 (N-9); status in D5 |
| 6–8 | Family revoked under the family lock | FR-AUTH-05, SEC-AUTH-03 | ADR-0005 r10–13, r23; C-1 |
| 9 | Accepted access-token risk | SEC-AUTH-02 | ADR-0005 r26 |

---

### SD-09: Password change

**Purpose.** The MD-1 credential pattern: read, end the transaction, credential work with nothing held, then one locked transaction with revalidation (ADR-0005 rule 24).

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant R as auth.router
    participant CU as auth.current_user
    participant S as auth.service
    participant H as core.db helper
    participant PW as core.security
    participant DB as PostgreSQL

    C->>R: change password: current_password, new_password (Bearer)
    rect rgb(225, 236, 252)
    Note over CU,DB: Transaction 1 (read). Autobegins at current_user. Ends with "end read transaction" (rollback).
    R->>CU: current_user (SD-01)
    CU->>DB: SELECT user by sub (plain read)
    R->>R: schema validation (422 on failure)
    R->>S: change_password(user, data)
    S->>S: copy user_id, normalised email, stored hash into locals
    S->>H: end read transaction (rollback)
    end
    rect rgb(226, 244, 228)
    Note over S,PW: No transaction, connection or row lock held (MD-1 step 3)
    S->>H: guard: assert no active transaction
    S->>PW: Argon2id verify the current password against the copied hash
    alt wrong current password
        S-->>C: error (code in D5), nothing written, not rate-limited (L-1)
    end
    S->>PW: NFKC, PWD-01 to PWD-07 on the new password (PWD-06 uses the copied email)
    alt policy fails
        S-->>C: 422 naming the failed rule (code in D5), nothing written
    end
    S->>PW: Argon2id hash the new password
    end
    rect rgb(225, 236, 252)
    Note over S,DB: Transaction 2. Enter helper. Autobegins at the user lock, ends with the helper commit.
    S->>DB: SELECT user FOR UPDATE [ADR-0005 r24, C-1]
    S->>S: revalidate: user exists, stored hash equals the copied hash
    alt user gone or hash changed meanwhile
        S->>DB: ROLLBACK (helper)
        S-->>C: error (code in D5)
    end
    S->>DB: UPDATE user SET password_hash
    S->>DB: DELETE the user's reset-token row, if any [DP-08, auth row after the user]
    S->>DB: UPDATE every token family of the user SET revoked [r24]
    S->>DB: COMMIT
    end
    S-->>C: success (status in D5), access tokens stay valid until expiry (r26)
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–7 | Read, copy to locals, end the read transaction | FR-AUTH-07 | MD-1 steps 1–2; ADR-0016 r6; ADR-0020 r9 pattern (extension pending, scope §3) |
| 8–10 | Verify the current password; no write; no rate limit | FR-AUTH-07, SEC-AUTH-01 | MD-1 step 3; L-1 |
| 11–13 | New password policy and hashing | FR-AUTH-02, PWD-01 to 07 | MD-1 step 3 |
| 14–16 | User `FOR UPDATE`, revalidation | FR-AUTH-07 | ADR-0005 r24; C-1; MD-1 steps 4–5 |
| 18–21 | Hash, reset token and families in one transaction | FR-AUTH-07, SEC-AUTH-03, 06 | ADR-0005 r24; D3 DP-08, DQ-06, DQ-07; C-1 order |
| 22 | Access-token risk | SEC-AUTH-02 | ADR-0005 r26 |

Tests: MD-1 tests (scope §2.3); T-LOCK-6.

---

### SD-10: Password-reset request and background delivery

**Purpose.** The request path of MD-4 (check, then increment, then lookup, then the same 202) and the background task of ADR-0011 with its own Session and the C-1 user lock.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant R as auth.router
    participant S as auth.service
    participant RL as core.rate_limit
    participant DB as PostgreSQL
    participant BT as Background task (own Session)
    participant EM as EmailSender
    participant LOG as core.logging

    C->>R: request password reset: email
    R->>R: schema validation (422 on failure)
    R->>S: request_reset(email)
    S->>S: normalize_email, read now once
    rect rgb(225, 236, 252)
    Note over S,DB: One transaction. Enter helper. Autobegins at the check, ends with the helper commit.
    S->>RL: check reset_request counter (read-only, summed over key versions)
    alt limit reached
        S-->>C: 429, nothing written (MD-4)
    end
    S->>RL: increment reset_request (atomic upsert under the current key, bounded sweep), registered or not
    RL->>DB: INSERT ... ON CONFLICT add 1, delete a bounded batch of expired rows
    S->>DB: SELECT user by normalised email (plain read)
    S->>DB: COMMIT
    end
    S-->>R: user_id if the user exists, otherwise nothing
    opt user exists
        R->>BT: schedule background task with user_id, after the service commit [OD-9, N-10, ADR-0016 r7]
    end
    R-->>C: 202, identical body for every email
    Note over BT: Runs after the response has been sent
    rect rgb(225, 236, 252)
    Note over BT,DB: Task transaction. Own Session from core.db, autobegins at the user lock, commits.
    BT->>DB: SELECT user by id FOR KEY SHARE [C-1 task lock]
    alt user row gone (deleted meanwhile)
        BT->>DB: ROLLBACK, no token, no email, structured log event with request ID and reason only [OD-9, N-3]
    end
    BT->>BT: random token of at least 256 bits, SHA-256 hash, expires now + 30 minutes
    BT->>DB: upsert the user's reset-token row, replacing any previous one (one row per user)
    BT->>DB: COMMIT
    end
    rect rgb(226, 244, 228)
    Note over BT,LOG: Delivery outside any transaction, only after the token commit [OD-9, N-3]
    BT->>EM: send the reset message with the raw token in the link
    alt delivery fails
        BT->>LOG: structured event: request ID, user UUID, error type only
    end
    end
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–4 | Input, normalisation | FR-AUTH-09 (a) | ADR-0022 item 1 |
| 5–6 | Read-only check; 429 writes nothing | SEC-AUTH-04 | MD-4 steps 2; ADR-0022 items 6, 8 |
| 7 | Increment only after the check passed, for every email | SEC-AUTH-04, 05 | MD-4 step 3; ADR-0011 rule 3; ADR-0022 items 5, 9, 11 |
| 9–10 | User lookup, one commit | FR-AUTH-09 (a) | MD-4 steps 4, 6; ADR-0020 r4 |
| 11–13 | Router schedules the task after the commit; identical 202 | FR-AUTH-09 (a) | ADR-0011; ADR-0016 r7; OD-9 (N-10: MD-4 steps 5 and 6 are not an execution order) |
| 14–15 | Task Session; user `FOR KEY SHARE`; user gone ends the task | — | ADR-0020 r11; C-1; OD-9 (N-3) |
| 16–18 | Token: random, hashed, 30 minutes, replaces the previous one | FR-AUTH-09 (b), SEC-AUTH-06 | ADR-0011; D3 DP-08, DQ-06 |
| 19–20 | Commit, then send; safe failure log | FR-AUTH-11, SEC-AUTH-07, NFR-OBS-02 | ADR-0011 rules 1, 2, 5; OD-9 (N-3) |

---

### SD-11: Password-reset completion

**Purpose.** The unlocked token lookup that fixes the counter set (D3 §4.5 rule (a)), the read-only check, credential work outside any transaction, and the locked transaction with revalidation (C-1, MD-1). Every completion failure after a passed check goes through ADR-0021 S2 with the fixed set.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant R as auth.router
    participant S as auth.service
    participant RL as core.rate_limit
    participant H as core.db helper
    participant PW as core.security
    participant DB as PostgreSQL

    C->>R: complete reset: reset token, new password
    R->>R: schema checks shape only (422 on failure, not counted). Policy runs in the service. [OD-9, N-6]
    R->>S: complete_reset(data)
    S->>S: SHA-256 of the token, now once, client IP [OPEN: F-08 trusted proxy source]
    rect rgb(225, 236, 252)
    Note over S,DB: Transaction 1 (read). Autobegins at the lookup. Ends with "end read transaction" (rollback).
    S->>DB: SELECT reset-token row by token hash with the owner's normalised email (NO lock) [C-1 (1), D3 §4.5 (a)]
    alt hash matches a row (even an expired one)
        S->>S: copy token id, user id, expires_at, email. Set = {IP, account}. Compute both HMAC subjects
    else no match
        S->>S: Set = {IP}. Compute the IP subject
    end
    S->>RL: check exactly the counters in the set (read-only, summed over key versions)
    alt any counter in the set at its limit
        S-->>C: 429, nothing written, neither counter incremented
    end
    S->>H: end read transaction (rollback)
    end
    S->>H: guard: assert no active transaction
    alt no match, or expires_at at or before now
        rect rgb(253, 236, 214)
        Note over S,DB: ADR-0021 S2. Fresh transaction with only the increments of the fixed set, using the saved subjects.
        S->>RL: increment every counter in the fixed set (atomic upserts, bounded sweep)
        S->>DB: COMMIT
        end
        S-->>C: error (code in D5)
    end
    rect rgb(226, 244, 228)
    Note over S,PW: No transaction, connection or row lock held (MD-1 step 3)
    S->>PW: NFKC, PWD-01 to PWD-07 (PWD-06 uses the copied email)
    alt policy fails
        S->>RL: S2 increment of the fixed set, as in step 12
        S-->>C: 422 naming the failed rule (code in D5)
    end
    S->>PW: Argon2id hash the new password
    end
    rect rgb(225, 236, 252)
    Note over S,DB: Transaction 2. Enter helper. Autobegins at the user lock, ends with the helper commit.
    S->>DB: SELECT user by copied id FOR UPDATE [C-1 (2), ADR-0005 r24]
    alt user gone
        S->>DB: ROLLBACK, then S2 increment of the fixed set
        S-->>C: error (code in D5)
    end
    S->>DB: SELECT reset-token row by id and hash FOR UPDATE [C-1 (3), DP-08]
    S->>S: revalidate: row exists, same user, expires_at after now (the request's single now)
    alt revalidation fails (replaced, removed, expired or completed concurrently)
        S->>DB: ROLLBACK, then S2 increment of the fixed set (not recomputed)
        S-->>C: error (code in D5)
    end
    S->>DB: UPDATE user SET password_hash
    S->>DB: UPDATE every token family of the user SET revoked
    S->>DB: DELETE the reset-token row
    S->>DB: COMMIT
    end
    S-->>C: success (status in D5), neither counter incremented
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–4 | Shape-only schema (not counted); client IP from trusted proxy handling | FR-AUTH-09 (c) | ADR-0012; OD-9 (N-6); D3 F-08 (open, D6/D7) |
| 5–7 | One unlocked lookup fixes the set and the subjects | SEC-AUTH-04 | C-1 (1); D3 §4.5 rules (a)–(b), DQ-09; ADR-0022 (IP scope extension pending, F-06) |
| 8–9 | Read-only check of the set; 429 writes nothing | SEC-AUTH-04 | D3 §4.5 rule (c) and the 429 rule |
| 10–11 | End the read transaction | — | MD-1 step 2 |
| 12–14 | Unknown or expired token: S2 with the fixed set | SEC-AUTH-04, 06 | ADR-0021 S2; D3 §4.5 rule (d), DQ-06 |
| 15–18 | Policy failure is a failed completion (S2); hashing outside any transaction | FR-AUTH-02, PWD-01 to 07, SEC-AUTH-01 | MD-1 step 3; D3 §4.5 rule (d) |
| 19–20 | User `FOR UPDATE` first | — | C-1 (2); ADR-0005 r24 |
| 22–24 | Token `FOR UPDATE` and revalidation; S2 on failure | SEC-AUTH-06 | C-1 (3); D3 DP-08, §4.5 rule (d); ADR-0005 r14 |
| 26–29 | Hash, families, token in one transaction | FR-AUTH-09 (c), SEC-AUTH-03, 06 | ADR-0005 r24; C-1 (4); D3 DP-08 |
| 30 | Success increments neither counter | SEC-AUTH-04 | D3 §4.5 rule (e) |

Tests: MD-1 tests (scope §2.3); T-LOCK-6; D3 §4.5 rules (a) to (e).

---

### SD-12: Account deletion, with a racing financial write

**Purpose.** (a) Account deletion under MD-1 and DP-15A: counters deleted and the user row deleted with its cascades in one locked transaction. (b) Why a concurrent financial write cannot deadlock with it (C-2).

**SD-12a: account deletion**

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant R as auth.router
    participant CU as auth.current_user
    participant S as auth.service
    participant H as core.db helper
    participant PW as core.security
    participant RL as core.rate_limit
    participant DB as PostgreSQL

    C->>R: delete my account: password confirmation (Bearer)
    rect rgb(225, 236, 252)
    Note over CU,DB: Transaction 1 (read). Autobegins at current_user. Ends with "end read transaction" (rollback).
    R->>CU: current_user (SD-01)
    CU->>DB: SELECT user by sub (plain read)
    R->>R: schema validation (422 on failure)
    R->>S: delete_account(user, password)
    S->>S: copy user_id, normalised email, stored hash into locals
    S->>H: end read transaction (rollback)
    end
    rect rgb(226, 244, 228)
    Note over S,PW: No transaction, connection or row lock held (MD-1 step 3)
    S->>H: guard: assert no active transaction
    S->>PW: Argon2id verify the confirmation password against the copied hash
    alt wrong password
        S-->>C: error (code in D5), nothing written, not rate-limited (L-1)
    end
    end
    rect rgb(225, 236, 252)
    Note over S,DB: Transaction 2. Enter helper. Autobegins at the user lock, ends with the helper commit.
    S->>DB: SELECT user FOR UPDATE [DP-15A, C-1]
    S->>S: revalidate: user exists, stored hash equals the copied hash
    alt user gone or hash changed meanwhile
        S->>DB: ROLLBACK (helper)
        S-->>C: error (code in D5)
    end
    S->>RL: delete counters of scopes sign_in, reset_request, reset_complete for every configured key version
    RL->>DB: DELETE matching rate_limit_counters rows
    S->>DB: DELETE user (cascades to accounts, entries, transfers, categories, budgets, families, refresh tokens, reset token)
    S->>DB: COMMIT
    end
    S-->>C: success (status in D5)
    Note over C,DB: reset_complete_ip counters are not linked to a user and expire through the sweep (D3 §4.5)
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–7 | Read, copy, end the read transaction | FR-AUTH-08 | MD-1 steps 1–2 |
| 8–10 | Confirmation password verified with nothing held; not rate-limited | FR-AUTH-08, SEC-AUTH-01 | MD-1 step 3; L-1 |
| 11–13 | User `FOR UPDATE`; revalidation | FR-AUTH-08 | D3 DP-15A, §7.4 (a); C-1; MD-1 steps 4–5 |
| 15 | Email-keyed counters deleted in the same transaction | SEC-DATA-07 | ADR-0022 item 10; ADR-0017 r6; D3 §7.4 (b) |
| 17–18 | One delete, cascades | FR-AUTH-08, SEC-DATA-07 | ADR-0017 r1–2; D3 §7.2, §7.4 (c)–(d) |

**SD-12b: a financial write racing the deletion**

```mermaid
sequenceDiagram
    autonumber
    participant CW as Client (same user, create transaction)
    participant W as transactions.service
    participant DB as PostgreSQL
    participant D as auth.service (account deletion)

    Note over W,D: Both have passed their earlier steps. D has finished Argon2id (SD-12a), W has loaded the user in current_user.
    alt Order 1: deletion locks the user first
        D->>DB: SELECT user FOR UPDATE [DP-15A]
        W->>DB: SELECT user FOR KEY SHARE [C-2] waits (conflicts with FOR UPDATE)
        D->>DB: delete counters, DELETE user (cascade), COMMIT
        DB-->>W: wait ends, zero rows (user gone)
        W->>DB: ROLLBACK (helper), nothing written, no orphan
        W-->>CW: 401, same body as current_user finding no user [OD-9, N-4]
    else Order 2: the write locks the user first
        W->>DB: SELECT user FOR KEY SHARE [C-2]
        D->>DB: SELECT user FOR UPDATE waits
        W->>DB: category FOR KEY SHARE, account FOR SHARE, INSERT entry, COMMIT (SD-13)
        W-->>CW: 201
        DB-->>D: FOR UPDATE granted
        D->>DB: delete counters, DELETE user, the cascade also removes the new entry, COMMIT
    end
    Note over W,D: Without the user lock first (C-2), this race deadlocked on PostgreSQL 16 (scope v0.7 §2.2 evidence)
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–5 | Deletion first: the write waits, finds no user, 401 | SEC-DATA-07 | C-2; D3 DP-15A; OD-9 (N-4) |
| 7–12 | Write first: it commits, then the cascade removes it | FR-AUTH-08, SEC-DATA-07 | C-2; ADR-0017 |

Tests: T-LOCK-1 to T-LOCK-4 and T-LOCK-7 (deletion against each kind of write; the deleted-user response is 401, OD-9), T-LOCK-5 (two writes by the same user do not block each other), T-LOCK-6 (reset completion against deletion). The evidence is from a minimal schema; U-3 assigns the re-run on the real schema to Phase 3.

---

### SD-13: Create a transaction

**Purpose.** The ordinary write lock order: user `FOR KEY SHARE` (C-2), category `FOR KEY SHARE` (C-3), account `FOR SHARE` (DP-09, MD-2), then the insert.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant R as transactions.router
    participant CU as auth.current_user
    participant S as transactions.service
    participant CS as categories.service
    participant AS as accounts.service
    participant L as ledger
    participant CL as Clock
    participant DB as PostgreSQL

    C->>R: create transaction: account_id, type, amount as string, date, category_id, description, notes (Bearer)
    rect rgb(225, 236, 252)
    Note over CU,DB: One transaction. Autobegins at current_user. Ends with the helper commit or rollback.
    R->>CU: current_user (SD-01)
    CU->>DB: SELECT user by sub (plain read)
    R->>R: schema: Money string, at most 2 decimals, positive, at most 999,999,999,999.99, type income or expense, description at most 255, notes at most 2,000
    alt schema fails
        R-->>C: 422
    end
    R->>S: create(ctx, data)
    Note over S: enter core.db helper
    S->>DB: SELECT user FOR KEY SHARE [C-2]
    alt zero rows (user deleted concurrently)
        S-->>C: 401, nothing written [OD-9, N-4]
    end
    S->>CS: get usable category with lock
    CS->>DB: SELECT category by id, own or system, FOR KEY SHARE [C-3]
    alt not found (missing, another user's, or deleted concurrently)
        CS-->>S: not found
        S-->>C: category not found (code in D5)
    end
    S->>S: category type equals transaction type
    alt mismatch
        S-->>C: error (code in D5)
    end
    S->>AS: get account accepting entries
    AS->>DB: SELECT account by id and user FOR SHARE [DP-09, MD-2]
    alt not found
        S-->>C: not found (code in D5)
    else archived
        S-->>C: archived-account error (code in D5)
    end
    S->>CL: user's today from now and ctx.time_zone
    S->>S: date not later than the user's today
    alt future date
        S-->>C: error (code in D5)
    end
    S->>L: add income or expense entry, currency copied from the account
    L->>DB: INSERT ledger entry (composite foreign keys), flush
    S->>DB: COMMIT (helper exit)
    end
    S-->>R: created entry
    R-->>C: 201, amount as a two-decimal string with the currency
```

Any error exit above is raised inside the helper, which rolls back before the RFC 9457 response (SD-01). The order of the checks that need no lock (type and date) follows the D2 §7.3 example and does not affect correctness.

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–5 | Input and the Money contract | FR-TXN-01, 03, SEC-DATA-03 | D2 §4.3; ADR-0016 |
| 7–8 | User `FOR KEY SHARE` first; user gone gives 401 | — | C-2; OD-9 (N-4) |
| 9–14 | Category `FOR KEY SHARE` before the account; type match | FR-TXN-01, 02, FR-CAT-02 | C-3; D3 DP-03; ADR-0006 |
| 15–18 | Account `FOR SHARE`; must be the user's and active | FR-ACC-05, SEC-AUTHZ-01 | D3 DP-09, §11.2; MD-2; ADR-0006 |
| 19–21 | Date not later than the user's today | FR-TXN-08 | ADR-0011 (Clock, user's today) |
| 22–24 | Insert through the ledger, one commit | FR-TXN-01, 03, FR-ACC-08 | ADR-0008, ADR-0015, ADR-0020 r4–6; D3 DP-02, DP-03 |
| 25 | 201, money as a string | NFR-API-05 | D2 §4.3, §7.3 |

Tests: T-LOCK-1, T-LOCK-5, T-CAT-2, T-CAT-9, T-ACC-DEL-1.

---

### SD-14: Edit, move and delete a transaction

**Purpose.** MD-2 as corrected: an edit must **result** in an active account, moving out of an archived account is allowed, a move needs the same currency, and delete is always allowed with no account lock. C-3: a category lock only when the request sets the category. OD-1: the existing row is locked **last** and re-checked, so validation never uses stale state. OD-8: only the fields in the request are written.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant S as transactions.service
    participant CS as categories.service
    participant AS as accounts.service
    participant L as ledger
    participant CL as Clock
    participant DB as PostgreSQL

    Note over C,DB: SD-01 frame applies: current_user autobegins the transaction, schemas validate (422), the helper completes it
    alt Edit or move (any of amount, type, date, category, account, description, notes)
        C->>S: update transaction {id} with only the fields to change (PATCH semantics, exclude_unset)
        Note over S: enter core.db helper
        S->>DB: SELECT user FOR KEY SHARE [C-2]
        S->>L: load the entry by id and user, income or expense only (plain read)
        alt not found or another user's
            S-->>C: 404
        end
        S->>S: resulting values = stored values overlaid with the request fields
        opt request contains category_id (even the current value)
            S->>CS: SELECT category by id, own or system, FOR KEY SHARE [C-3]
            alt zero rows
                S-->>C: category not found (code in D5)
            end
        end
        S->>AS: SELECT RESULTING account by id and user FOR SHARE [MD-2] (a source account being left is not locked)
        alt resulting account not found
            S-->>C: not found (code in D5)
        end
        S->>L: SELECT entry by id and user FOR UPDATE, refresh the loaded object (lock taken LAST) [OD-1]
        alt zero rows (deleted concurrently)
            S-->>C: 404, nothing written
        end
        S->>S: re-check, against the initial read, each validation field the request did NOT supply [OD-1]
        Note over S,DB: account_id absent: the locked account must equal the initially read account.<br/>kind absent: the locked kind must equal the initially read kind.<br/>A field the request supplies is an intentional overwrite and is not compared.<br/>Currency must equal the resulting account's.
        alt a validation field not supplied by this request changed concurrently
            S-->>C: 409 concurrent modification (code in D5), nothing written, no automatic retry [OD-3]
        end
        S->>S: validate on locked state: resulting account active, same currency for a move, category type equals resulting kind
        alt resulting account archived (includes staying in an archived account)
            S-->>C: archived-account error (code in D5)
        else moved and the currency differs
            S-->>C: currency-mismatch error (code in D5)
        else category type differs from the resulting kind
            S-->>C: error (code in D5)
        end
        S->>CL: resulting date not later than the user's today
        S->>L: UPDATE entry by id and user, request fields only (ORM unit of work, never merge or full-row write) [OD-8]
        S->>DB: COMMIT
        S-->>C: 200 updated transaction
    else Delete
        C->>S: delete transaction {id}
        Note over S: enter core.db helper
        S->>DB: SELECT user FOR KEY SHARE [C-2]
        S->>L: DELETE entry by id and user, income or expense only (no account lock, archived accounts allowed)
        alt zero rows
            S-->>C: 404
        end
        S->>DB: COMMIT
        S-->>C: success (status in D5)
    end
    Note over S,DB: The category is deliberately NOT a re-checked field: a concurrent deletion may have reassigned it to a category of the same type, which keeps the row valid (T-CAT-3). Fields the request supplies, and all non-validation fields, follow last-writer-wins in v1.0 [OD-2].
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–2 | PATCH request; user lock first | FR-TXN-04 | C-2; OD-8 |
| 3–4 | Stored entry read without a lock, user-scoped; transfer legs excluded | FR-TXN-04, SEC-AUTHZ-01, 02 | ADR-0004; ADR-0006 |
| 5–7 | Category lock only when the request sets the category | FR-TXN-02 | C-3; OD-8 (a present field counts as set) |
| 8–9 | Resulting account `FOR SHARE` | FR-ACC-05 | MD-2; D3 DP-09 |
| 10–11 | Row locked last and refreshed; deleted concurrently gives 404 | FR-TXN-04 | OD-1; C-1 order unchanged |
| 12–13 | Validation fields not supplied by the request are compared with the initial read; a concurrent change gives 409 with nothing written, no retry | FR-ACC-05, 08, FR-TXN-02 | OD-1, OD-3 |
| 14–17 | Validation on the locked state: active, same currency, type | FR-ACC-05, 08, FR-TXN-02; CR-1 | MD-2 (corrected); D3 DP-02, DP-03 |
| 18 | Date rule as for create | FR-TXN-08 | MD-2; ADR-0011 |
| 19–21 | Changed columns only, one commit | FR-TXN-04, FR-ACC-08 | ADR-0003; ADR-0020 r4; OD-2, OD-8 |
| 22–27 | Delete always allowed, no account lock | FR-TXN-04, FR-ACC-08; CR-1 | MD-2; C-2 |

**Validation-field conflicts versus explicit overwrites (OD-1, OD-2).** The validation fields are `account_id` and `kind`: the account lock, the archived and currency checks and the category-type check are decided from them.

| Request | Concurrent committed change | Outcome |
|---|---|---|
| Does **not** supply `account_id` | Another request moved the entry | **409**, nothing written. The account checked at step 8 is no longer the entry's account. |
| Does **not** supply `kind` | Another request changed the kind | **409**, nothing written. The category-type check used the old kind. |
| **Supplies** `account_id` | Another request moved the entry | **Intentional overwrite:** the requested account wins. It was locked and validated at step 8 and step 14 on the current state. |
| **Supplies** `kind` (with a matching category) | Another request changed the kind | **Intentional overwrite:** the requested kind wins, validated against the locked category. |
| Any request | Another request changed a non-validation field (amount, date, description, notes) or the category | No conflict. Changed-columns-only updates merge different fields; the same field is last-writer-wins (OD-2, OD-8). A concurrent category **reassignment** keeps the type, so it is not a conflict. |

Tests: T-LOCK-1, T-CAT-1 to T-CAT-3, T-EDIT-1 to T-EDIT-9, T-UPD-1, T-UPD-2, the CR-1 acceptance criteria (scope §4).

---

### SD-15: Create a transfer

**Purpose.** A transfer as two ledger legs in one transaction, with both accounts locked `FOR SHARE` in ascending `id` order.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant S as transfers.service
    participant AS as accounts.service
    participant L as ledger
    participant CL as Clock
    participant DB as PostgreSQL

    Note over C,DB: SD-01 frame applies (current_user, schema with Money strings, helper)
    C->>S: create transfer: from_account_id, to_account_id, amount, date, description
    Note over S: enter core.db helper
    S->>DB: SELECT user FOR KEY SHARE [C-2]
    S->>S: from and to accounts differ
    alt same account
        S-->>C: error (code in D5), database CHECK as backstop
    end
    S->>AS: SELECT lower-id account by id and user FOR SHARE [DP-09, OD-5]
    S->>AS: SELECT higher-id account by id and user FOR SHARE, separate statement [OD-5]
    alt either not found
        S-->>C: not found (code in D5)
    else either archived
        S-->>C: archived-account error (code in D5)
    else currencies differ
        S-->>C: currency-mismatch error (code in D5)
    end
    S->>CL: date not later than the user's today
    S->>L: INSERT transfer header with the shared currency
    L->>DB: INSERT transfer_out leg in the source account, INSERT transfer_in leg in the destination, same amount and date
    S->>DB: COMMIT
    S-->>C: 201 transfer (leg exposure in the API: D2 Q-02, D5)
    Note over S,DB: Two transfers in opposite directions lock the same two accounts in the same order, so they cannot deadlock (D3 §11.2)
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–2 | Input; user lock first | FR-TRF-01, 07 | C-2 |
| 3–4 | Different accounts | FR-TRF-03 | D3 §5.4 (CHECK) |
| 5–9 | Both accounts `FOR SHARE`, one statement each, ascending id; own, active, same currency | FR-TRF-03, FR-ACC-05 | D3 DP-09, §11.2, DP-02; MD-2; OD-5 |
| 10 | Date rule | FR-TRF-07 | ADR-0011 |
| 11–13 | Header and two legs atomically, legs not income or expense | FR-TRF-02, 04, FR-ACC-08 | ADR-0004; ADR-0015; D3 DP-01, DP-14, §5.4 |
| 14 | Response | FR-TRF-01 | D2 Q-02 (D5) |

Tests: T-LOCK-4; T-TRF-L1, T-TRF-L2; AC-06 and the leg-consistency test (D3 §5.4).

---

### SD-16: Edit and delete a transfer

**Purpose.** MD-3: only amount, date and description can change, header and both legs together; both accounts must be active (MD-2). OD-4: the header is locked after both accounts, and the writes always go header, out leg, in leg, each affecting exactly one row. Delete is always allowed.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant S as transfers.service
    participant AS as accounts.service
    participant L as ledger
    participant CL as Clock
    participant DB as PostgreSQL

    Note over C,DB: SD-01 frame applies. The update schema accepts only amount, date and description (any other field gives 422).
    alt Edit
        C->>S: update transfer {id}: amount, date, description
        Note over S: enter core.db helper
        S->>DB: SELECT user FOR KEY SHARE [C-2]
        S->>DB: SELECT transfer by id and user (plain read, the two account ids are immutable)
        alt not found or another user's
            S-->>C: 404
        end
        S->>AS: SELECT lower-id account by id and user FOR SHARE [DP-09, OD-5]
        S->>AS: SELECT higher-id account by id and user FOR SHARE, separate statement [OD-5]
        alt either account archived
            S-->>C: archived-account error (code in D5)
        end
        S->>DB: SELECT transfer header by id and user FOR UPDATE (after both accounts) [OD-4]
        alt zero rows (deleted concurrently)
            S-->>C: 404, nothing written
        end
        S->>CL: new date not later than the user's today, amount rules
        S->>DB: 1. UPDATE transfer header (amount, date, description)
        L->>DB: 2. UPDATE the transfer_out leg (amount, date)
        L->>DB: 3. UPDATE the transfer_in leg (amount, date)
        alt any of the three statements affected other than one row
            S->>DB: ROLLBACK (helper)
            S-->>C: 500 generic (invariant breach, logged)
        end
        S->>DB: COMMIT
        S-->>C: 200 updated transfer
    else Delete
        C->>S: delete transfer {id}
        Note over S: enter core.db helper
        S->>DB: SELECT user FOR KEY SHARE [C-2]
        S->>DB: DELETE transfer by id and user, both legs removed by ON DELETE CASCADE (no account lock)
        alt zero rows
            S-->>C: 404
        end
        S->>DB: COMMIT
        S-->>C: success (status in D5)
    end
    Note over S,DB: Edits and deletes of one transfer serialise on the header row. Without the header lock and the fixed leg order, two edits deadlocked on PostgreSQL 16 (decision report, T1b).
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–2 | Edit of amount, date and description only; user lock first | FR-TRF-05 | MD-3; C-2 |
| 3–4 | Stored transfer read, user-scoped; account ids immutable | FR-TRF-05, SEC-AUTHZ-02 | MD-3; ADR-0006 |
| 5–7 | Both accounts `FOR SHARE`, one statement each, ascending id; both active | FR-ACC-05 | MD-2; D3 DP-09; OD-5 |
| 8–9 | Header locked after the accounts; concurrent delete gives 404 | FR-TRF-05 | OD-4 |
| 10 | Date and amount rules | FR-TRF-07 | MD-3 (creation rules apply) |
| 11–14 | Header, out leg, in leg in fixed order, each exactly one row | FR-TRF-02, 05, FR-ACC-08 | OD-4; MD-3; D3 DP-14, §5.4; ADR-0004 |
| 16–17 | One commit | FR-TRF-05 | ADR-0020 r4 |
| 18–23 | Delete always allowed; legs cascade | FR-TRF-05; CR-1 | MD-2; D3 §5.4; C-2 |

Tests: T-LOCK-4, T-TRF-E1 to T-TRF-E4, T-TRF-L1, the CR-1 acceptance criteria.

---

### SD-17: Archive versus a concurrent write; account deletion

**Purpose.** (a) How the account `FOR SHARE` lock of DP-09 keeps FR-ACC-05 true when an archive races a write. (b) Account deletion with its account `FOR UPDATE` lock (OD-7), an authoritative in-use check and the database backstop.

**SD-17a: archive racing a transaction create**

```mermaid
sequenceDiagram
    autonumber
    participant CA as Client (archive)
    participant AR as accounts.service
    participant DB as PostgreSQL
    participant TS as transactions.service
    participant CW as Client (create transaction)

    alt Order 1: the archive updates the account first
        AR->>DB: SELECT user FOR KEY SHARE [C-2]
        TS->>DB: SELECT user FOR KEY SHARE [C-2] (compatible, no wait)
        AR->>DB: UPDATE account SET archived_at by id and user (row lock conflicts with FOR SHARE)
        TS->>DB: category FOR KEY SHARE, then SELECT account FOR SHARE waits
        AR->>DB: COMMIT
        AR-->>CA: success (status in D5)
        DB-->>TS: lock granted, the row now shows archived_at (READ COMMITTED)
        TS->>DB: ROLLBACK (helper)
        TS-->>CW: archived-account error (code in D5)
    else Order 2: the write locks the account first
        TS->>DB: user FOR KEY SHARE, category FOR KEY SHARE, SELECT account FOR SHARE (active)
        AR->>DB: user FOR KEY SHARE, UPDATE account SET archived_at waits
        TS->>DB: INSERT entry, COMMIT
        TS-->>CW: 201
        DB-->>AR: UPDATE proceeds
        AR->>DB: COMMIT
        AR-->>CA: success, the entry stays in the archived account's history
    end
    Note over CA,CW: Unarchive, rename and currency change update the same row and serialise the same way (D3 §11.2)
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–8 | Archive first: the waiting write sees the archived state and fails | FR-ACC-03, 05 | D3 DP-09, §11.2; C-2 |
| 10–14 | Write first: the archive waits; history kept | FR-ACC-03, 05 | D3 DP-09; C-2 |

**SD-17b: account deletion**

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant AS as accounts.service
    participant L as ledger
    participant DB as PostgreSQL
    participant TS as transactions.service (concurrent create or move-in)

    Note over C,DB: SD-01 frame applies (current_user, schema, helper)
    C->>AS: delete account {id}
    AS->>DB: SELECT user FOR KEY SHARE [C-2]
    alt a concurrent create or move-in already holds the account FOR SHARE
        AS->>DB: SELECT account by id and user FOR UPDATE waits until that write commits [OD-7]
    else no concurrent write
        AS->>DB: SELECT account by id and user FOR UPDATE [OD-7, proposed DP-16]
    end
    alt zero rows (missing or another user's)
        AS-->>C: 404
    end
    Note over AS,DB: While FOR UPDATE is held, no entry, transfer or move-in can reach the account, because each of them needs FOR SHARE on it (DP-09)
    AS->>L: does the account have entries or transfers? (authoritative under the lock)
    alt it has (including one committed by the write that was waited for)
        AS-->>C: 409, archive instead (code in D5)
    end
    AS->>DB: DELETE account by id and user (NO ACTION foreign keys remain the backstop)
    AS->>DB: COMMIT
    AS-->>C: success (status in D5)
    opt a write that arrived after the lock
        TS->>DB: SELECT account FOR SHARE waits, then finds zero rows
        TS-->>TS: not found (code in D5), nothing written
    end
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–2 | User lock first | FR-ACC-06 | C-2 |
| 3–5 | Account `FOR UPDATE`, requester-scoped; waits for in-flight writes | FR-ACC-06, SEC-AUTHZ-02 | OD-7 (proposed D3 DP-16); ADR-0006 |
| 6–7 | In-use check under the lock gives a clean 409, never a raw constraint error | FR-ACC-06 | OD-7; D3 §7.2 (T-DEL-3 backstop) |
| 8–10 | Delete and commit | FR-ACC-06 | D3 §7.2; ADR-0020 r4 |
| 11 | A later write finds no account | FR-ACC-06 | D3 §11.1; DP-09 |

Tests: T-LOCK-3; T-DEL-3 (D3 §7.2); T-ACC-DEL-1; T-EDIT-5.

---

### SD-18: Delete a category with reassignment, with racing edits and a racing deletion

**Purpose.** (a) The C-3 flow: same-category rejection before any category lock, one requester-scoped lock statement per category in ascending `id` order (OD-6), the mandatory five-point re-check, then the ADR-0018 reassigners. (b) The races that C-3 resolves, with the edit flow of OD-1.

**SD-18a: deletion**

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant S as categories.service
    participant DB as PostgreSQL
    participant LR as ledger reassigner
    participant BR as budgets reassigner

    Note over C,DB: SD-01 frame applies (current_user, schema, helper). Request shape in D5.
    C->>S: delete category X, optionally with replacement Y
    Note over S: enter core.db helper
    S->>DB: SELECT user FOR KEY SHARE [C-2]
    alt no replacement supplied
        S->>DB: SELECT X WHERE id = X AND user_id = requester FOR UPDATE [DP-15B, OD-6]
        alt not found
            S-->>C: 404
        end
        S->>LR: is X in use?
        S->>BR: is X in use?
        alt in use
            S-->>C: replacement required (code in D5)
        end
        S->>DB: DELETE X, COMMIT
        S-->>C: success (status in D5)
    else replacement Y supplied
        S->>S: Y equals X?
        alt same id
            S-->>C: domain error (code in D5), no category lock taken, nothing changed
        end
        S->>S: order X and Y by ascending id
        S->>DB: lock the LOWER id, single-row statement: X FOR UPDATE WHERE user_id = requester, or Y FOR KEY SHARE WHERE user_id = requester OR system [OD-6]
        S->>DB: lock the HIGHER id, separate single-row statement, same rule (never one multi-row statement). A 0-row result still takes its turn.
        Note over S,DB: A system category or another user's category is never locked FOR UPDATE, and another user's category is never locked at all [OD-6]
        S->>S: mandatory re-check under both locks, before any reassignment
        alt X missing or not owned by the requester
            S-->>C: domain error (code in D5)
        else Y missing
            S-->>C: domain error (code in D5)
        else Y neither the requester's own nor a system category
            S-->>C: domain error (code in D5)
        else types differ
            S-->>C: domain error (code in D5)
        else Y equals X
            S-->>C: domain error (code in D5)
        end
        Note over S,DB: Every failure above rolls back with no ledger entry, budget or category modified
        S->>LR: reassign ledger entries from X to Y
        LR->>DB: UPDATE entries SET category Y WHERE category X and user
        S->>BR: reassign budgets from X to Y
        BR->>DB: UPDATE budgets SET category Y WHERE category X and user
        alt duplicate budget for the same category, month and currency
            BR-->>S: Conflict
            S-->>C: 409, everything rolled back
        end
        S->>DB: DELETE X
        S->>DB: COMMIT
        S-->>C: success (status in D5)
    end
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–2 | User lock first | FR-CAT-03 | C-2 |
| 3–8 | Deletion without a replacement: requester-scoped lock, locked in-use check | FR-CAT-02, 03, 05 | D3 DP-15B; ADR-0018 item 1; OD-6 |
| 10–11 | Same-category rejection before any category lock | FR-CAT-05 | C-3 step 1; T-CAT-10 |
| 12–14 | One requester-scoped statement per row, ascending id, deleted `FOR UPDATE`, replacement `FOR KEY SHARE` | FR-CAT-02, 05, SEC-AUTHZ-01 | C-3 step 2 (refines DP-15B) as clarified by OD-6; T-CAT-12, T-CAT-13 |
| 15–20 | Five-point re-check; domain errors; nothing modified | FR-CAT-02, 05 | C-3 step 3; ADR-0018 item 4; T-CAT-11 |
| 21–25 | Reassigners: entries, then budgets; budget conflict rolls back | FR-CAT-05, FR-BUD-02 | ADR-0018 items 2–4; C-3 step 4; D3 §11.3 |
| 27–29 | Delete and commit | FR-CAT-03, 05 | C-3 step 5; D3 §11.3 (d) |

**SD-18b: racing operations**

```mermaid
sequenceDiagram
    autonumber
    participant D1 as Deletion 1 (categories.service)
    participant D2 as Deletion 2 (categories.service)
    participant DB as PostgreSQL
    participant E as Edit (transactions or budgets service)

    Note over D1,E: Category ids: X is lower than Y
    alt Race 1: deletion X to Y racing deletion Y to X (CD-5)
        D1->>DB: lock X FOR UPDATE (lower id)
        D2->>DB: lock X FOR KEY SHARE (lower id first) waits
        D1->>DB: lock Y FOR KEY SHARE, re-check passes, reassign, DELETE X, COMMIT
        DB-->>D2: wait ends, zero rows for X
        D2->>DB: lock Y FOR UPDATE, re-check: replacement X missing
        D2->>DB: ROLLBACK, domain error, nothing modified
        Note over D1,D2: No deadlock. Before C-3 this race deadlocked on PostgreSQL 16.
    else Race 2: deletion of X first, then an edit or create that sets category X (CD-1b, CD-1c)
        D1->>DB: user FOR KEY SHARE, lock X FOR UPDATE, reassigning
        E->>DB: user FOR KEY SHARE, then SELECT X FOR KEY SHARE waits [C-3]
        D1->>DB: DELETE X, COMMIT
        DB-->>E: zero rows for X
        E->>DB: ROLLBACK, "category not found", never a raw foreign-key error
    else Race 3: an edit that keeps category X (amount only) racing deletion of X (CD-2)
        E->>DB: user FOR KEY SHARE, no category lock, account FOR SHARE, entry FOR UPDATE (last), re-check passes, UPDATE amount only [OD-1, OD-8]
        D1->>DB: lock X FOR UPDATE, reassign UPDATE on that entry waits for its row lock
        E->>DB: COMMIT
        D1->>DB: re-evaluates the row (still X), sets Y, DELETE X, COMMIT
        Note over D1,E: Final state: new amount and category Y. In the reverse order the edit waits on its row lock, the re-check passes (category is not re-checked), and only amount is written. Same result.
    end
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–6 | Mutual deletions: no deadlock, the loser fails its re-check | FR-CAT-05 | C-3 steps 2–3; T-CAT-7 (T-CAT-8 for chains) |
| 7–11 | Write setting the category being deleted: clean "category not found" | FR-CAT-05, FR-TXN-02, FR-BUD-02 | C-3 (writes setting a category); T-CAT-2, T-CAT-5 |
| 12–15 | Edit keeping the category: both succeed, entry reassigned | FR-CAT-05, FR-TXN-04 | C-3 (edits that keep their category); OD-1, OD-8; T-CAT-3, T-CAT-6, T-EDIT-3, T-UPD-2 |

Tests: T-CAT-1 to T-CAT-13; T-LOCK-2; T-EDIT-3, T-EDIT-4; evidence CD-1 to CD-7 (scope v0.7 §2.2a) and the decision report. U-3: re-run on the real schema in Phase 3.

---

### SD-19: Dashboard

**Purpose.** A multi-statement, read-only request: no helper, no commit, three sections grouped by currency, each following its own FR-REP-00 rule, and the aggregate range check of DQ-08.

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant R as reports.router
    participant CU as auth.current_user
    participant S as reports.service
    participant Q as reports.queries
    participant CL as Clock
    participant DB as PostgreSQL

    C->>R: get dashboard (Bearer)
    rect rgb(225, 236, 252)
    Note over CU,DB: Read-only transaction. Autobegins at current_user, READ COMMITTED. No helper. Rolled back at Session close.
    R->>CU: current_user (SD-01)
    CU->>DB: SELECT user by sub
    R->>S: dashboard(ctx)
    S->>CL: now, user's today in ctx.time_zone, so the current month
    S->>Q: month summary: income and expense totals per currency, kinds income and expense only
    Q->>DB: SUM over ledger entries of the user in the month, grouped by currency
    S->>Q: account balances: opening balance plus signed sum of all kinds, per account and per-currency totals
    Q->>DB: balance query, archived accounts included
    S->>Q: budget status for the current month
    Q->>DB: budgets of the month with SUM of expenses in the category, month and budget currency
    S->>S: net, remaining, percentage used, flag on_track below 80, warning 80 to 100, exceeded above 100
    S->>S: every aggregate within plus or minus 999,999,999,999,999,999.99
    alt an aggregate outside the range
        S-->>C: controlled error (status and code in D5 and D6, D3 F-04)
    end
    S-->>R: three sections, grouped by currency, each labelled as performance or balance
    R-->>C: 200, money as two-decimal strings with currency [OPEN: D3 F-05 output type]
    R->>DB: Session close: rollback, nothing to commit
    end
    Note over C,DB: Sections may reflect slightly different moments under concurrent writes by the same user (D2 assumption 8)
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–2 | Protected read; no helper | FR-REP-06 | ADR-0020 r7; ADR-0016 |
| 5 | Current month in the user's time zone | FR-REP-06 | ADR-0011 (Clock) |
| 6 | Performance figures exclude transfers and opening balances | FR-REP-00 (a), FR-REP-01, 05 | D3 §5.2; ADR-0010 |
| 8 | Balances include opening balances and transfers, archived accounts too | FR-REP-00 (b), FR-REP-04, FR-ACC-04, 05 | ADR-0003; D3 §5.2 |
| 10–12 | Budget spent, remaining, percentage and flag | FR-BUD-04, 05 | D3 §5.2 |
| 13–14 | Exact aggregates; controlled error outside the range | NFR-REL-03 | D3 §5.3, DQ-08, F-04 |
| 15 | Grouped by currency, no conversion | FR-REP-05, NFR-API-05 | D2 §4.3; D3 F-05 (open) |
| 17 | Read-only transaction rolled back at close | — | ADR-0020 r7; D2 assumption 8 |

Tests: T-AGG-1, T-AGG-2 (D3 §5.3).

---

## 5. Traceability summary

| ID | Requirements | Decisions shown | Tests referenced |
|---|---|---|---|
| SD-01 | NFR-API-04, NFR-OBS-01 to 03, SEC-AUTHZ-01, 02, SEC-DATA-03 | ADR-0005 r4–9, ADR-0006, 0009, 0016, 0020; D2 §4.3, §7.2 | — |
| SD-02 | FR-CUR-02, NFR-MNT-03, NFR-DEP-04, NFR-REL-06, PWD-05, 08; CR-2 (FR-CUR-05) | ADR-0005 r28, ADR-0011, 0012, 0018, 0022; MD-5 with R-1; OD-9 (N-11) | — |
| SD-03 | FR-AUTH-01, 02, PWD-01 to 07, SEC-AUTHZ-04; CR-2 (FR-AUTH-12) | ADR-0022 item 1; D3 DQ-02, 03, 04; MD-5 with R-3; OD-9 (N-1) | CR-2 acceptance criteria |
| SD-04 | FR-AUTH-03, SEC-AUTH-01, 04, 05 | ADR-0005 r25, ADR-0020 r9, ADR-0021 S1, ADR-0022; C-1; OD-9 (N-2) | ADR-0021 item 8 |
| SD-05 | FR-AUTH-07, SEC-AUTH-03 | ADR-0005 r22, 24, 25; C-1; MD-1 | T-LOCK-6 (related) |
| SD-06 | FR-AUTH-04, SEC-AUTH-03 | ADR-0005 r10–18; D3 DP-07; C-1; OD-9 (N-12) | — |
| SD-07 | SEC-AUTH-03 | ADR-0005 r19–21, ADR-0021 item 4 | ADR-0021 C1–C6 |
| SD-08 | FR-AUTH-05 | ADR-0005 r3, 8, 23; D2 assumption 9; OD-9 (N-9) | — |
| SD-09 | FR-AUTH-02, 07; PWD-01 to 07 | ADR-0005 r24; D3 DP-08, DQ-06; C-1; MD-1; L-1 | MD-1 tests, T-LOCK-6 |
| SD-10 | FR-AUTH-09 (a)–(b), 11, SEC-AUTH-04, 06, 07 | ADR-0007, 0011, 0016 r7, 0020 r11, 0022; D3 DP-08; MD-4; C-1; OD-9 (N-3, N-10) | — |
| SD-11 | FR-AUTH-09 (c), SEC-AUTH-04, 06 | ADR-0005 r24, ADR-0021 S2, ADR-0022; D3 §4.5, DP-08, DQ-06, DQ-09; C-1; MD-1; OD-9 (N-6) | MD-1 tests, T-LOCK-6 |
| SD-12 | FR-AUTH-08, SEC-DATA-07 | ADR-0017, ADR-0022 item 10; D3 §7.4, DP-15A; C-1; C-2; MD-1; L-1; OD-9 (N-4) | T-LOCK-1 to 7, T-DEL-1 |
| SD-13 | FR-TXN-01 to 03, 08, FR-ACC-05, 08 | ADR-0006, 0008, 0011, 0015, 0020; D3 DP-02, 03, 09; C-2; C-3; MD-2; OD-9 (N-4) | T-LOCK-1, 5, T-CAT-2, 9, T-ACC-DEL-1 |
| SD-14 | FR-TXN-04, FR-ACC-05, 08; CR-1 | as SD-13; MD-2 as corrected; C-3; OD-1, OD-2, OD-3, OD-8 | T-LOCK-1, T-CAT-1 to 3, T-EDIT-1 to 9, T-UPD-1, 2, CR-1 criteria |
| SD-15 | FR-TRF-01 to 04, 07 | ADR-0004, 0015; D3 DP-02, 09, 14; C-2; OD-5 | T-LOCK-4, T-TRF-L1, L2 |
| SD-16 | FR-TRF-02, 05, 07, FR-ACC-05 | ADR-0004; D3 DP-14; C-2; MD-2; MD-3; OD-4, OD-5 | T-LOCK-4, T-TRF-E1 to E4, T-TRF-L1, CR-1 criteria |
| SD-17 | FR-ACC-03, 05, 06 | D3 DP-09, §7.2, §11.1; C-2; OD-7 (proposed DP-16) | T-LOCK-3, T-DEL-3, T-ACC-DEL-1, T-EDIT-5 |
| SD-18 | FR-CAT-02, 05, FR-BUD-02 | ADR-0018; D3 §11.3, DP-15B; C-2; C-3; OD-1, OD-6, OD-8 | T-CAT-1 to 13, T-LOCK-2, T-EDIT-3, 4, T-UPD-2 |
| SD-19 | FR-REP-00, 04 to 06, FR-BUD-04, 05 | ADR-0003, 0010, 0011; D2 assumption 8; D3 §5.2, §5.3 | T-AGG-1, 2 |

The requirement and decision columns contain every entry of the scope v0.7 §5 table. Additional references come from scope v0.7 sections 2.1 to 2.8 (for example L-1) and from the owner decisions OD-1 to OD-9 (section 6.1). New test IDs (T-EDIT, T-TRF-E, T-TRF-L, T-ACC-DEL, T-CAT-13, T-UPD) are defined in section 6.4 and are inputs to D8.

---

## 6. Decisions, proposed document changes and open items

No approved document or ADR has been changed, and no ADR has been created. D4 v0.1 is kept unchanged in `04-runtime-scenarios.md`.

### 6.1 Owner decisions applied in v0.2 (approved 2026-12-13)

The investigation, evidence and alternatives are in `04-runtime-scenarios-v0.2-decision-report.md`. The owner approved all nine decisions of its section 4, with the clarifications marked "Owner clarification".

| ID | v0.1 item | Decision | Diagrams |
|---|---|---|---|
| OD-1 | N-5 | Transaction edits keep the C-1 order (user, category if the request sets one, resulting account) and then lock the existing row `FOR UPDATE` **last** and refresh it. **Owner clarification:** if `account_id` is absent from the request, the locked row's account must equal the account from the initial read; if `kind` is absent, the locked row's kind must equal the kind from the initial read; a field the request supplies may intentionally replace the current value and is not compared. A concurrent change to a validation field the request did not supply gives 409 with nothing written. The resulting currency must equal the resulting account's. The category is not a re-checked field, because a concurrent reassignment keeps the type. | SD-14, SD-18b |
| OD-2 | N-5 | Two concurrent edits of the same field: last writer wins in v1.0. **Owner clarification:** optimistic concurrency with ETag / `If-Match` is kept as a possible future improvement for D5. | SD-14 |
| OD-3 | N-5 | A failed re-check returns 409 (code in D5) with nothing written. No automatic retry inside the server. | SD-14 |
| OD-4 | N-5 | Transfer edits lock the transfer header `FOR UPDATE` after both accounts. They then write header, out leg, in leg, in that order, and each statement must affect exactly one row. | SD-16 |
| OD-5 | N-7 | Transfer create and edit lock the two accounts with separate single-row `FOR SHARE` statements in ascending `id` order. | SD-15, SD-16 |
| OD-6 | N-8 (a) | Category deletion: the deleted category is locked with `WHERE id = :x AND user_id = :requester FOR UPDATE`, the replacement with `WHERE id = :y AND (user_id = :requester OR user_id IS NULL) FOR KEY SHARE`. The order, one statement per row and the five-point re-check are unchanged. | SD-18a |
| OD-7 | N-8 (b) | Account deletion locks the account `FOR UPDATE` (requester-scoped) after the user lock and before the in-use check. Proposed as D3 DP-16. | SD-17b |
| OD-8 | N-13 | Changed-columns-only updates: PATCH semantics (`exclude_unset`); a field present in the request counts as set; the row is re-read under its lock with `populate_existing`; writes through the ORM unit of work or a Core `update()` built from the same changes; `session.merge` and full-row writes forbidden. Enforced by a SQL-capture test and the concurrency tests. | SD-14, SD-18b |
| OD-9 | N-1 to N-4, N-6, N-9 to N-12 | See the table below. **Owner clarification for N-11:** D6 states that liveness does not require PostgreSQL, while readiness reflects database availability; the breached-password list must be loaded and validated at startup. | SD-02, 03, 04, 06, 08, 10, 11, 12b, 13 |

| Item | Decision (OD-9) |
|---|---|
| N-1 | Registration hashes the password before its first SQL statement; no uniqueness pre-check (the unique index gives 409). |
| N-2 | A sign-in whose hash changed between verification and the `FOR SHARE` lock returns the generic 401 and is **not** counted by S1. |
| N-3 | The reset task rolls back and ends if the user is gone (safe log event: request ID and reason only). It commits the token **before** sending. |
| N-4 | A write whose user-row lock returns 0 rows returns 401, the same body as `current_user` finding no user. |
| N-6 | The reset-completion schema checks only shape; schema rejections are not counted. The password policy runs in the service, so a policy failure is counted (D3 §4.5 rule (d)). |
| N-9 | Sign-out returns the same success response for every presented token. If the token row exists in any state, its family is locked and revoked. |
| N-10 | Follow ADR-0016 r7: the router schedules the reset task after the service commit. MD-4 steps 5 and 6 are not an execution order. |
| N-11 | No database connection is required at startup; liveness does not require PostgreSQL; readiness reflects database availability. The PWD-05 list is loaded and validated at startup, otherwise startup fails. |
| N-12 | A family row that disappears between the token lookup and the family lock gives 401, nothing written. |

### 6.2 Proposed changes to approved documents (for owner approval; not applied)

| Document | Section | Proposed change | Source |
|---|---|---|---|
| D4 scope v0.7 | §2.1 C-1, lock order step 3(c) | "An edit locks the existing row `FOR UPDATE` last, re-reads it and re-checks the fields its validation used. A transfer edit locks the header before its legs and writes header, out leg, in leg. Multi-row account locks use one statement per row in ascending `id`." | OD-1, OD-4, OD-5 |
| D4 scope v0.7 | §2.2a C-3 step 2 | Add the requester-scoped predicates of OD-6. | OD-6 |
| D4 scope v0.7 | §2.4 MD-2 (locks), §2.5 MD-3 | Add the row lock and re-check (MD-2); the header lock and fixed write order (MD-3). | OD-1, OD-4 |
| D4 scope v0.7 | §2.6 MD-4 | Note that steps 5 and 6 are not an execution order; the router schedules after the commit (ADR-0016 r7). | OD-9 (N-10) |
| D3 v0.7 | DP-09, §11.2 | Edits lock the resulting account, then the row last with a re-check; transfers lock the header after the accounts; each account locked by its own statement in ascending `id`. | OD-1, OD-4, OD-5 |
| D3 v0.7 | New **DP-16**; §7.2, §11.2 | Account deletion locks the account `FOR UPDATE` before its in-use check; the `NO ACTION` foreign keys stay as backstop (T-DEL-3). | OD-7 |
| D3 v0.7 | DP-15B, §11.3 | Requester-scoped lock statements and the other C-3 refinements (already identified in scope v0.7 §3). | OD-6 |
| D2 v0.6 | §6 `core.config` row | Startup validation also covers the PWD-05 blocklist file (present, versioned, not empty). | OD-9 (N-11) |
| D2 v0.6 | §7.2 health endpoint paragraph | Liveness does not require PostgreSQL; readiness reflects database availability (details in D6 and D7). | OD-9 (N-11) |
| Future ADR work (none created) | Lock-order ADR or ADR-0005 amendment | Global lock order including OD-1, OD-4, OD-5, OD-7; ADR-0005 r15 clarification for N-12; r25 clarification for N-2. | OD-1, 4, 5, 7, 9 |
| Future ADR work | ADR-0020 extension | Credential work outside transactions (MD-1) generalised to "no Argon2id while a transaction is open" (N-1); conflict without automatic retry (OD-3). | OD-3, OD-9 |
| Future ADR work | ADR-0018 clarification | Same-category rejection, requester-scoped per-row locks in ascending `id`, the five-point re-check. | C-3, OD-6 |
| Future ADR work | ADR-0011 clarification | Reset-request check/increment order (MD-4), task user lock (C-1), user-gone handling and commit-before-send (N-3), scheduling after the commit (N-10), startup validation of mapping, fallback (MD-5) and blocklist (N-11). | OD-9 |
| Future ADR work | ADR-0022 extension | `reset_complete_ip` scope (D3 F-06, unchanged). | D3 F-06 |
| SRS v0.3 | FR-ACC-05, FR-ACC-08, FR-AUTH-01, proposed FR-AUTH-12, FR-CUR-05 | CR-1 and CR-2 (scope v0.7 §4), unchanged and not applied. | Scope v0.7 |

### 6.3 Open items and who decides them

| Owner | Open item | Where shown |
|---|---|---|
| **D5** | Every status and error code written "code in D5", including: the 409 concurrent-modification code (OD-3); confirmation of 401 for a deleted user (N-4); the sign-out success status (N-9); the error for naming a system category or another user's category in a deletion (OD-6) | All diagrams |
| **D5** | Sign-out credential: refresh token only, or also an access token (D2 assumption 9) | SD-08 |
| **D5** | Optional ETag / `If-Match` optimistic concurrency (owner clarification to OD-2) | SD-14, SD-16 |
| **D5** | Reset-completion schema content: shape only, policy in the service (N-6) | SD-11 |
| **D5** | Suggestion endpoint path, schema and module; registration response | SD-03 |
| **D5** | Transfer legs in API responses (D2 Q-02) | SD-15 |
| **D5, D6** | Deadlock (40P01) error code and retry policy (scope U-2) | SD-01 |
| **D5, D6** | Aggregate-range error code (D3 F-04) | SD-19 |
| **D6** | Persistence rules and review checklist for changed-columns-only updates (OD-8) | SD-14, SD-18b |
| **D6** | Liveness without PostgreSQL, readiness with database availability; startup validation of the blocklist (owner clarification to OD-9) | SD-02 |
| **D6, D7** | Client IP through trusted proxies, IPv6 grouping, limit values (D3 F-08); health and readiness mechanism | SD-02, SD-11 |
| **D6** | Country-mapping edge cases (D3 F-02) | SD-03 |
| **D8** | Every test in section 6.4 plus T-LOCK-1 to 7, T-CAT-1 to 12, MD-1 tests, T-AGG-1, 2, T-DEL-1 to 4 | All lock diagrams |
| **Phase 3** | Re-run every concurrency test on the real D3 schema (scope U-3); system category UUIDs (D3 F-03) | SD-12 to SD-18 |
| **Owner (D2 change)** | D2 §4.3 Money range versus aggregate outputs (D3 F-05) | SD-19 |
| **Future ADR work** | Items listed in section 6.2 | — |

### 6.4 New tests from the v0.2 decisions (inputs to D8)

All run against real PostgreSQL with separate connections and forced interleavings, except T-UPD-1.

| ID | Test |
|---|---|
| T-EDIT-1 | Edit that does not supply `account_id` (amount only) racing a committed move of the same entry, with and without a later archive of the destination: 409, entry unchanged (validation-field conflict on the account). |
| T-EDIT-2 | Edit that supplies `category_id` but not `kind`, racing a committed kind change: 409, never a raw foreign-key error (validation-field conflict on the kind). |
| T-EDIT-3 | Edit keeping its category racing a category deletion, both orders: both succeed; the entry is reassigned and keeps the edited amount. |
| T-EDIT-4 | Edit whose request names the category being deleted: "category not found", no deadlock. |
| T-EDIT-5 | Move racing deletion of the source account, both orders: no deadlock; 409 or success. |
| T-EDIT-6 | Concurrent edits of **non-validation** fields (amount, date, description, notes) and of the category: different fields all persist; the same field is last-writer-wins; no error. |
| T-EDIT-7 | Edit racing delete of the same entry: 404, nothing written. |
| T-EDIT-8 | Edit that **supplies** `account_id` racing a committed move of the same entry: succeeds; the requested account wins after its lock and validation (intentional overwrite). The same for a supplied `kind` with a matching category racing a kind change. |
| T-EDIT-9 | Edit that supplies `kind` and `category_id` but not `account_id`, racing a committed move: 409 (a supplied field does not exempt the fields the request did not supply). |
| T-TRF-E1 | Two concurrent transfer edits: header and both legs end with one edit's values. |
| T-TRF-E2 | Transfer edit racing transfer delete: 404, no silent success. |
| T-TRF-E3 | Transfer edit racing an archive of either account: archived-account error when the archive commits first. |
| T-TRF-E4 | Statement log: header lock before legs; legs written out then in; each `UPDATE` affects one row. |
| T-TRF-L1 | Statement log: two single-row account lock statements in ascending `id`, for both directions (as T-CAT-12). |
| T-TRF-L2 | Stress: transfers in both directions mixed with archive and unarchive: no deadlock. |
| T-CAT-13 | Deletion naming a system category, and one naming another user's category: error, and a second connection can lock that row `NOWAIT` during the request. |
| T-ACC-DEL-1 | Account deletion racing a transaction create, a transfer create and a move-in, both orders: 409 or success, never a raw constraint error or a deadlock. |
| T-UPD-1 | Unit test per update use case: captured SQL `SET` list equals the request's changed columns. |
| T-UPD-2 | T-CAT-3, T-CAT-6 and T-EDIT-3 with the production persistence code. |

### 6.5 Known wording differences between approved documents and the approved scope

The diagrams follow scope v0.7 and the owner decisions where they refine an earlier document. Section 6.2 lists the proposed changes. In particular:
- D3 §11.4 and DP-08 describe the reset-token read as `FOR UPDATE` by hash in one transaction; SD-11 follows C-1 (unlocked lookup, then user, then token).
- D2 §7.4 describes password change and reset as one transaction and the reset-completion subject as unresolved; SD-09 and SD-11 follow MD-1 and D3 §4.5.
- ADR-0005 r22 orders only user and family locks; the diagrams follow C-1.
- D3 §11.3 locks only the deleted category; SD-18 follows C-3 with OD-6.
- D3 DP-09 does not mention the row lock or one statement per account; SD-14 to SD-16 follow OD-1, OD-4 and OD-5.
- D3 has no lock rule for account deletion; SD-17b follows OD-7.

---

## 7. Mermaid validation

**Tool:** `@mermaid-js/mermaid-cli` 11 (`mmdc`), run in the drafting container on 2026-12-13 for v0.2 (re-run in full after the OD-1 clarification). Every Mermaid block was extracted from this file and rendered on its own to SVG; changed blocks were also rendered to PNG.

**Checks:**
1. **Syntax:** every block parsed and rendered without error.
2. **Step numbers:** the number of `autonumber` labels in each rendered SVG was compared with the step numbers used in the traceability table under that block. All match. Table step numbers are generated from markers in the diagram source, so a renumbered diagram cannot leave a stale table.
3. **Visual review:** SD-14 and SD-17b (the most changed blocks) were inspected for layout, nesting and legibility, including the multi-line OD-1 note in SD-14.

| Block | Changed in v0.2 | Messages (numbered steps) | Syntax | Table step numbers versus render |
|---|---|---|---|---|
| SD-01 | no | 34 | Parsed and rendered | 34 of 34 match |
| SD-02 | yes | 22 | Parsed and rendered | 22 of 22 match |
| SD-03 | yes | 27 | Parsed and rendered | 27 of 27 match |
| SD-04 | yes | 25 | Parsed and rendered | 25 of 25 match |
| SD-05 | no | 19 | Parsed and rendered | 19 of 19 match |
| SD-06 | yes | 20 | Parsed and rendered | 20 of 20 match |
| SD-07a | no | 19 | Parsed and rendered | 19 of 19 match |
| SD-07b | no | 11 | Parsed and rendered | 11 of 11 match |
| SD-08 | yes | 9 | Parsed and rendered | 9 of 9 match |
| SD-09 | no | 22 | Parsed and rendered | 22 of 22 match |
| SD-10 | yes | 20 | Parsed and rendered | 20 of 20 match |
| SD-11 | yes | 30 | Parsed and rendered | 30 of 30 match |
| SD-12a | no | 19 | Parsed and rendered | 19 of 19 match |
| SD-12b | yes | 12 | Parsed and rendered | 12 of 12 match |
| SD-13 | yes | 26 | Parsed and rendered | 26 of 26 match |
| SD-14 | yes | 27 | Parsed and rendered | 27 of 27 match |
| SD-15 | yes | 14 | Parsed and rendered | 14 of 14 match |
| SD-16 | yes | 23 | Parsed and rendered | 23 of 23 match |
| SD-17a | no | 16 | Parsed and rendered | 16 of 16 match |
| SD-17b | yes | 12 | Parsed and rendered | 12 of 12 match |
| SD-18a | yes | 29 | Parsed and rendered | 29 of 29 match |
| SD-18b | yes | 15 | Parsed and rendered | 15 of 15 match |
| SD-19 | no | 17 | Parsed and rendered | 17 of 17 match |

**Result: 23 of 23 blocks valid, covering all 19 diagrams.**

---

## 8. Revision history

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-13 | First version: SD-01 to SD-19 drawn from the approved scope v0.7, with traceability tables, the open items N-1 to N-13 and the Mermaid validation record. Kept unchanged in `04-runtime-scenarios.md`. |
| 0.2 | 2026-12-13 | Applies the owner decisions OD-1 to OD-9 on N-1 to N-13 (decision report `04-runtime-scenarios-v0.2-decision-report.md`), with the owner's clarification of OD-1 (validation-field conflicts versus explicit overwrites, SD-14; T-EDIT-1, 2, 6 corrected; T-EDIT-8, 9 added). Changed diagrams: SD-02, 03, 04, 06, 08, 10, 11, 12b, 13, 14, 15, 16, 17b, 18a, 18b. Section 6 rewritten: decisions applied, proposed changes to approved documents, open items assigned to D5, D6, D7, D8, Phase 3, the owner or future ADR work, and new tests. All Mermaid blocks re-validated. Full diff: `diffs/04-runtime-scenarios-v0.1-to-v0.2.diff`. Approved by the owner on 2026-12-13 after the final independent review. |
