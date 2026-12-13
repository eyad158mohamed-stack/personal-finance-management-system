# D4: Runtime Scenarios (sequence diagrams)

| Field | Value |
|---|---|
| Document | D4, runtime scenarios: 19 Mermaid sequence diagrams (SD-01 to SD-19) |
| Phase | 2: System Architecture, deliverable D4 |
| Version | 0.1 (draft, awaiting owner review) |
| Status | **Draft.** The diagrams restate approved behaviour. Where the approved documents leave a detail open, the diagram marks it and section 5 records it. Nothing here changes an approved document or ADR, and no ADR is created. |
| Date | 2026-12-13 |
| Binding scope | `docs/architecture/04-runtime-scenarios-scope-v0.7.md` (approved 2026-12-13) |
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
- **Markers for open points:** `[OPEN: …]` in a diagram means the approved documents do not decide the detail. Every `OPEN` marker has an entry in section 5.
- **Decision references:**
  - ADR-nnnn r*k* = rule *k* of that ADR;
  - DP-*nn* and DQ-*nn* = D3 decisions;
  - C-1, C-2, C-3, MD-1 to MD-5, L-1, CR-1, CR-2 = decisions and change requests of the approved scope v0.7;
  - T-LOCK-*n*, T-CAT-*n* = concurrency tests of scope v0.7 (inputs to D8).

**Lock order (C-1) used in every diagram:** user row → auth rows (reset token, then token families; refresh tokens only after their family) → categories in ascending `id` → accounts in ascending `id` → existing rows changed by the operation. An operation takes only the locks it needs.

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
    alt any check fails (an invalid entry is never skipped or replaced)
        CFG-->>M: configuration error (secret values never logged)
        M-->>UV: abort
        UV-->>OP: process exits, no request is served
    end
    M->>CUR: build CurrencyRegistry
    M->>M: create system Clock and the configured EmailSender
    M->>DBM: create engine, connection pool and session factory [OPEN: N-11 startup database check]
    M->>CAT: register ledger and budgets reassigners (Protocol)
    M->>M: install middleware, exception handlers and routers
    UV-->>OP: ready, accepting requests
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
| 13 | Fail fast, nothing served | FR-CUR-02, NFR-MNT-03 | ADR-0005 r28; ADR-0011 |
| 16–18 | Cross-cutting services and the database layer | NFR-TST-06 | ADR-0011; ADR-0020 |
| 19 | Reassigner registration | FR-CAT-05 | ADR-0018 item 3 |
| 20–21 | Application ready | — | D2 §6 |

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
    Note over S,PW: No SQL has run yet, so no transaction is open [OPEN: N-1 placement of hashing in registration]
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
| 16 | Argon2id outside any transaction | SEC-AUTH-01 | N-1 (open) |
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
            S-->>C: 401 [OPEN: N-2 whether S1 also counts this]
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
| 18–20 | User `FOR SHARE`, hash re-check | SEC-AUTH-03 | ADR-0005 r25; C-1; N-2 (open) |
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
        S-->>C: 401 [OPEN: N-12 not stated by r15]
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
| 7–8 | Family lock; no user lock | SEC-AUTH-03 | ADR-0005 r13; C-1; N-12 (open) |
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
        S-->>C: response not defined, nothing changed [OPEN: N-9]
    end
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
| 4–5 | Lookup; unknown token | FR-AUTH-05 | N-9 (open) |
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
        R->>BT: schedule background task with user_id [OPEN: N-10 order versus MD-4]
    end
    R-->>C: 202, identical body for every email
    Note over BT: Runs after the response has been sent
    rect rgb(225, 236, 252)
    Note over BT,DB: Task transaction. Own Session from core.db, autobegins at the user lock, commits.
    BT->>DB: SELECT user by id FOR KEY SHARE [C-1 task lock]
    alt user row gone (deleted meanwhile)
        BT->>DB: ROLLBACK, no token, no email [OPEN: N-3]
    end
    BT->>BT: random token of at least 256 bits, SHA-256 hash, expires now + 30 minutes
    BT->>DB: upsert the user's reset-token row, replacing any previous one (one row per user)
    BT->>DB: COMMIT
    end
    rect rgb(226, 244, 228)
    Note over BT,LOG: Delivery outside any transaction [OPEN: N-3 commit before send]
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
| 11–13 | Router schedules the task; identical 202 | FR-AUTH-09 (a) | ADR-0011; ADR-0016 r7; N-10 (open) |
| 14–15 | Task Session; user `FOR KEY SHARE` | — | ADR-0020 r11; C-1; N-3 (open) |
| 16–18 | Token: random, hashed, 30 minutes, replaces the previous one | FR-AUTH-09 (b), SEC-AUTH-06 | ADR-0011; D3 DP-08, DQ-06 |
| 19–20 | Delivery through the backend; safe failure log | FR-AUTH-11, SEC-AUTH-07, NFR-OBS-02 | ADR-0011 rules 1, 2, 5; N-3 (open) |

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
    R->>R: schema validation (422 on failure, no counter involved) [OPEN: N-6]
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
| 1–4 | Input; client IP from trusted proxy handling | FR-AUTH-09 (c) | ADR-0012; D3 F-08 (open); N-6 (open) |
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
        W-->>CW: error [OPEN: N-4 response for a deleted user]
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
| 1–5 | Deletion first: the write waits, finds no user, fails cleanly | SEC-DATA-07 | C-2; D3 DP-15A; N-4 (open) |
| 7–12 | Write first: it commits, then the cascade removes it | FR-AUTH-08, SEC-DATA-07 | C-2; ADR-0017 |

Tests: T-LOCK-1 to T-LOCK-4 and T-LOCK-7 (deletion against each kind of write), T-LOCK-5 (two writes by the same user do not block each other), T-LOCK-6 (reset completion against deletion). The evidence is from a minimal schema; U-3 assigns the re-run on the real schema to Phase 3.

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
        S-->>C: error, nothing written [OPEN: N-4]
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
| 7–8 | User `FOR KEY SHARE` first | — | C-2; N-4 (open) |
| 9–14 | Category `FOR KEY SHARE` before the account; type match | FR-TXN-01, 02, FR-CAT-02 | C-3; D3 DP-03; ADR-0006 |
| 15–18 | Account `FOR SHARE`; must be the user's and active | FR-ACC-05, SEC-AUTHZ-01 | D3 DP-09, §11.2; MD-2; ADR-0006 |
| 19–21 | Date not later than the user's today | FR-TXN-08 | ADR-0011 (Clock, user's today) |
| 22–24 | Insert through the ledger, one commit | FR-TXN-01, 03, FR-ACC-08 | ADR-0008, ADR-0015, ADR-0020 r4–6; D3 DP-02, DP-03 |
| 25 | 201, money as a string | NFR-API-05 | D2 §4.3, §7.3 |

Tests: T-LOCK-1, T-LOCK-5, T-CAT-2, T-CAT-9.

---

### SD-14: Edit, move and delete a transaction

**Purpose.** MD-2 as corrected: an edit must **result** in an active account, moving out of an archived account is allowed, a move needs the same currency, and delete is always allowed with no account lock. C-3: a category lock only when the category changes.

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
    alt Edit or move (amount, type, date, category, account, description, notes)
        C->>S: update transaction {id} with the changed fields
        Note over S: enter core.db helper
        S->>DB: SELECT user FOR KEY SHARE [C-2]
        S->>L: load the entry by id and user, income or expense only (plain read) [OPEN: N-5]
        alt not found or another user's
            S-->>C: 404
        end
        S->>S: resulting values = stored values overlaid with the request
        opt category changes
            S->>CS: SELECT new category, own or system, FOR KEY SHARE [C-3]
            alt not found
                S-->>C: category not found (code in D5)
            end
        end
        S->>S: resulting category type equals resulting type
        S->>AS: SELECT RESULTING account by id and user FOR SHARE [MD-2] (a source account being left is not locked)
        alt resulting account not found
            S-->>C: not found (code in D5)
        else resulting account archived (includes staying in an archived account)
            S-->>C: archived-account error (code in D5)
        else moved and the currency differs from the transaction's
            S-->>C: currency-mismatch error (code in D5)
        end
        S->>CL: resulting date not later than the user's today
        S->>L: UPDATE entry by id and user, changed columns only (row lock taken by the UPDATE)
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
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–2 | Edit starts with the user lock | FR-TXN-04 | C-2 |
| 3–4 | Stored entry read, user-scoped; transfer legs excluded | FR-TXN-04, SEC-AUTHZ-01, 02 | ADR-0004; ADR-0006; N-5 (open) |
| 5–8 | Category lock only when the category changes; type rule | FR-TXN-02 | C-3; D3 DP-03 |
| 9–12 | Resulting account: own, active, same currency | FR-ACC-05, 08; CR-1 | MD-2 (corrected); D3 DP-02, DP-09 |
| 13 | Date rule as for create | FR-TXN-08 | MD-2 ("otherwise as for create"); ADR-0011 |
| 14–16 | Update and commit; balances follow (computed on read) | FR-TXN-04, FR-ACC-08 | ADR-0003; ADR-0020 r4; N-13 (changed columns only) |
| 17–22 | Delete always allowed, no account lock | FR-TXN-04, FR-ACC-08; CR-1 | MD-2; C-2 |

Tests: T-LOCK-1, T-CAT-1 to T-CAT-3, the CR-1 acceptance criteria (scope §4).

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
    S->>AS: SELECT lower-id account by id and user FOR SHARE [DP-09]
    S->>AS: SELECT higher-id account by id and user FOR SHARE, separate statement [OPEN: N-7]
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
| 5–9 | Both accounts `FOR SHARE`, ascending id; own, active, same currency | FR-TRF-03, FR-ACC-05 | D3 DP-09, §11.2, DP-02; MD-2; N-7 (open) |
| 10 | Date rule | FR-TRF-07 | ADR-0011 |
| 11–13 | Header and two legs atomically, legs not income or expense | FR-TRF-02, 04, FR-ACC-08 | ADR-0004; ADR-0015; D3 DP-01, DP-14, §5.4 |
| 14 | Response | FR-TRF-01 | D2 Q-02 (D5) |

Tests: T-LOCK-4; AC-06 and the leg-consistency test (D3 §5.4).

---

### SD-16: Edit and delete a transfer

**Purpose.** MD-3: only amount, date and description can change, header and both legs together; both accounts must be active (MD-2). Delete is always allowed.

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
        S->>DB: SELECT transfer by id and user (plain read) [OPEN: N-5]
        alt not found or another user's
            S-->>C: 404
        end
        S->>AS: SELECT both accounts FOR SHARE in ascending id, one statement each [DP-09, N-7]
        alt either account archived
            S-->>C: archived-account error (code in D5)
        end
        S->>CL: new date not later than the user's today
        S->>DB: UPDATE transfer header (amount, date, description)
        L->>DB: UPDATE the out leg and the in leg (amount, date)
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
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–4 | Edit of amount, date and description only; user lock; ownership | FR-TRF-05, SEC-AUTHZ-02 | MD-3; C-2; N-5 (open) |
| 5–6 | Both accounts active | FR-ACC-05 | MD-2; D3 DP-09; N-7 (open) |
| 7 | Date rule | FR-TRF-07 | MD-3 (creation rules apply) |
| 8–11 | Header and both legs in one transaction | FR-TRF-05, FR-ACC-08 | MD-3; D3 DP-14, §5.4; ADR-0004 |
| 12–17 | Delete always allowed; legs cascade | FR-TRF-05; CR-1 | MD-2; D3 §5.4; C-2 |

Tests: T-LOCK-4; the CR-1 acceptance criteria.

---

### SD-17: Archive versus a concurrent write; account deletion

**Purpose.** (a) How the account `FOR SHARE` lock of DP-09 keeps FR-ACC-05 true when an archive races a write. (b) Account deletion with its service check and the database backstop.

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
    participant TS as transactions.service (concurrent create)

    Note over C,DB: SD-01 frame applies (current_user, schema, helper)
    C->>AS: delete account {id}
    AS->>DB: SELECT user FOR KEY SHARE [C-2]
    AS->>DB: SELECT account by id and user (plain read) [OPEN: N-8 explicit account lock]
    alt not found or another user's
        AS-->>C: 404
    end
    AS->>L: does the account have entries or transfers?
    alt it has
        AS-->>C: 409, archive instead (code in D5)
    end
    AS->>DB: DELETE account by id and user
    alt a concurrent create holds the account FOR SHARE
        Note over DB: DELETE waits for the create to commit
        DB-->>AS: NO ACTION foreign key fails at the end of the statement (the new entry references the account)
        AS->>DB: ROLLBACK (helper maps the known constraint)
        AS-->>C: 409 (code in D5)
    else the delete runs first
        TS->>DB: SELECT account FOR SHARE waits, then finds zero rows
        TS-->>TS: not found (code in D5), nothing written
    end
    AS->>DB: COMMIT
    AS-->>C: success (status in D5)
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–4 | User lock, owned account | FR-ACC-06, SEC-AUTHZ-02 | C-2; ADR-0006; N-8 (open) |
| 5–6 | Service check first | FR-ACC-06 | D3 §7.2 (T-DEL-3) |
| 7–9 | Database backstop under a race | FR-ACC-06 | D3 §7.2 (NO ACTION), §11.1; ADR-0020 r4 (constraint mapping) |
| 11 | The racing create finds no account | FR-ACC-06 | D3 §11.1; DP-09 |
| 13–14 | Deletion committed | FR-ACC-06 | ADR-0020 r4 |

Tests: T-LOCK-3; T-DEL-3 (D3 §7.2).

---

### SD-18: Delete a category with reassignment, with racing edits and a racing deletion

**Purpose.** (a) The C-3 flow: same-category rejection before any category lock, one lock statement per category in ascending `id` order, the mandatory five-point re-check, then the ADR-0018 reassigners. (b) The races that C-3 resolves.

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
        S->>DB: SELECT X by id and user FOR UPDATE [DP-15B, OPEN: N-8 predicate]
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
        S->>DB: lock the LOWER id, single-row statement: FOR UPDATE if it is X, FOR KEY SHARE if it is Y
        S->>DB: lock the HIGHER id, separate single-row statement, same rule (never one multi-row statement)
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
| 3–8 | Deletion without a replacement: locked in-use check | FR-CAT-03, 05 | D3 DP-15B; ADR-0018 item 1; N-8 (open) |
| 10–11 | Same-category rejection before any category lock | FR-CAT-05 | C-3 step 1; T-CAT-10 |
| 12–14 | One statement per row, ascending id, deleted `FOR UPDATE`, replacement `FOR KEY SHARE` | FR-CAT-05 | C-3 step 2 (refines DP-15B); T-CAT-12 |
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
        E->>DB: user FOR KEY SHARE, no category lock, account FOR SHARE, UPDATE entry amount (row lock)
        D1->>DB: lock X FOR UPDATE, reassign UPDATE on that entry waits for its row lock
        E->>DB: COMMIT
        D1->>DB: re-evaluates the row (still X), sets Y, DELETE X, COMMIT
        Note over D1,E: Final state: the entry has the new amount and category Y. The reverse order gives the same result [OPEN: N-13 changed columns only].
    end
```

| Steps | What happens | Requirements | Decisions |
|---|---|---|---|
| 1–6 | Mutual deletions: no deadlock, the loser fails its re-check | FR-CAT-05 | C-3 steps 2–3; T-CAT-7 (T-CAT-8 for chains) |
| 7–11 | Write setting the category being deleted: clean "category not found" | FR-CAT-05, FR-TXN-02, FR-BUD-02 | C-3 (writes setting a category); T-CAT-2, T-CAT-5 |
| 12–15 | Edit keeping the category: both succeed, entry reassigned | FR-CAT-05, FR-TXN-04 | C-3 (edits that keep their category); T-CAT-3, T-CAT-6; N-13 (open) |

Tests: T-CAT-1 to T-CAT-12; T-LOCK-2; evidence CD-1 to CD-7 (scope v0.7 §2.2a). U-3: re-run on the real schema in Phase 3.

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
| SD-02 | FR-CUR-02, NFR-MNT-03, NFR-DEP-04; CR-2 (FR-CUR-05) | ADR-0005 r28, ADR-0011, 0012, 0018, 0022; MD-5 with R-1 | — |
| SD-03 | FR-AUTH-01, 02, PWD-01 to 07, SEC-AUTHZ-04; CR-2 (FR-AUTH-12) | ADR-0022 item 1; D3 DQ-02, 03, 04; MD-5 with R-3 | CR-2 acceptance criteria |
| SD-04 | FR-AUTH-03, SEC-AUTH-01, 04, 05 | ADR-0005 r25, ADR-0020 r9, ADR-0021 S1, ADR-0022; C-1 | ADR-0021 item 8 |
| SD-05 | FR-AUTH-07, SEC-AUTH-03 | ADR-0005 r22, 24, 25; C-1; MD-1 | T-LOCK-6 (related) |
| SD-06 | FR-AUTH-04, SEC-AUTH-03 | ADR-0005 r10–18; D3 DP-07; C-1 | — |
| SD-07 | SEC-AUTH-03 | ADR-0005 r19–21, ADR-0021 item 4 | ADR-0021 C1–C6 |
| SD-08 | FR-AUTH-05 | ADR-0005 r3, 8, 23; D2 assumption 9 | — |
| SD-09 | FR-AUTH-02, 07; PWD-01 to 07 | ADR-0005 r24; D3 DP-08, DQ-06; C-1; MD-1; L-1 | MD-1 tests, T-LOCK-6 |
| SD-10 | FR-AUTH-09 (a)–(b), 11, SEC-AUTH-04, 06, 07 | ADR-0007, 0011, 0020 r11, 0022; D3 DP-08; MD-4; C-1 | — |
| SD-11 | FR-AUTH-09 (c), SEC-AUTH-04, 06 | ADR-0005 r24, ADR-0021 S2, ADR-0022; D3 §4.5, DP-08, DQ-06, DQ-09; C-1; MD-1 | MD-1 tests, T-LOCK-6 |
| SD-12 | FR-AUTH-08, SEC-DATA-07 | ADR-0017, ADR-0022 item 10; D3 §7.4, DP-15A; C-1; C-2; MD-1; L-1 | T-LOCK-1 to 7, T-DEL-1 |
| SD-13 | FR-TXN-01 to 03, 08, FR-ACC-05, 08 | ADR-0006, 0008, 0011, 0015, 0020; D3 DP-02, 03, 09; C-2; C-3; MD-2 | T-LOCK-1, 5, T-CAT-2, 9 |
| SD-14 | FR-TXN-04, FR-ACC-05, 08; CR-1 | as SD-13; MD-2 as corrected; C-3 | T-LOCK-1, T-CAT-1 to 3, CR-1 criteria |
| SD-15 | FR-TRF-01 to 04, 07 | ADR-0004, 0015; D3 DP-02, 09, 14; C-2 | T-LOCK-4 |
| SD-16 | FR-TRF-05, 07, FR-ACC-05 | ADR-0004; D3 DP-14; C-2; MD-2; MD-3 | T-LOCK-4, CR-1 criteria |
| SD-17 | FR-ACC-03, 05, 06 | D3 DP-09, §7.2, §11.1; C-2 | T-LOCK-3, T-DEL-3 |
| SD-18 | FR-CAT-02, 05, FR-BUD-02 | ADR-0018; D3 §11.3, DP-15B; C-2; C-3 | T-CAT-1 to 12, T-LOCK-2 |
| SD-19 | FR-REP-00, 04 to 06, FR-BUD-04, 05 | ADR-0003, 0010, 0011; D2 assumption 8; D3 §5.2, §5.3 | T-AGG-1, 2 |

This matches the scope v0.7 §5 table. Additional references shown in a diagram (for example L-1 in SD-09 and SD-12) come from scope v0.7 sections 2.1 to 2.8.

---

## 6. Unresolved items and newly found inconsistencies (for review)

No approved document or ADR has been changed. The items below are recorded for the owner's review.

### 6.1 Newly found while drawing (N-items)

| ID | Diagram | Finding | What the diagram shows | Suggested owner |
|---|---|---|---|---|
| N-1 | SD-03 | MD-1 covers password change, reset completion and account deletion, but no approved document places Argon2id hashing in **registration** relative to the transaction. | Hashing before the first SQL statement, so no transaction is open. Marked `OPEN`. | Owner; ADR-0020 extension (scope §3) |
| N-2 | SD-04 | ADR-0005 r25 (b) and ADR-0020 r9 (f) say "roll back and return 401" when the stored hash changed between verification and the lock. Neither says whether this counts as a failed attempt for S1. | 401 with no increment, as written. Marked `OPEN`. | Owner; ADR-0021 |
| N-3 | SD-10 | ADR-0011 lists "create the token, then send". It does not say (a) what the task does if the user no longer exists, or (b) that the token transaction commits **before** sending. | (a) Roll back, no token, no email. (b) Commit, then send. Both marked `OPEN`. | Owner; ADR-0011 clarification (already planned, scope §3) |
| N-4 | SD-12b, SD-13 | A write whose user-row lock returns zero rows (the user was deleted while it waited) "fails cleanly" (T-LOCK-1), but its response is not defined. | "error", no code. | D5 |
| N-5 | SD-14, SD-16 | The edit flows read the existing entry or transfer **without a lock** before taking category and account locks (C-1 puts row locks last). Two concurrent edits of the same row are last-writer-wins, and a concurrent move could change the account after the unlocked read, so the "resulting account" checked may be stale. The scope does not address this. | Unlocked read, then locks, then a user-scoped `UPDATE`. Marked `OPEN`. | Owner (possible fix: re-read the row under its own lock after the account lock and re-check, or accept) |
| N-6 | SD-11 | A request rejected by schema validation (422, D2 §7.2 step 3) never reaches the rate-limit check, so it increments nothing. This follows from the step order but is not stated in D3 §4.5. | 422 with no counter involved. | Owner confirmation |
| N-7 | SD-15, SD-16 | C-3 requires **one lock statement per row** because PostgreSQL does not guarantee the lock order inside one multi-row statement. DP-09 ("transfers lock accounts in `id` order") does not say the same for the two account locks. | Two separate statements, ascending id. | Owner; same reasoning as C-3 step 2 |
| N-8 | SD-17b, SD-18a | (a) Account deletion has no explicit account lock in any approved document; the `DELETE` takes its own row lock. (b) C-3 step 2 writes the deleted-category lock as `SELECT … WHERE id = :id FOR UPDATE`. If that statement is not also filtered by the requester, a request naming a system category or another user's category would lock it `FOR UPDATE`, which conflicts with "system categories are never locked `FOR UPDATE`" (C-3) and with user-scoped SQL (D2 §7.2 step 5, ADR-0006). | (a) No explicit lock. (b) The `FOR UPDATE` statement is filtered by `id` **and** the requester. The re-check still runs. Marked `OPEN`. | Owner confirmation |
| N-9 | SD-08 | Sign-out with an unknown token (and whether a used or expired token still revokes its family) is not defined. ADR-0005 r23 says only "locks the presented token's family and marks it revoked". | Unknown token: nothing changed, response undefined. Known token: family revoked. | D5 (with D2 assumption 9) |
| N-10 | SD-10 | MD-4 lists "schedule the background task" (step 5) before "commit" (step 6). ADR-0016 r7 says the **router** schedules the task after the service call, so after the helper commit. The task runs only after the response, so both orders behave the same. | Router schedules after the service returns (ADR-0016). | Owner confirmation; wording only |
| N-11 | SD-02 | No approved document says whether startup checks database connectivity or the schema version, or when the PWD-05 blocklist file is loaded and validated. | Engine and pool created; no database check shown. | D6, D7 |
| N-12 | SD-06 | ADR-0005 r15 does not cover a family row that disappears between the token lookup and the family lock (user deleted). | 401, matching ADR-0021 item 4 (iv). | Owner confirmation |
| N-13 | SD-14, SD-18b | The CD-2 evidence (edit keeping its category racing a deletion) holds only if the edit's `UPDATE` writes **changed columns only**. An `UPDATE` that rewrites `category_id` with its old value would hit the deleted category and fail with a raw foreign-key error. | "changed columns only". | D6 (persistence rules), Phase 3 test under U-3 |

### 6.2 Existing open items shown in the diagrams (not new)

| ID | Where it appears | Owner |
|---|---|---|
| U-2: deadlock (40P01) error code and retry policy | SD-01 | D5, D6 |
| U-3: re-run T-LOCK and T-CAT on the real schema | SD-12, SD-18 | Phase 3 (via D8) |
| D2 assumption 9: sign-out credential | SD-08 | D5 |
| D2 Q-02: transfer legs in the API | SD-15 | D5 |
| D3 F-04: aggregate error code | SD-19 | D5, D6 |
| D3 F-05: D2 §4.3 Money range versus aggregates | SD-19 | Owner (D2 change) |
| D3 F-06: ADR-0022 extension for the IP scope | SD-11 | ADR work |
| D3 F-08: client IP source, IPv6 grouping, limit values | SD-11 | D6, D7 |
| CR-1, CR-2: SRS change requests, not applied | SD-02, SD-03, SD-14, SD-16 | Owner (SRS) |
| ADR work identified in scope v0.7 §3 (ADR-0005 r22 and r24, ADR-0020 extension, lock-order ADR, ADR-0018 and ADR-0011 clarifications) | SD-04, 05, 09 to 12, 18 | Owner (ADRs not created) |
| Error codes and statuses written "code in D5" | All | D5 |

### 6.3 Known wording differences between approved documents and the approved scope

The diagrams follow scope v0.7 where it refines an earlier document, as its impact table (§3) already records. In particular:
- D3 §11.4 and DP-08 describe the reset-token read as `FOR UPDATE` by hash in one transaction; SD-11 follows C-1 (unlocked lookup, then user, then token).
- D2 §7.4 describes password change and reset as one transaction and the reset-completion subject as unresolved; SD-09 and SD-11 follow MD-1 and D3 §4.5.
- ADR-0005 r22 orders only user and family locks; the diagrams follow C-1.
- D3 §11.3 locks only the deleted category; SD-18 follows C-3.

---

## 7. Mermaid validation

**Tool:** `@mermaid-js/mermaid-cli` 11 (`mmdc`), run in the drafting container on 2026-12-13. Each Mermaid block was extracted from this file and rendered on its own to PNG and SVG.

**Checks:**
1. **Syntax:** every block parsed and rendered without error.
2. **Step numbers:** the number of `autonumber` labels in each rendered SVG was compared with the step numbers used in the traceability table under that block. All match.
3. **Visual review:** renders were inspected for layout, nesting of `alt` and `rect` blocks, and label legibility (SD-11, SD-14 and SD-18a in detail).

| Block | Messages (numbered steps) | Syntax | Table step numbers versus render |
|---|---|---|---|
| SD-01 | 34 | Parsed and rendered | 34 of 34 match |
| SD-02 | 21 | Parsed and rendered | 21 of 21 match |
| SD-03 | 27 | Parsed and rendered | 27 of 27 match |
| SD-04 | 25 | Parsed and rendered | 25 of 25 match |
| SD-05 | 19 | Parsed and rendered | 19 of 19 match |
| SD-06 | 20 | Parsed and rendered | 20 of 20 match |
| SD-07a | 19 | Parsed and rendered | 19 of 19 match |
| SD-07b | 11 | Parsed and rendered | 11 of 11 match |
| SD-08 | 9 | Parsed and rendered | 9 of 9 match |
| SD-09 | 22 | Parsed and rendered | 22 of 22 match |
| SD-10 | 20 | Parsed and rendered | 20 of 20 match |
| SD-11 | 30 | Parsed and rendered | 30 of 30 match |
| SD-12a | 19 | Parsed and rendered | 19 of 19 match |
| SD-12b | 12 | Parsed and rendered | 12 of 12 match |
| SD-13 | 26 | Parsed and rendered | 26 of 26 match |
| SD-14 | 22 | Parsed and rendered | 22 of 22 match |
| SD-15 | 14 | Parsed and rendered | 14 of 14 match |
| SD-16 | 17 | Parsed and rendered | 17 of 17 match |
| SD-17a | 16 | Parsed and rendered | 16 of 16 match |
| SD-17b | 14 | Parsed and rendered | 14 of 14 match |
| SD-18a | 29 | Parsed and rendered | 29 of 29 match |
| SD-18b | 15 | Parsed and rendered | 15 of 15 match |
| SD-19 | 17 | Parsed and rendered | 17 of 17 match |

**Result: 23 of 23 blocks valid, covering all 19 diagrams.**

---

## 8. Revision history

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-13 | First version: SD-01 to SD-19 drawn from the approved scope v0.7, with traceability tables, the open items N-1 to N-13 and the Mermaid validation record. Awaiting owner review. |
