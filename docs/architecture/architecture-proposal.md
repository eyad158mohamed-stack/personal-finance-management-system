# Personal Finance Management System: Architecture Proposal

| Field | Value |
|---|---|
| Document | Architecture proposal (Phase 2 kickoff) |
| Phase | 2: System Architecture |
| Version | 0.3 (owner decisions recorded; ADRs created) |
| Status | Decisions AD-01 to AD-14 approved (AD-03, AD-05, AD-11 with owner changes). Kept as the Phase 2 decision history. |
| Date | 2026-12-13 |
| Baseline | `docs/requirements.md`, SRS v0.3 (approved, not modified by this phase) |
| Author | Eyad Mohamed Hosni (owner), drafted with Claude |

---

## 1. Purpose of this document

This document does three things:

1. Proposes the **list of architecture deliverables** for Phase 2 (section 2).
2. Explains the **overall design** of the system in one place (sections 3 to 5).
3. Lists the **major architectural decisions** (AD-01 to AD-14), each with the requirements that drive it, the alternatives considered, the trade-offs and a recommendation (section 6).

Nothing here is final until the owner approves it. Once a decision is approved it becomes an Architecture Decision Record in `docs/adr/` (NFR-MNT-04), and the deliverables in section 2 are written one at a time.

Out of scope for Phase 2: application code, table definitions, migrations, and any database implementation. The domain model in section 5 is **conceptual** (what things exist and how they relate); the physical schema belongs to Phase 3.

---

## 2. Proposed architecture deliverables

All files live in the repository so they are versioned with the code.

| # | Deliverable | File | Content | Why it is needed |
|---|---|---|---|---|
| D1 | Architecture overview (Software Architecture Document) | `docs/architecture/01-overview.md` | Goals and constraints, quality attributes, C4 context and container diagrams, architectural style, summary of decisions. | Single entry point a new developer reads first. |
| D2 | Component and module design | `docs/architecture/02-components.md` | Feature modules, layers inside each module, allowed dependencies, project folder structure, shared `core` package. | Makes NFR-MNT-01 concrete and reviewable before code exists. |
| D3 | Conceptual domain model | `docs/architecture/03-domain-model.md` | Entities, relationships, ownership, invariants (for example "a transfer has exactly two legs"). No tables or columns. | Bridge between the SRS and the Phase 3 database design. |
| D4 | Key runtime scenarios | `docs/architecture/04-runtime-scenarios.md` | Sequence diagrams: sign-in, token refresh and rotation, create/edit transaction, create transfer, password reset, delete category with reassignment, dashboard. | Shows that the layers and transactions actually satisfy the hardest requirements. |
| D5 | API design guidelines and endpoint catalogue | `docs/architecture/05-api-design.md` | URL and naming rules, status codes, error format, pagination, filtering and sorting, money and date formats, versioning, full endpoint list mapped to requirement IDs. | Contract for client developers (NFR-API-01 to 05) before implementation. |
| D6 | Cross-cutting concerns | `docs/architecture/06-cross-cutting.md` | Security architecture (authentication, authorization, rate limiting, token handling), configuration, logging and redaction, error handling, time and clock, currency registry, email delivery. | These concerns touch every module; deciding them once avoids inconsistency. |
| D7 | Deployment and operations view | `docs/architecture/07-deployment.md` | Docker image, Compose services, environments, migrations step, health checks, CI pipeline stages. | Satisfies NFR-DEP-01 to 04 and SEC-DEV-01 to 03. |
| D8 | Test architecture | `docs/architecture/08-testing.md` | Test levels, what each covers, database isolation strategy, fixtures, controllable clock, fake email backend, coverage gates. | Makes NFR-TST-01 to 06 achievable from the first line of code. |
| D9 | Architecture Decision Records | `docs/adr/0000-*.md` onward (ADR-0000 records the ADR process; ADR-0001 to ADR-0014 match AD-01 to AD-14) | One short record per approved decision (context, decision, alternatives, consequences). | Required by NFR-MNT-04; records *why*, not just *what*. |
| D10 | Requirements-to-architecture traceability | `docs/architecture/09-traceability.md` | Table: requirement ID → module, decision and runtime scenario that realise it. | Continues the traceability promise of SRS section 10. |

Diagrams are written in **Mermaid** inside Markdown, so they render on GitHub, live next to the text and change in the same pull request as the design. Alternatives (draw.io, PlantUML) need extra tooling or produce binary files that are hard to review.

The C4 model is used for structure (context, container, component levels only; the code level is skipped because the code will speak for itself). The arc42 template is used loosely as a checklist for D1, not followed section by section, to avoid empty boilerplate.

---

## 3. Overall design in one page

PFMS is a **single deployable backend service** (a modular monolith) that exposes a versioned REST API. Inside, code is organised **by feature** (auth, accounts, transactions, transfers, categories, budgets, reports), and every feature follows the **same four layers**:

```
HTTP request
   │
   ▼
Router (API layer)        FastAPI routes: parse and validate input with Pydantic, call one service method, shape the response.
   │                      No business rules here.
   ▼
Service (business layer)  Business rules, authorization decisions, transaction boundaries. Raises domain errors, knows nothing about HTTP.
   │
   ▼
Repository (data layer)   All SQL through SQLAlchemy. Every query is scoped to the current user. Never commits.
   │
   ▼
Models                    SQLAlchemy ORM classes mapped to PostgreSQL tables.
```

A shared `core` package holds things every feature needs: configuration, database session handling, security primitives (hashing, tokens), the currency registry, the clock, error types, logging and the email backend interface.

PostgreSQL is the **only stateful component**: business data, refresh tokens, reset tokens and rate-limit counters all live there (NFR-PERF-04), so the API process is stateless and can run as several identical containers.

### 3.1 System context (C4 level 1)

```mermaid
flowchart LR
    user["End user<br/>(through any client app)"]
    clientdev["Client developer"]
    operator["Operator"]
    pfms["PFMS backend API<br/>(this system)"]
    smtp["SMTP server<br/>(Mailpit in dev,<br/>any provider in prod)"]

    user -- "HTTPS / JSON, /api/v1" --> pfms
    clientdev -- "reads OpenAPI docs" --> pfms
    operator -- "deploys, runs migrations,<br/>reads logs and health" --> pfms
    pfms -- "password reset emails" --> smtp
    smtp -- "email" --> user
```

### 3.2 Containers (C4 level 2)

```mermaid
flowchart TB
    client["Client app<br/>(web, mobile, CLI; not part of v1.0)"]
    subgraph platform["Container platform / Docker Compose"]
        proxy["TLS-terminating proxy<br/>(platform-provided in prod)"]
        api["API container<br/>Python 3.12, FastAPI, Uvicorn<br/>stateless, non-root"]
        migrate["Migration job<br/>same image, runs 'alembic upgrade head'<br/>once per deploy"]
        db[("PostgreSQL 16<br/>business data, tokens,<br/>rate-limit counters")]
        mailpit["Mailpit<br/>(development only)"]
    end

    client -- HTTPS --> proxy --> api
    api -- "SQL (psycopg)" --> db
    migrate -- "DDL" --> db
    api -- "SMTP" --> mailpit
```

### 3.3 Components inside the API container (C4 level 3)

```mermaid
flowchart TB
    subgraph api["API container"]
        direction TB
        subgraph features["Feature modules (router → service → repository → models)"]
            auth["auth<br/>users, tokens, password reset"]
            accounts["accounts"]
            transactions["transactions"]
            transfers["transfers"]
            categories["categories"]
            budgets["budgets"]
            reports["reports<br/>(read-only queries)"]
        end
        subgraph core["core (shared)"]
            config["config<br/>(Pydantic Settings)"]
            db["db session /<br/>unit of work"]
            security["security<br/>(Argon2id, JWT, current user)"]
            currency["currency registry"]
            clock["clock"]
            errors["domain errors +<br/>HTTP error mapping"]
            logging["structured logging +<br/>redaction"]
            email["email backend<br/>(SMTP / in-memory)"]
            ratelimit["rate limiter<br/>(Postgres-backed)"]
        end
    end
    features --> core
```

Dependency rules (enforced by review, and later by an import-linter check if useful):

- Routers depend on services; services depend on repositories and `core`; repositories depend on models and `core`.
- Nothing in a lower layer imports from a higher layer.
- A feature may call **another feature's service**, never its repository (for example `transactions` asks the `accounts` service whether an account is active). This keeps each feature's rules in one place.
- `reports` is read-only and may query across features' models directly, because reporting is inherently cross-cutting (see AD-10).

---

## 4. Quality attributes that shape the design

These are the requirements that most influence the architecture, in priority order.

| Priority | Quality attribute | Driving requirements | Main architectural response |
|---|---|---|---|
| 1 | Correctness of money | FR-ACC-04, FR-ACC-08, FR-TXN-03, FR-REP-00, FR-REP-05, NFR-REL-03, NFR-REL-07 | Derived balances (AD-03), one ledger concept (AD-04), `Decimal`/`NUMERIC` end to end, database constraints, one place for report rules (AD-10). |
| 2 | Security and data isolation | SEC-AUTH-*, SEC-AUTHZ-*, PWD-*, NFR-OBS-02 | Central current-user dependency plus user-scoped repositories (AD-06), token design (AD-05), log redaction, mass-assignment-proof input schemas. |
| 3 | Integrity under failure | FR-TRF-02, FR-TRF-05, FR-CAT-05, NFR-REL-01, NFR-REL-02 | Service-owned transaction boundaries (AD-08), constraints in the database as the last line of defence. |
| 4 | Maintainability and learnability | NFR-MNT-01 to 06, OBJ-06 | Feature modules with identical internal layers (AD-01), sync stack (AD-02), ADRs. |
| 5 | Testability | NFR-TST-01 to 06 | Injectable clock and email backend (AD-11), real Postgres in tests, per-test isolation (AD-13). |
| 6 | Performance at small-to-medium scale | NFR-PERF-01 to 05 | Indexed aggregation queries, stateless API, pagination everywhere. No caching layer in v1.0. |
| 7 | Deployability | NFR-DEP-01 to 04, OBJ-10 | One image for all environments, separate migration step (AD-12). |

---

## 5. Conceptual domain model (preview of deliverable D3)

Entities only, no columns. Every entity except system categories is **owned by exactly one user**.

```mermaid
erDiagram
    USER ||--o{ ACCOUNT : owns
    USER ||--o{ CATEGORY : "owns (user categories)"
    USER ||--o{ BUDGET : owns
    USER ||--o{ TRANSFER : owns
    USER ||--o{ REFRESH_TOKEN : has
    USER ||--o{ PASSWORD_RESET_TOKEN : has
    ACCOUNT ||--o{ LEDGER_ENTRY : "holds"
    CATEGORY ||--o{ LEDGER_ENTRY : "classifies income/expense"
    TRANSFER ||--|| LEDGER_ENTRY : "out leg"
    TRANSFER ||--|| LEDGER_ENTRY : "in leg"
    CATEGORY ||--o{ BUDGET : "limits (expense only)"
```

Key invariants the design must protect:

- An account has one currency; every entry in it is in that currency.
- A ledger entry is one of: `income`, `expense`, `transfer_out`, `transfer_in`.
- Income and expense entries have a category of the matching type; transfer legs have none.
- A transfer owns exactly two legs, in different accounts of the same user and the same currency, with the same amount and date.
- Account balance = opening balance + sum of signed entries (income and transfer_in positive, expense and transfer_out negative).
- Financial performance figures read only `income` and `expense` entries; they never read opening balances or transfer legs.

Whether `LEDGER_ENTRY` is one table or two is a Phase 3 database decision; AD-04 below decides the **concept**.

---

## 6. Major architectural decisions for review

Each decision has an ID so you can approve, reject or amend it individually. The recommended option is marked.

### 6.0 Owner review outcome (2026-12-13)

| ID | Decision | Outcome | Final wording |
|---|---|---|---|
| AD-01 | Modular monolith, package by feature, four layers | Approved | As recommended. |
| AD-02 | Synchronous stack (SQLAlchemy sync, psycopg 3) | Approved | As recommended. |
| AD-03 | Balances computed on read | Approved with change | Adds a measured performance validation step; see "Final decision" under AD-03. |
| AD-04 | Transfer = record owning two ledger legs | Approved | As recommended. |
| AD-05 | Authentication and token design | Changed | Recommended design kept, plus token validation, token separation, atomic rotation, secret storage and rotation procedure; see "Final decision" under AD-05. |
| AD-06 | Central current user + user-scoped repositories | Approved | As recommended. |
| AD-07 | Rate-limit counters in PostgreSQL | Approved | As recommended. |
| AD-08 | Session per request, service-owned transactions | Approved | As recommended. |
| AD-09 | Domain errors mapped to RFC 9457 Problem Details | Approved | As recommended. |
| AD-10 | On-request SQL aggregation in one reports module | Approved | As recommended. |
| AD-11 | Clock, currency registry, email backend, config, background email | Changed | Background tasks kept, with explicit failure, retry, rate-limit, enumeration and crash-loss rules; see "Final decision" under AD-11. |
| AD-12 | Deployment and runtime | Approved | As recommended. |
| AD-13 | Test architecture | Approved | As recommended. |
| AD-14 | uv, GitHub Actions, Ruff security rules | Approved | As recommended. |

The tables under each decision below are kept unchanged as the record of what was considered.

### AD-01 Architectural style and code organisation

**Drivers:** NFR-MNT-01, OBJ-06, section 8.4 (one developer, phase by phase).

| Option | Pros | Cons |
|---|---|---|
| **A. Modular monolith, package by feature, four layers inside each feature (recommended)** | Everything about "budgets" is in one folder; layers stay strict; easy to navigate and to delete or extract a feature later. | Slightly more folders than a flat layout; requires discipline about cross-feature calls. |
| B. Monolith, package by layer (`routers/`, `services/`, `repositories/`, `models/`) | Very common in tutorials; obvious where "all services" are. | A single feature is scattered over four folders; folders grow large; cross-feature coupling is hidden. |
| C. Hexagonal / clean architecture with ports and adapters for everything | Maximum isolation of the domain from frameworks. | Many interfaces with only one implementation; mapping between domain objects and ORM models doubles the code. Too heavy for this scope. |
| D. Microservices | Independent scaling and deployment. | Distributed transactions would make FR-TRF-02 and FR-ACC-08 much harder; operational cost far beyond the need. |

**Recommendation:** A. We borrow one idea from C: an interface (a Python `Protocol`) only where we genuinely have two implementations, which today means the email backend and the clock.

### AD-02 Synchronous or asynchronous request handling

**Drivers:** NFR-PERF-01/02, OBJ-06 (learning), SEC-AUTH-01 (Argon2id is CPU-bound).

| Option | Pros | Cons |
|---|---|---|
| **A. Synchronous stack: `def` endpoints, SQLAlchemy sync sessions, psycopg 3 (recommended)** | Simpler mental model and debugging; no lazy-loading traps of async ORM; easier tests; FastAPI runs sync endpoints in a thread pool, which easily meets the latency targets at this scale. | Fewer concurrent requests per process than async; a thread is held during each DB call. |
| B. Asynchronous stack: `async def`, SQLAlchemy `AsyncSession`, asyncpg | Higher concurrency for I/O-heavy loads; popular in FastAPI examples. | Every call path must be async; implicit lazy loads raise errors; Argon2 hashing must be pushed to a thread anyway; test fixtures more complex. The benefit does not appear at the expected scale (section 8.3 of the SRS). |

**Recommendation:** A. The choice is local to the data layer and endpoints, so moving to async later is a contained refactor if load ever requires it. Scaling in v1.0 is horizontal (more containers), which NFR-PERF-04 already enables.

### AD-03 How account balances are produced

**Drivers:** FR-ACC-04, FR-ACC-08, NFR-REL-07, NFR-PERF-01.

| Option | Pros | Cons |
|---|---|---|
| **A. Compute on read with an indexed aggregation query (recommended)** | Cannot diverge from the entries by construction; FR-ACC-08 is satisfied automatically; no update logic to get wrong. | One aggregate per account read. With an index on account, summing a few thousand rows per account is milliseconds, well inside 300 ms for 50,000 transactions. |
| B. Stored balance column updated in the same transaction as every write | Reading a balance is a single row read. | Every create, edit, delete, transfer and account move must update balances correctly; concurrent writes need row locks; a single bug causes permanent drift that then needs repair tooling. |
| C. Materialised view or summary table refreshed periodically | Fast reads. | Stale data, contradicts "reflected in the same database transaction" (FR-ACC-08). |

**Recommendation:** A. If performance tests in a later phase ever miss NFR-PERF-01, B can be added as an optimisation behind the same repository method without changing the API.

**Final decision (approved with change, 2026-12-13):** Option A, with a mandatory, measured performance validation. Performance is not assumed from estimates.

1. **Representative data set.** A reproducible, seeded data generator creates at least one user with **50,000 transactions** (the SRS target), spread over several accounts and currencies, about three years of dates, transfers, user categories and budgets, plus other users so that per-user filtering is exercised on a table that is not just one user's data.
2. **Measurement conditions.** The API runs in its production image with container limits of 2 vCPU and 2 GB RAM (NFR-PERF-01), against PostgreSQL in Docker. A load tool measures p95 latency for balance, account list, transaction list with filters, every report and the dashboard (reads, target under 300 ms) and for transaction and transfer writes (target under 500 ms, NFR-PERF-02). The tool is chosen in deliverable D8; Locust is the candidate.
3. **Query evidence.** `EXPLAIN (ANALYZE, BUFFERS)` is captured for the balance and report queries to confirm they use the intended indexes.
4. **Results are recorded** in `docs/performance/` with date, data-set parameters, hardware limits and p95 figures, and the run is repeated before the v1.0 release.
5. **Escalation order if a target is missed:** first rewrite the queries, then add or change indexes, then re-measure. A stored balance (option B) is considered only if targets are still missed after that, and only through a new ADR that supersedes this one.

### AD-04 How transfers are modelled

**Drivers:** SRS definition of Transfer ("recorded as a linked pair of entries"), FR-TRF-01 to 07, FR-REP-00, FR-ACC-04.

| Option | Pros | Cons |
|---|---|---|
| **A. One ledger concept: a Transfer record that owns two ledger entries (out leg and in leg) alongside income and expense entries (recommended)** | Matches the SRS wording; balance is one simple sum over entries; an account's activity list (FR-TRF-06) is one query; double-entry thinking is good practice for finance software. | Reports must filter to `income` and `expense` only, so a mistake could leak transfers into performance figures. Mitigated by AD-10 (one reporting module) and AC-09 tests. |
| B. Separate Transfer record with source and destination, not stored as entries | Transfers are naturally excluded from income and expense queries; a single row cannot be half saved. | Does not match the SRS's "linked pair of entries" wording, so it would need an SRS clarification; balance needs three sums; activity list needs a union. |

**Recommendation:** A. Both options are workable; A is chosen because it follows the approved SRS literally and keeps balance logic simplest.

### AD-05 Authentication and token design

**Drivers:** FR-AUTH-03 to 05, FR-AUTH-07, FR-AUTH-09, SEC-AUTH-01 to 07.

Fixed by the SRS: Argon2id, JWT access tokens of 15 minutes, refresh tokens of 7 days stored hashed and rotated.

Decisions still open, with recommendations:

| Topic | Recommendation | Alternative and why not |
|---|---|---|
| JWT signing | **HS256** with a secret from the environment. | RS256 (public/private keys) is useful when other services verify tokens; there are none. Can be switched later. |
| Refresh token format | **Opaque random string** (256 bits), stored as a SHA-256 hash. | A JWT refresh token can't be revoked without a server lookup anyway, so it adds nothing. |
| Token transport | **Both tokens in JSON bodies; access token sent in the `Authorization: Bearer` header.** | HttpOnly cookies suit browser-only apps but need CSRF protection; the API must serve any client type. |
| Reuse detection | **Token families:** if an already-used refresh token is presented, revoke every token in that family. | Plain rotation without detection is simpler, but misses the main signal of a stolen refresh token. Cost is one extra column. |
| Access token after logout or password change | **Accepted risk:** an access token stays valid until it expires (at most 15 minutes). | A server-side deny-list would make every request hit the database for token state, removing the point of JWTs. |

**Final decision (changed by owner, 2026-12-13):** the recommended design above is kept (HS256, opaque hashed refresh tokens, JSON body transport, rotation with token-family reuse detection, 15-minute access-token validity after logout accepted). The following are added as binding parts of the decision:

1. **JWT validation.** Every access token is verified for: signature; algorithm pinned to `HS256` (any other `alg`, including `none`, is rejected); issuer `iss` equal to the configured issuer; audience `aud` equal to the configured audience; expiry `exp` present and not passed; issued-at `iat` present; token type claim `typ` equal to `access`. Allowed clock skew is a small configured leeway (default 30 seconds). Any failure returns the same 401 response. The token carries only `sub` (user UUID), `iss`, `aud`, `iat`, `exp`, `jti`, `typ` and the key ID header `kid`; no email, role or financial data.
2. **Access and refresh tokens are separate by construction.** Access tokens are JWTs used only in the `Authorization` header; refresh tokens are opaque random values accepted only by the refresh and sign-out endpoints. A refresh token can never pass JWT verification, and the access-token dependency rejects any JWT whose `typ` is not `access`, so a future token type cannot be substituted.
3. **Atomic refresh-token rotation under concurrent requests.** Rotation is a single conditional update in one database transaction: mark the presented token as used only if it is currently unused, unexpired and not revoked, and issue the new token in the same transaction. If the update affects no row, the token was already used, so the request returns 401 and the whole token family is revoked. Two concurrent requests with the same token can therefore never both succeed. Consequence: if a client sends the same refresh token twice at the same moment, the user is signed out and must sign in again; clients must serialise refresh calls. This is accepted as the safe outcome.
4. **Signing secrets live outside the repository.** The signing key comes from an environment variable or the platform's secret manager (SEC-DATA-02). The application refuses to start if the key is missing or shorter than 32 bytes, or, in production, if it equals a known development default. `.env` files are git-ignored and only an `.env.example` with placeholders is committed.
5. **Documented signing-secret rotation procedure.** Keys have IDs. Configuration holds one **current** key (used to sign) and optionally **previous** keys (used only to verify), selected by the token's `kid`.
   - Planned rotation: (a) add the new key as current and move the old key to previous; (b) deploy; (c) after at least the access-token lifetime (15 minutes) plus the leeway, remove the old key; (d) deploy again. No user is signed out.
   - Emergency rotation (key leaked): replace the current key and remove the old key in one deploy. All access tokens become invalid at once; clients obtain new ones with their refresh tokens, which are opaque and unaffected. If refresh tokens may also be compromised, revoke all refresh tokens as well.
   - The procedure is written step by step in the deployment deliverable (D7).

### AD-06 Authorization and data isolation

**Drivers:** SEC-AUTHZ-01 to 05, NFR-MNT-06, AC-03, AC-14.

| Option | Pros | Cons |
|---|---|---|
| **A. Central `current_user` dependency plus user-scoped repositories (recommended)** | Every repository method takes the owner's ID and every query filters by it; "not yours" and "does not exist" both return nothing, which maps to 404 naturally (SEC-AUTHZ-02). One place to add role checks when admin arrives. | Relies on every repository method following the pattern; enforced by code review and AC-03 tests for every resource. |
| B. Ownership checks inside each route or service after loading | Easy to understand. | Easy to forget in one endpoint; loads other users' data before refusing. |
| C. PostgreSQL Row-Level Security | Enforced by the database even if application code is wrong. | Needs a per-request database setting with connection pooling, complicates migrations and tests; strong but heavy for v1.0. |

**Recommendation:** A. Mass assignment (SEC-AUTHZ-04) is handled separately: request schemas simply do not contain server-controlled fields, and they reject unknown fields, so `role` or `status` in a body can never reach a model.

### AD-07 Rate limiting

**Drivers:** SEC-AUTH-04, NFR-PERF-04.

| Option | Pros | Cons |
|---|---|---|
| **A. Fixed-window counters in a PostgreSQL table, checked in the auth service (recommended)** | Works across multiple containers; no new infrastructure; easy to test with the controllable clock. | Adds a small write on each sign-in attempt; counters need periodic cleanup of expired windows. |
| B. Redis-backed limiter | Industry standard for high-volume limiting. | Adds a service the SRS does not require; the SRS asks for counters in PostgreSQL. |
| C. In-process limiter (for example slowapi with memory storage) | Trivial to add. | Breaks with more than one container, violating NFR-PERF-04. |

**Recommendation:** A, scoped to sign-in and password reset only, as the SRS requires.

### AD-08 Database sessions and transaction boundaries

**Drivers:** NFR-REL-01, FR-TRF-02, FR-TRF-05, FR-CAT-05, FR-ACC-08.

| Option | Pros | Cons |
|---|---|---|
| **A. One session per request, injected by FastAPI; the service method opens the transaction and commits once; repositories never commit (recommended)** | Every multi-step write is atomic by default; the service is the natural owner of "what must happen together". | Services must remember to wrap writes; mitigated by a small helper used everywhere. |
| B. Repositories commit after each operation | Simple for single-row CRUD. | A transfer would be two commits; a failure between them breaks FR-TRF-02. |
| C. Commit automatically at the end of every request (middleware) | No explicit transaction code. | Transaction scope becomes invisible; harder to reason about and to test failure paths. |

**Recommendation:** A. Combined with database constraints (NFR-REL-02), a bug in a service causes a rolled-back request, not corrupted data.

### AD-09 Error handling and error response format

**Drivers:** NFR-API-04, NFR-OBS-03, SEC-AUTH-05, SEC-AUTHZ-02.

Services raise **domain errors** (`NotFound`, `Conflict`, `BusinessRuleViolation`, `AuthenticationFailed`, `RateLimited`), never HTTP exceptions, so business code stays independent of the web layer. One set of exception handlers maps them to HTTP status codes and a single JSON shape. Unexpected exceptions are logged with a stack trace and return a generic 500.

| Format option | Pros | Cons |
|---|---|---|
| **A. RFC 9457 "Problem Details" (`application/problem+json`) with two extension fields: `code` (machine-readable) and `errors` (field details) (recommended)** | An IETF standard that client libraries and API tools recognise; satisfies NFR-API-04 exactly. | Slightly more fields than strictly necessary (`type`, `title`, `status`). |
| B. Custom envelope, for example `{"error": {"code", "message", "details"}}` | Minimal and familiar. | Home-grown; every client has to learn it. |

**Recommendation:** A. FastAPI's default validation error output is also converted into this shape, so 422 responses look like every other error.

### AD-10 Reporting approach

**Drivers:** FR-REP-00 to 06, FR-BUD-04, FR-REP-05, NFR-PERF-01, NFR-PERF-05.

| Option | Pros | Cons |
|---|---|---|
| **A. Compute on request with SQL aggregation (GROUP BY currency, category, month) in one read-only `reports` module (recommended)** | Always current; the database does the arithmetic exactly in `NUMERIC`; every rule from FR-REP-00 lives in one module that budgets and the dashboard reuse. | Heavier queries than a simple read; needs the right indexes (Phase 3). |
| B. Pre-computed summary tables updated on every write | Very fast reads. | Second source of truth that must be kept in sync on every write, edit and delete; the same drift risk as AD-03 B. |
| C. Load entries and aggregate in Python | Easy to write. | Slow and memory-heavy at 50,000 transactions; risks float mistakes. |

**Recommendation:** A. Budget "amount spent" (FR-BUD-04) uses the same performance-figure query as reports, so the two can never disagree.

### AD-11 Cross-cutting services: clock, currency, email, configuration

**Drivers:** NFR-TST-06, FR-CUR-01 to 04, FR-AUTH-11, NFR-MNT-03, SEC-AUTH-07.

| Concern | Recommendation | Alternative considered |
|---|---|---|
| Time | A `Clock` interface injected as a dependency; production uses the system clock, tests use a fixed clock. "User's today" is computed in one function from the clock and the user's time zone. | Patching `datetime` in tests (fragile, library-dependent). |
| Currency | One `CurrencyRegistry` built from configuration at startup, validating codes against ISO 4217 and the two-decimal rule, used by every schema that accepts a currency. | Per-feature validation (violates FR-CUR-03). |
| Email | An `EmailSender` interface with `SmtpEmailSender` and `InMemoryEmailSender`, chosen by configuration. | Calling `smtplib` directly in the auth service (untestable, not pluggable). |
| Sending reset emails | Send after the response using FastAPI **background tasks**, so the reset-request response time is the same whether the email exists or not (avoids timing-based account enumeration, extending SEC-AUTH-05). | Sending inside the request (leaks existence through timing); a job queue such as Celery with Redis (reliable retries, but a new service). Accepted risk: if the process crashes right after responding, the email is lost and the user requests again. |
| Configuration | One Pydantic Settings object validated at startup; the app refuses to start on invalid currencies or on the in-memory/Mailpit email backend in production (FR-CUR-02, FR-AUTH-11). | Reading `os.environ` ad hoc (no validation, scattered). |

**Final decision (changed by owner, 2026-12-13):** clock, currency registry, email interface and configuration are kept as recommended. Password-reset email stays on FastAPI background tasks in v1.0, with these rules made explicit:

1. **Delivery failures are logged safely.** A failed send is logged as a structured event with the request ID, the user's UUID and the error type. The log never contains the reset token, its hash, the reset link, the email body or the email address (NFR-OBS-02, SEC-AUTH-07).
2. **Users can request another reset email.** Issuing a new token invalidates the previous one (SEC-AUTH-06), so a lost or delayed email is fixed by asking again.
3. **Repeated requests are rate-limited** per email address (SEC-AUTH-04, AD-07). The limit counts requests for unregistered emails too, so a 429 response does not reveal whether an account exists.
4. **Account existence is not exposed by content or timing.** The request path does the same work for every email: validate input, check and update the rate-limit counter, look up the user, return the same 202 response. Token creation and sending both happen in the background task, after the response, so a registered email does not make the response slower. Reviewed as a design rule; integration tests check identical status and body.
5. **Accepted v1.0 limitation.** If the process crashes after responding and before the background task finishes, the email is lost. The user recovers by requesting again (rule 2).
6. **Future option.** A durable email outbox (a database table written in the request transaction and processed by a worker with retries) can replace background tasks in a later release. It is recorded here as a known upgrade path, not built in v1.0.

### AD-12 Deployment and runtime

**Drivers:** NFR-DEP-01 to 04, SEC-DEV-03, SEC-DATA-01, section 8.4 (low-cost hosting).

| Topic | Recommendation | Alternative and why not |
|---|---|---|
| Process model | One Uvicorn process per container; scale by running more containers. | Gunicorn managing several Uvicorn workers per container: useful on large VMs, but container platforms already scale by replicas, and one process per container keeps logs and health checks simple. |
| Migrations | A separate one-off command using the same image (`alembic upgrade head`) run before starting the new version. | Running migrations at app startup: with several containers they race, and a failed migration crash-loops the app. |
| TLS | Terminated by the hosting platform or a reverse proxy; the app trusts the proxy's forwarded headers only from configured addresses. | TLS inside Uvicorn: certificate handling in the app adds no value behind a platform proxy. |
| Image | Multi-stage build on `python:3.12-slim`, non-root user, no build tools in the final stage. | Alpine base: smaller but uses musl, which often breaks or slows wheels such as `argon2-cffi` and `psycopg`. |
| Environments | `development` (Compose with Mailpit), `test` (CI, in-memory email), `production`; same image, different environment variables. | Separate images per environment (violates NFR-DEP-03). |

### AD-13 Test architecture

**Drivers:** NFR-TST-01 to 06, section 9.2.

| Topic | Recommendation | Alternative and why not |
|---|---|---|
| Unit tests | Pure business rules with no database: password policy, budget status thresholds, currency registry, "user's today", balance arithmetic helpers. | Unit-testing services with mocked repositories: mocks mirror the implementation and miss real SQL bugs, so integration tests cover services instead. |
| Integration tests | Every endpoint through FastAPI's test client against real PostgreSQL (NFR-TST-02). | SQLite: different SQL dialect and `NUMERIC` behaviour; ruled out by the SRS. |
| Isolation | Each test runs inside a transaction that is rolled back at the end (fast); the schema is created once per test session by running the real migrations. | Truncating tables after each test (slower); a fresh database per test (much slower). |
| Database for tests | A PostgreSQL container: the Compose `db` service locally and a service container in CI. | Testcontainers library: elegant but adds a dependency and needs Docker-in-Docker in some CI setups. |

### AD-14 Tooling: dependency management and CI

**Drivers:** SEC-DEV-01, SEC-DEV-02, NFR-MNT-02, NFR-TST-04, NFR-MNT-05.

| Topic | Recommendation | Alternative and why not |
|---|---|---|
| Dependencies | **uv** with `pyproject.toml` and a committed lock file. | Poetry (mature but slower and its own conventions); pip-tools (fine, but two files and manual steps). |
| CI | **GitHub Actions** (the repository is already on GitHub), one workflow: Ruff lint and format check → mypy → Pytest with coverage gate 85% against a Postgres service → pip-audit → Ruff security rules (Bandit equivalent) → Docker build. | GitLab CI or others: no reason to leave GitHub. |
| Static security | Ruff's `S` rules (the Bandit rule set) instead of running Bandit separately. | Bandit as a separate tool: same checks, one more tool to maintain. |

---

## 7. Proposed project structure (for review, created only in the implementation phase)

```
personal-finance-management-system/
├── app/
│   ├── main.py                 # app factory, router registration, exception handlers
│   ├── core/                   # config, db, security, clock, currency, errors, logging, email, rate limit
│   ├── auth/                   # router.py, schemas.py, service.py, repository.py, models.py
│   ├── accounts/
│   ├── transactions/
│   ├── transfers/
│   ├── categories/
│   ├── budgets/
│   └── reports/                # router.py, schemas.py, service.py, queries.py (read-only)
├── migrations/                 # Alembic
├── tests/
│   ├── unit/
│   └── integration/
├── docs/
│   ├── requirements.md
│   ├── architecture/
│   └── adr/
├── Dockerfile
├── compose.yaml
├── pyproject.toml
└── uv.lock
```

---

## 8. Risks and how the architecture addresses them

| Risk | Impact | Mitigation |
|---|---|---|
| Transfers or opening balances leak into income/expense figures | Wrong reports, broken trust | One reporting module (AD-10), entry-kind filter in one query helper, AC-09 tests. |
| A repository method forgets the user filter | Data leak between users | Pattern in AD-06, AC-03 tests for every resource type, review checklist item. |
| Balance drift | Wrong balances | Balances are never stored (AD-03); NFR-REL-07 recomputation test. |
| Timing differences reveal registered emails | Account enumeration | Background email sending (AD-11); Argon2 hash run even for unknown emails at sign-in. |
| Over-engineering slows a single developer | Project stalls | No message queue, cache, RLS or microservices in v1.0; each is noted as a future option with its trigger. |

---

## 9. Notes on the baseline

- The approved SRS file still shows "Status: Awaiting owner final approval" in its header table. Per your instruction it was not modified; you may want to update that line yourself when you next commit it.

## 10. Next steps

1. ~~Owner reviews AD-01 to AD-14.~~ Done 2026-12-13 (section 6.0).
2. Owner approves the ADR list in section 11; then the ADRs are written in `docs/adr/`.
3. Deliverables D1 to D10 are written one at a time, each reviewed before the next.

## 11. Planned Architecture Decision Records

Format: short Markdown records based on Michael Nygard's template, with these sections: Status, Date, Context, Decision, Alternatives considered, Consequences, Related requirements, Source (the AD ID in this document). Numbers match the AD IDs so they are easy to cross-reference. ADRs are never edited after acceptance except for status; a changed decision gets a new ADR that supersedes the old one.

| ADR | Title | Source | Status on creation |
|---|---|---|---|
| ADR-0000 | Record architecture decisions | Process rule (NFR-MNT-04) | Accepted |
| ADR-0001 | Modular monolith organised by feature, with four layers per feature | AD-01 | Accepted |
| ADR-0002 | Synchronous request handling and data access | AD-02 | Accepted |
| ADR-0003 | Account balances computed on read, with measured performance validation | AD-03 (owner change) | Accepted |
| ADR-0004 | Transfers modelled as a record owning two ledger entries | AD-04 | Accepted |
| ADR-0005 | Authentication tokens: validation, separation, atomic rotation and key management | AD-05 (owner change) | Accepted |
| ADR-0006 | Central current-user dependency and user-scoped repositories | AD-06 | Accepted |
| ADR-0007 | Rate limiting with PostgreSQL-backed counters | AD-07 | Accepted |
| ADR-0008 | Session per request with service-owned transaction boundaries | AD-08 | Accepted |
| ADR-0009 | Domain errors mapped to RFC 9457 Problem Details | AD-09 | Accepted |
| ADR-0010 | Reports computed on request in one read-only module | AD-10 | Accepted |
| ADR-0011 | Injectable clock, currency registry, email backend and validated configuration; background delivery of reset emails | AD-11 (owner change) | Accepted |
| ADR-0012 | Container runtime, separate migration step and TLS at the platform | AD-12 | Accepted |
| ADR-0013 | Test architecture: real PostgreSQL, rolled-back transactions, unit tests for pure rules | AD-13 | Accepted |
| ADR-0014 | Tooling: uv, GitHub Actions pipeline and Ruff security rules | AD-14 | Accepted |

## 12. Revision history

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-13 | Initial proposal: deliverables D1 to D10, overall design, decisions AD-01 to AD-14. |
| 0.2 | 2026-12-13 | Recorded owner review (section 6.0). Final wording added to AD-03 (measured performance validation), AD-05 (JWT validation, token separation, atomic rotation, secret storage and rotation procedure) and AD-11 (safe failure logging, re-request, rate limit, no enumeration by content or timing, accepted crash loss, future outbox). Added planned ADR list (section 11). |
| 0.3 | 2026-12-13 | ADR list approved; ADR-0000 to ADR-0014 created in `docs/adr/`. D9 path now starts at ADR-0000. No decision changed. |
