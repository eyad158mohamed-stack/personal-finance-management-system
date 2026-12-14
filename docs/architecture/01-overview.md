# D1: Architecture Overview

| Field | Value |
|---|---|
| Document | Architecture overview (Software Architecture Document, entry point) |
| Phase | 2: System Architecture, deliverable D1 |
| Version | 0.2 (draft for owner review) |
| Status | Awaiting owner review |
| Date | 2026-12-13 |
| Baseline | SRS v0.3 (`docs/requirements.md`), architecture proposal v0.3, ADR-0000 to ADR-0014 |
| Author | Eyad Mohamed Hosni (owner), drafted with Claude |

---

## 1. Purpose and scope

This document is the first thing a new developer reads. It describes PFMS at the two highest levels of the C4 model:

- **Level 1, System Context:** who uses the system and which external systems it depends on.
- **Level 2, Containers:** the separately running parts (processes and data stores), what each is responsible for, and how they communicate.

It adds no new decisions. Every statement traces to the SRS or to an accepted ADR. Component-level design (feature modules and layers) is described in D2, the domain model in D3, runtime sequences in D4, and deployment details in D7.

## 2. Architecture at a glance

- PFMS is a **backend-only REST API** under `/api/v1`, documented with OpenAPI (NFR-API-02, NFR-API-03).
- It is built as **one deployable service, a modular monolith** (ADR-0001). Code is organised by feature: `auth`, `accounts`, `transactions`, `transfers`, `categories`, `budgets` and `reports`. Each feature has the same four layers (router → service → repository → models). A shared `core` package holds the cross-cutting services.
- The API process is **stateless** (NFR-PERF-04). It handles requests synchronously (ADR-0002), and it scales by running more identical containers (ADR-0012).
- **PostgreSQL is the only stateful component.** It holds all business data and all security state: users, token families, refresh tokens, password reset tokens and rate-limit counters (NFR-PERF-04, ADR-0005, ADR-0007).
- **One container image** runs in every environment, configured only by environment variables (NFR-DEP-03). Schema migrations run as a **separate job** from the same image (ADR-0012).
- The only outbound integration is **SMTP**, used for password reset emails through a pluggable email backend (FR-AUTH-11, ADR-0011).

## 3. Architectural drivers

The design is shaped mainly by these quality attributes (detailed in the architecture proposal, section 4):

| Priority | Quality attribute | Main response | ADRs |
|---|---|---|---|
| 1 | Correctness of money | Balances derived on read; transfers as two ledger entries; exact decimals; one reporting module | 0003, 0004, 0010 |
| 2 | Security and data isolation | Validated JWT access tokens, rotating refresh tokens in families, user-scoped repositories, rate limits | 0005, 0006, 0007 |
| 3 | Integrity under failure | Service-owned transactions, constraints in the database | 0008 |
| 4 | Maintainability and learnability | Modular monolith, identical layers, synchronous stack | 0001, 0002 |
| 5 | Testability | Injectable clock and email backend, real PostgreSQL in tests | 0011, 0013 |
| 6 | Performance at small-to-medium scale | Indexed aggregation, stateless scaling, performance measured on 50,000 transactions | 0003, 0012 |
| 7 | Deployability | One image, separate migration step, CI pipeline | 0012, 0014 |

Fixed constraints (SRS 1.3, 8.4): Python 3.12+, FastAPI, PostgreSQL 16+, SQLAlchemy 2.x with Alembic, Pydantic v2, Pytest, Docker and Docker Compose. One developer, phase by phase. The system must be hostable on a low-cost container platform.

---

## 4. System Context (C4 Level 1)

```mermaid
flowchart TB
    user(["<b>End user</b><br/>[Person]<br/>Records and reviews personal finances<br/>through a client application"])
    clientdev(["<b>Client developer</b><br/>[Person]<br/>Builds web, mobile or CLI clients<br/>against the published API"])
    operator(["<b>Operator</b><br/>[Person]<br/>Deploys, runs migrations,<br/>watches health and logs"])

    pfms["<b>Personal Finance Management System</b><br/>[Software system]<br/>REST API: accounts, transactions, transfers,<br/>categories, budgets, reports, authentication"]

    clientapp["<b>Client application</b><br/>[External software system]<br/>Web, mobile or CLI; not part of v1.0"]
    smtp["<b>SMTP email service</b><br/>[External software system]<br/>Any SMTP provider in production<br/>(Mailpit stands in during development)"]
    mailbox["<b>User's mailbox</b><br/>[External software system]"]

    user -- "Uses" --> clientapp
    clientapp -- "Calls /api/v1<br/>[JSON over HTTPS]" --> pfms
    clientdev -- "Reads OpenAPI docs<br/>[HTTPS]" --> pfms
    operator -- "Deploys and operates;<br/>reads health and logs" --> pfms
    pfms -- "Sends password reset emails<br/>[SMTP]" --> smtp
    smtp -- "Delivers email" --> mailbox
    user -- "Reads reset email" --> mailbox
```

### 4.1 People

| Person | Relationship with PFMS | SRS reference |
|---|---|---|
| End user | Anonymous visitor or standard user. Reaches the API only through a client application. Can access only their own data. | 3.1, 3.2 |
| Client developer | Reads the interactive OpenAPI documentation (Swagger UI, ReDoc) to build clients. | 3.1, NFR-API-03 |
| Operator | An infrastructure responsibility, not an application role. Deploys the image, runs migrations, checks the health endpoint and reads structured logs. | 3.1, NFR-DEP-04, NFR-REL-06, NFR-OBS-01 |

v1.0 has no administrator role (D-02). An administrator would be a future application role, not the operator.

### 4.2 External systems

| External system | Why PFMS depends on it | Direction | Failure impact |
|---|---|---|---|
| Client application | The only way end users reach the API. Not built in v1.0. | Inbound | None on PFMS itself. |
| SMTP email service | Delivers password reset messages (FR-AUTH-09, FR-AUTH-11). The production provider is a deployment choice (SRS 8.2). In development, the Mailpit container stands in for it and nothing leaves the machine (section 5). | Outbound | Reset emails are not delivered. The failure is logged safely, and the user can request another email (ADR-0011). Every other feature keeps working. |
| User's mailbox | Where the reset email arrives. Outside PFMS's control. | None (via SMTP) | Same as above. |

PFMS calls **no other external service**. Exchange rates, bank integrations and online breached-password checks are out of scope. The breached-password list ships with the application (PWD-05, PWD-08).

---

## 5. Containers (C4 Level 2)

```mermaid
flowchart TB
    clientapp["<b>Client application</b><br/>[External system]<br/>Web, mobile or CLI"]
    operator(["<b>Operator</b><br/>[Person]"])
    smtp["<b>SMTP email service</b><br/>[External system]<br/>Production provider"]
    proxy["<b>TLS-terminating proxy</b><br/>[Platform-provided infrastructure, not owned by PFMS]<br/>Hosting platform or reverse proxy;<br/>terminates HTTPS, forwards HTTP to the API"]

    subgraph pfms["Personal Finance Management System"]
        direction TB
        api["<b>API application</b><br/>[Container: Python 3.12, FastAPI, Uvicorn]<br/>Modular monolith; stateless; one process per container;<br/>runs as non-root; 1..N identical replicas"]
        migrate["<b>Migration job</b><br/>[Container: same image, one-off]<br/>Runs Alembic migrations before each release"]
        db[("<b>PostgreSQL 16</b><br/>[Container: database]<br/>Business data, users, token families,<br/>refresh and reset tokens, rate-limit counters")]
        mailpit["<b>Mailpit</b><br/>[Container: development only]<br/>Captures outgoing email; web inbox for developers"]
    end

    clientapp -- "REST /api/v1, OpenAPI docs<br/>[JSON over HTTPS]" --> proxy
    proxy -- "Forwards requests<br/>[HTTP]" --> api
    api -- "Reads and writes<br/>[SQL via SQLAlchemy and psycopg 3]" --> db
    migrate -- "Applies schema migrations<br/>[SQL DDL via Alembic]" --> db
    api -- "Password reset email, production<br/>[SMTP]" --> smtp
    api -. "Password reset email, development<br/>[SMTP]" .-> mailpit
    operator -- "Runs before each release" --> migrate
    operator -- "Deploys; reads health<br/>endpoint and logs" --> api
```

Solid arrows apply in every environment where the component exists. The dotted arrow applies only in development.

### 5.1 Container responsibilities

| Container | Responsibilities | Holds state? | Key requirements and ADRs |
|---|---|---|---|
| **TLS-terminating proxy** | Terminates HTTPS in production and forwards plain HTTP to the API containers. Provided by the hosting platform or a reverse proxy; PFMS does not build it. The API trusts forwarded headers only from configured proxy addresses. | No | SEC-DATA-01, ADR-0012 |
| **API application** | Serves every `/api/v1` endpoint, the OpenAPI docs and the health endpoint. Its responsibilities: <br/>- authenticate (JWT access tokens) and authorize (user-scoped data access);<br/>- validate input with Pydantic;<br/>- apply business rules in services;<br/>- run each business operation in one database transaction;<br/>- compute balances and reports with SQL aggregation;<br/>- enforce rate limits;<br/>- send reset emails from a background task after responding;<br/>- write structured JSON logs with request IDs and redaction. | **No.** All shared state is in PostgreSQL, so any replica can serve any request. | NFR-MNT-01, NFR-PERF-04, NFR-OBS-01/02, ADR-0001, 0002, 0005 to 0011 |
| **Migration job** | Runs `alembic upgrade head` once per release, before the new API version starts. Same image as the API. Never runs at API startup. | No | NFR-REL-04, NFR-DEP-04, ADR-0012 |
| **PostgreSQL 16** | The single source of truth: <br/>- users, accounts, ledger entries (income, expense, transfer legs), transfers, categories and budgets;<br/>- token families and refresh tokens;<br/>- password reset tokens;<br/>- rate-limit counters. <br/>Enforces integrity with foreign keys, unique, NOT NULL and check constraints. Provides the row locks that serialise token rotation, revocation, sign-in and password change. | **Yes, the only stateful container** | NFR-REL-02/03, NFR-PERF-04, ADR-0003, 0004, 0005, 0007, 0008 |
| **Mailpit** | Development only. Receives every outgoing email over SMTP and shows it in a local web inbox, so no message leaves the developer's machine. The API refuses to start in production if Mailpit or the in-memory backend is configured. | Not business state | FR-AUTH-11, NFR-DEP-02, ADR-0011 |

Inside the API container, the modular monolith is organised like this (details in D2):

| Part | Contents |
|---|---|
| Feature modules | `auth` (users, token families, refresh tokens, password reset), `accounts`, `transactions`, `transfers`, `categories`, `budgets`, `reports` (read-only) |
| Layers inside each feature | Router (HTTP, validation) → Service (business rules, transaction boundary) → Repository (user-scoped SQL, never commits) → Models (ORM mappings) |
| `core` | Configuration, database session, security, currency registry, clock, domain errors and error mapping, logging, email backend, rate limiter |

### 5.2 Containers per environment

| Container | Development (Docker Compose) | Test (CI) | Production |
|---|---|---|---|
| TLS-terminating proxy | Not used (local HTTP) | Not used | Platform or reverse proxy |
| API application | 1 container | Run by the test suite | 1..N replicas |
| Migration job | `docker compose run` one-off | Run once per test session (ADR-0013) | One-off before each release |
| PostgreSQL 16 | Compose `db` service | CI service container | PostgreSQL 16 instance (hosting choice is made in D7) |
| Email | Mailpit container | In-memory backend, no container | Production SMTP provider |

All environments use the same image, configured by environment variables (NFR-DEP-03).

---

## 6. Communication and data flows

### 6.1 Protocols

| From | To | Protocol | Notes |
|---|---|---|---|
| Client application | Proxy | HTTPS, JSON | `/api/v1` resources, `/docs` and `/redoc`, the health endpoint. Bearer access token in the `Authorization` header (ADR-0005). |
| Proxy | API | HTTP | Inside the platform's private network. |
| API | PostgreSQL | PostgreSQL wire protocol (psycopg 3), parameterised SQL through SQLAlchemy | One session per request (ADR-0008). No string-built SQL (SEC-DATA-04). |
| Migration job | PostgreSQL | PostgreSQL wire protocol | DDL changes from versioned Alembic migrations. |
| API | SMTP server or Mailpit | SMTP | Only from the password reset background task (ADR-0011). |

There is **no communication between API replicas**. They coordinate only through PostgreSQL, using transactions and row locks.

### 6.2 Typical authenticated request

1. The client sends an HTTPS request with a Bearer access token.
2. The proxy terminates TLS and forwards the request to any API replica.
3. In the API:
   - The router validates the input.
   - The `current_user` dependency verifies the JWT: signature, `HS256`, `kid`, `iss`, `aud`, `exp`, `iat` and `typ=access` (ADR-0005).
   - The service applies the business rules inside one database transaction (ADR-0008).
   - Repositories filter every query by the user (ADR-0006).
4. PostgreSQL executes the SQL. Balances and report figures are computed by aggregation at that moment (ADR-0003, ADR-0010).
5. The API returns JSON. Money is returned as strings with currency codes (NFR-API-05). Errors use RFC 9457 Problem Details (ADR-0009).

### 6.3 Security state flows

All security state lives in PostgreSQL and never in API memory:

- **Sign-in:** the API verifies the Argon2id hash, then creates a new **token family** and its first refresh token. The access token is a signed JWT and is not stored.
- **Refresh:** the API locks the token's family row and then either:
  - rotates the token (marks the old one used and issues its successor), or
  - returns 401, revoking the family first if the token shows genuine reuse.

  Revoking a **token family** makes every refresh token in it unusable at once (ADR-0005).
- **Sign-out, password change and password reset** revoke token families. Row locks on the user and family records serialise them against concurrent sign-ins and rotations (ADR-0005).
- **Rate limiting** reads and updates counters in PostgreSQL, so limits hold across every API replica (ADR-0007).

### 6.4 Password reset email flow

1. The API validates the request, updates the per-email rate-limit counter and looks up the user.
2. It returns the same **202 Accepted** response for every email.
3. **After** the response, a background task in the same API process creates the reset token (stored only as a hash) and sends the email over SMTP.
4. A delivery failure is logged without the token, the link, the email body or the address.
5. A process crash after the 202 can lose the email. This is an accepted v1.0 limitation; the user can request again (ADR-0011).

### 6.5 Operational flows

- **Release:** the operator runs the migration job, then rolls out the new API image (ADR-0012).
- **Health:** the health endpoint reports application and database status (NFR-REL-06).
- **Logs:** structured JSON logs with a request ID. Passwords, tokens, reset links and email bodies are redacted (NFR-OBS-01, NFR-OBS-02).

---

## 7. System boundaries

### 7.1 Inside the boundary (built and owned by this project)

- The API application (all feature modules and `core`).
- The database schema and its migrations, applied by the migration job.
- The container image, the Docker Compose definition and the CI pipeline (ADR-0014).
- The bundled breached-password list (PWD-08).

### 7.2 Outside the boundary (used, not built)

| Item | Owner | What PFMS relies on |
|---|---|---|
| Client applications | Client developers | They call the documented API correctly and keep tokens safe. |
| TLS-terminating proxy | Hosting platform | It terminates TLS and forwards correct headers. |
| PostgreSQL server software | PostgreSQL project, run by the platform or Compose | Transactions, constraints, `NUMERIC`, row locks, `READ COMMITTED` behaviour. |
| SMTP provider | Chosen at deployment (SRS 8.2) | It accepts messages for delivery. |
| Secret storage | Environment or platform secret manager | It supplies the JWT signing keys, database password and SMTP credentials (SEC-DATA-02). |
| Mailpit | Third-party tool | Development only; never in production (FR-AUTH-11). |

### 7.3 Explicitly out of scope (SRS 8.2)

Frontend, administrator role, currency conversion, bank integrations, recurring transactions (Could), multi-factor authentication, email verification and file uploads. None of these appear in the diagrams.

---

## 8. Architecture decisions

| ADR | Decision |
|---|---|
| 0000 | Record architecture decisions |
| 0001 | Modular monolith by feature, four layers per feature |
| 0002 | Synchronous request handling and data access |
| 0003 | Balances computed on read, with measured performance validation |
| 0004 | Transfers as a record owning two ledger entries |
| 0005 | Authentication tokens: validation, separation, token families, atomic rotation, key management |
| 0006 | Central current-user dependency, user-scoped repositories |
| 0007 | Rate limiting with PostgreSQL counters |
| 0008 | Session per request, service-owned transactions |
| 0009 | Domain errors as RFC 9457 Problem Details |
| 0010 | Reports computed on request in one read-only module |
| 0011 | Clock, currency registry, email backend, validated configuration; background reset email |
| 0012 | Container runtime, separate migration step, TLS at the platform |
| 0013 | Test architecture on real PostgreSQL |
| 0014 | uv, GitHub Actions, Ruff security rules |

## 9. Related documents

- `docs/requirements.md`: SRS v0.3 (baseline).
- `docs/architecture/architecture-proposal.md`: Phase 2 decision history.
- `docs/adr/`: ADR-0000 to ADR-0014.
- Next deliverables: D2 components, D3 domain model, D4 runtime scenarios, D5 API design, D6 cross-cutting concerns, D7 deployment, D8 testing, D10 traceability.

## 10. Revision history

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-13 | First draft: context and container diagrams, responsibilities, data flows, boundaries. |
| 0.2 | 2026-12-13 | Container diagram: TLS-terminating proxy moved outside the PFMS boundary as platform-provided infrastructure, consistent with section 7.2. |
