# D2: Component Architecture

| Field | Value |
|---|---|
| Document | Component architecture (C4 Level 3 for the API application) |
| Phase | 2: System Architecture, deliverable D2 |
| Version | 0.7 revision 2 (reconciliation of six owner-listed items, with three review corrections; see section 13) |
| Status | **Accepted** (approved by the owner on 2026-12-13). Version 0.6 was approved by the owner on 2026-12-13 after independent review and is kept unchanged in `02-component-architecture.md`. Owner-approved proposals and review corrections from versions 0.1 to 0.6 are recorded as ADR-0015 to ADR-0022 (section 9); ADR-0022 is superseded by ADR-0023. |
| Date | 2026-12-13 |
| Baseline | SRS v0.3, architecture overview (D1) v0.2, data architecture (D3) v0.7, ADR-0000 to ADR-0032. Version 0.7 reconciles only the items listed in section 13; the reconciliation items not yet applied are listed in section 12.1. Where this document conflicts with an accepted ADR, the ADR is binding until a later version of this document incorporates it. |
| Author | Eyad Mohamed Hosni (owner), drafted with Claude |

---

## 1. Purpose and scope

D1 shows the API application as one container. This document opens that container and defines:

- the feature modules and the shared `core` package;
- the four layers inside each feature and what belongs in each;
- which code may depend on which, so there are no circular dependencies;
- the lifecycle of a request;
- a representative directory structure;
- how the structure supports testing, maintenance and future features.

Out of scope: tables and columns (Phase 3), the endpoint catalogue (D5), runtime sequences for every flow (D4), and cross-cutting details such as log formats (D6).

**Notation.** Statements marked with an ADR number restate an accepted decision. Proposals P-01 to P-06 from version 0.1 were approved by the owner and are now ADR-0015 to ADR-0019. The corrections from the owner's review of version 0.1 are ADR-0020 to ADR-0022 (section 9); ADR-0022 has since been superseded by ADR-0023. Open questions are marked **Q-nn** (section 12).

---

## 2. Overview of the API application

```mermaid
flowchart TB
    main["<b>app.main</b><br/>Composition root: settings, middleware,<br/>exception handlers, router registration, ADR-0018 wiring"]
    features["<b>Feature modules</b> (each: router → service → repository → models)<br/>auth · accounts · transactions · transfers<br/>categories · budgets · reports (read-only)"]
    ledger["<b>ledger</b><br/>Internal domain module, no HTTP routes (ADR-0015)<br/>Ledger entries, balance query"]
    core["<b>core</b> (shared, no feature knowledge)<br/>config · db · security · identity · clock · currency<br/>money · errors · logging · email · rate_limit · http"]

    main --> features
    features --> ledger
    features --> core
    ledger --> core
```

The application has three kinds of package:

| Kind | Packages | Has HTTP routes? | May import |
|---|---|---|---|
| Feature modules | `auth`, `accounts`, `transactions`, `transfers`, `categories`, `budgets`, `reports` | Yes | `core`, `ledger`, and lower features according to section 5 |
| Internal domain module | `ledger` (ADR-0015) | No | `core` only |
| Shared kernel | `core` | No | Third-party libraries only, never a feature or `ledger` |

`app.main` is the composition root. It is the only place that knows every module, and it wires them together.

---

## 3. Feature modules and responsibilities

### 3.1 Summary

| Module | Responsibility | Main requirements | Owns (conceptual entities) |
|---|---|---|---|
| `auth` | Registration, sign-in, token refresh and sign-out, profile, password change, password reset, account deletion, rate-limited endpoints, the `current_user` dependency | FR-AUTH-01 to 09, FR-AUTH-11, PWD-01 to 08, SEC-AUTH-01 to 07, NFR-MNT-06 | User, TokenFamily, RefreshToken, PasswordResetToken |
| `accounts` | Create, list, view, rename, archive, unarchive and delete accounts; currency and archive rules; current balance of one account | FR-ACC-01 to 07 | Account |
| `ledger` (internal, ADR-0015) | The single ledger of entries (`income`, `expense`, `transfer_out`, `transfer_in`), the balance query (ADR-0003), "does this account have entries", category reassignment of entries | FR-ACC-04, FR-ACC-06, FR-ACC-08, ADR-0003, ADR-0004 | LedgerEntry |
| `transactions` | Income and expense: create, view, update, delete, list with filters, sort, search and pagination; category type match; date rule | FR-TXN-01 to 09 | Income and expense entries, through `ledger` |
| `transfers` | Create, view, update, delete and list transfers; same user, same currency, both accounts active; both legs written together | FR-TRF-01 to 07 | Transfer (which owns two ledger entries) |
| `categories` | System categories (read-only), user categories (create, rename, delete), uniqueness rules, delete with replacement | FR-CAT-01 to 05 | Category |
| `budgets` | Budgets per category, currency and month; progress (spent, remaining, percentage, status); copy month (Should) | FR-BUD-01 to 06 | Budget |
| `reports` | Read-only reports and dashboard; owns the FR-REP-00 performance-figure queries reused by budgets | FR-REP-00 to 06, ADR-0010 | Nothing (reads other modules' data) |

### 3.2 Notes per module

**auth.** This module implements the complete token model of ADR-0005:

- **Tokens.** A token family is created at sign-in. Refresh tokens rotate under the family row lock. Genuine reuse revokes the family. Sign-out, password change and password reset revoke families. Sign-in takes `FOR SHARE` on the user row and password change takes `FOR UPDATE`.
- **JWT handling.** Issuing and verifying access tokens uses primitives from `core.security`. The `current_user` FastAPI dependency lives in `auth`, because it loads the User entity. It hands other features only an immutable `core.identity.UserContext` (user ID, time zone, default currency), never the ORM User (ADR-0016).
- **Password rules.** The password policy (PWD-01 to 07) and the bundled breached-password list (PWD-08) live in this module.
- **Password reset.** The flow follows ADR-0011. The request path returns 202. A background task then creates the reset token and sends the email through `core.email`.
- **Rate limits.** Sign-in and both reset endpoints call `core.rate_limit` (ADR-0007). There are exactly four scopes (ADR-0023 item 2). Every subject is an HMAC under the same versioned keys and rotation (ADR-0023 items 2, 3 and 7), and no raw email or IP address is stored.
  - **Email-keyed counters.** `sign_in` and `reset_request` are keyed by an HMAC of the email in the request, normalised by `core.identity.normalize_email`, the same function used for identity lookup (ADR-0023 item 1). `reset_complete` (account-based) is keyed by an HMAC of the normalised email of the account that the submitted reset token's row belongs to (ADR-0023 item 12).
  - **IP-keyed counter.** `reset_complete_ip` is keyed by an HMAC of the client IP address. It is not linked to any user. How a trusted client address is obtained behind the proxy, how IPv6 addresses are grouped, and the textual form passed to the HMAC are decided in D6 and D7 (ADR-0023 item 13).
  - **Reset completion** applies `reset_complete_ip` always, and `reset_complete` as well only when the hash of the submitted token matches a reset-token row, even an expired one. The same applicable set is used for the check and for the increment; a request refused with 429 and a successful completion increment nothing (ADR-0023 item 12, D3 DQ-09).
  - Failed sign-in counters, failed reset-completion counters (the whole applicable set, ADR-0023 item 14) and reuse revocation survive the error response through ADR-0021.
- **Role and status.** The `role` and `status` fields exist on User, but no input schema exposes them (NFR-MNT-06, ADR-0006).
- **Account deletion** (FR-AUTH-08) deletes the user. Every user-owned record goes with it through ownership cascades, so `auth` does not depend on every other feature (ADR-0017). In the same transaction, the user's email-keyed rate-limit counters (`sign_in`, `reset_request`, `reset_complete`) are deleted explicitly. `reset_complete_ip` counters are not linked to a user and expire through the bounded sweep (ADR-0023 items 9 and 10).

**accounts.** This module checks that a currency is allowed through `core.currency`. It asks `ledger` whether an account has entries before a permanent delete (FR-ACC-06) or a currency change (FR-ACC-07). It gives other features one service operation: "get this user's account and confirm that it accepts new entries", meaning it is owned and not archived (FR-ACC-05).

**ledger (internal, ADR-0015).** This module is the one home of the ledger-entry concept from ADR-0004, and the owner of the ADR-0003 balance query. It has no routes and no business workflows. Features call it to write or read entries. It does not import any feature. It also provides the entry-side implementation of the ADR-0018 category reassignment interface.

**transactions.** For each create or update, the service:

- resolves the account through the `accounts` service (owned, not archived; the currency comes from the account);
- resolves the category through the `categories` service (visible to the user, with a type matching the transaction type);
- checks the date against the user's today, from `core.clock` and the time zone in the `UserContext` (FR-TXN-08);
- writes the entry through `ledger`.

**transfers.** The service resolves both accounts through `accounts` and checks that they are different, both active and in the same currency. It then writes the Transfer and its two legs through `ledger` in one transaction (ADR-0004, ADR-0008).

**categories.** System categories are visible to everyone and cannot be changed (FR-CAT-02). Delete-with-replacement (FR-CAT-05) runs in one transaction. Each module that holds category references does its own reassignment through an interface owned by `categories` (ADR-0018). This avoids a circular dependency between `categories` and `budgets`.

**budgets.** The service validates the category through the `categories` service, which must return an expense category. Spent amounts come from the FR-REP-00 helper in `reports.queries`, as ADR-0010 requires, so budgets, reports and the dashboard cannot disagree. Status thresholds (FR-BUD-05) are a pure function inside `budgets`.

**reports.** The read-only module from ADR-0010, in two parts:

- `reports.queries` holds the aggregation queries: performance figures, which read only `income` and `expense` entries, and per-currency balance totals, which use the `ledger` balance query.
- `reports.service` builds report responses and the dashboard. For the dashboard's budget section, it calls the `budgets` service, which in turn uses `reports.queries` (sections 5.1 and 5.3).

---

## 4. Layers inside a feature

### 4.1 Responsibilities

```mermaid
flowchart TB
    subgraph feature["One feature module"]
        direction TB
        router["<b>Router</b> (router.py)<br/>HTTP only: path, method, status code<br/>Parses and validates input with schemas<br/>Injects UserContext (current_user), session, clock<br/>Calls one service operation, shapes the response"]
        schemas["<b>Schemas</b> (schemas.py)<br/>Pydantic request and response models<br/>Unknown fields rejected; no server-controlled fields"]
        service["<b>Service</b> (service.py)<br/>Business rules and cross-entity checks<br/>Owns transaction completion (ADR-0020)<br/>Calls own repository, other features' services, ledger<br/>Raises domain errors; no HTTP knowledge"]
        repository["<b>Repository</b> (repository.py)<br/>All SQL through SQLAlchemy<br/>Every query scoped by owner ID<br/>Adds, queries, flushes; never commits"]
        models["<b>Models</b> (models.py)<br/>SQLAlchemy ORM mappings<br/>No logic beyond mapping"]
    end
    db[("PostgreSQL")]

    router --> schemas
    router --> service
    service --> repository
    repository --> models
    repository --> db
```

| Layer | Contains | Must not contain |
|---|---|---|
| **Router** | Route functions; dependency injection (`current_user`, session, clock, settings); mapping a service result to a response schema; HTTP status codes | Business rules, SQL, transaction control, try/except around domain errors (handled centrally, ADR-0009) |
| **Schemas** (part of the router layer) | Request models that check syntax (types, lengths, ranges, formats, currency allow-list via `core.currency`, money as `Decimal` with 2 places); response models (money serialised as strings, NFR-API-05) | Database access, rules that need other data (for example "category type matches") |
| **Service** | Use cases, one public method per business operation; semantic validation; calls to other features' services; transaction completion through the `core.db` helper for router-facing use cases only (ADR-0008, ADR-0020); domain errors (ADR-0009) | `HTTPException`, request or response objects, raw SQL, the ORM User from `auth` (outside `auth`), commits in methods called by other services |
| **Repository** | Typed query methods that take the owner's ID; flush to get IDs; row locks when an ADR requires them (for example `FOR UPDATE` on TokenFamily, ADR-0005) | Commits, business decisions, calls to services |
| **Models** | ORM classes, column types (`NUMERIC` for money), constraints declared for migrations | Imports of services, repositories or other features' models (foreign keys refer to table names as strings, ADR-0019) |

Not every module needs every file. `reports` has no models and uses `queries.py` in place of a repository. `ledger` has no router and no schemas.

### 4.2 Where each concern belongs

| Concern | Where | Reference |
|---|---|---|
| Syntactic validation (types, lengths, formats, ranges, pagination limits, currency code) | Schemas, at the router boundary | SEC-DATA-03, FR-CUR-03 |
| Mass-assignment protection | Schemas: only client-settable fields; unknown fields rejected | SEC-AUTHZ-04, ADR-0006 |
| Authentication | `current_user` dependency (JWT checks from ADR-0005) | ADR-0005, ADR-0006 |
| Object-level authorization | Repository: every lookup by ID **and** owner. "Not found" and "not yours" are the same `NotFound`, giving 404 | SEC-AUTHZ-01/02, ADR-0006 |
| Future role checks | `current_user` dependency (single place) | NFR-MNT-06, SEC-AUTHZ-03 |
| Business rules (category type, archived account, same currency, date not after user's today, budget uniqueness) | Service | NFR-MNT-01 |
| Transaction completion | Service, through the `core.db` helper (one commit per operation; nested service calls join; repositories only flush) | ADR-0008, ADR-0020 |
| Security state that must survive an error (failed sign-in and reset-completion counters, reuse revocation) | `core.db` "persist security state, then raise" operation, called only by `auth` | ADR-0021 |
| Money format at the API boundary | `core.money` types in every schema: `Money`, and `AggregateMoney` for computed aggregates in responses (section 4.3) | NFR-API-05, NFR-REL-03, D3 DQ-08 |
| Integrity backstop | Database constraints, designed in Phase 3 | NFR-REL-02 |
| Error to HTTP mapping | Central exception handlers in `core.errors`, registered in `app.main` | ADR-0009 |
| Logging with request ID and redaction | `core.logging` and request middleware | NFR-OBS-01/02 |

### 4.3 Money contract (binding requirement for D5 and D6)

The SRS requires money to be sent and returned as strings, with exact decimals end to end (NFR-API-05, NFR-REL-03, FR-TXN-03). Pydantic's `Decimal` fields accept JSON numbers by default, so the contract is enforced deliberately:

1. **Two types in `core.money`** (D3 DQ-08, section 5.3):
   - **`Money`** is used for every monetary field in request bodies and query parameters (for example amount-range filters), and for every individual stored value in responses: transaction and transfer amounts, budget amounts and opening balances.
   - **`AggregateMoney`** is used only in responses, for computed aggregates: account balances, balance totals, income, expense and net figures, spending by category, monthly trends and budget spent (D3 section 5.3), and the computed **budget remaining**. Budget remaining is derived as the budget amount minus budget spent; because spent is an aggregate, remaining can fall outside the individual limit, so it is treated as an aggregate. The budget amount itself is a stored individual value and stays `Money`. `AggregateMoney` is never accepted as input. Items 2 and 3 apply to `Money` input only; item 4 states the rules and range of each type; items 5 to 7 apply to both types.
2. **Input must be a JSON string.**
   - A before-validator rejects any other JSON type with a 422 that names the rule: numbers, booleans, and null on required fields.
   - Because numbers are rejected before conversion, a JSON number can never pass through a `float`.
3. **Strict format.**
   - Optional leading minus sign, 1 to 12 integer digits, optionally a dot and 1 or 2 decimal digits.
   - No exponent, `NaN`, `Infinity`, leading `+`, thousands separators or surrounding whitespace.
   - The string is converted with `Decimal(str)`.
4. **Per-field rules.**
   - Amounts are strictly positive (FR-TXN-01, FR-TRF-01, FR-BUD-01).
   - An opening balance may be negative (FR-ACC-01).
   - The absolute value is at most 999,999,999,999.99 (FR-TXN-03, D3 C-14). This limit applies to inputs and stored values.
   - **Aggregates** (`AggregateMoney`, including budget remaining) may exceed that limit. Their supported range is an absolute value of at most 999,999,999,999,999,999.99 (`NUMERIC(20,2)`, D3 DQ-08, C-26). The service checks each aggregate against this range after computing it and before returning it. A value outside the range produces a controlled error, never an unhandled exception or a silently rounded value. Its status code and error code are defined in D5 and D6 (D3 F-04).
5. **Output.** A JSON serialiser writes the value as a string with exactly two decimals (for example `"12.50"`), always alongside its currency code.
6. **OpenAPI.** Both types are documented as `type: string`, never as `number`, each with its own pattern and examples (NFR-API-03):

   | Type | Direction | Pattern | Example | Range |
   |---|---|---|---|---|
   | `Money` | Input (request bodies, query parameters) | `^-?[0-9]{1,12}(\.[0-9]{1,2})?$` (item 3) | `"12.5"`, `"-300.00"` | Absolute value at most 999,999,999,999.99; per-field sign rules (item 4) |
   | `Money` | Output (individual stored values) | `^-?[0-9]{1,12}\.[0-9]{2}$` | `"12.50"` | Same as input |
   | `AggregateMoney` | Output only | `^-?[0-9]{1,18}\.[0-9]{2}$` | `"1234567890123456.78"` | Absolute value at most 999,999,999,999,999,999.99 (item 4) |

   - `Money` keeps its existing input constraints (items 2 to 4). The pattern alone does not express the per-field sign rules, which are documented on each field.
   - `AggregateMoney` allows up to 18 integer digits and always exactly two decimals. It appears only in response schemas, so it is never parsed from a request.
   - Both types are JSON strings in both directions. No JSON number is accepted or produced, and no value passes through `float` (items 2 and 7).
7. **Internally.**
   - Money is stored as PostgreSQL `NUMERIC` and loaded as `Decimal`. Aggregates stay `Decimal`.
   - Converting money to `float` is forbidden, and the review checklist covers it.
8. **Tests.** AC-05, plus tests that a JSON number, an exponent and three decimal places are each rejected with 422. For aggregates, D3 T-AGG-1 (a total above the individual limit but inside the aggregate range is returned exactly) and T-AGG-2 (a total outside the aggregate range returns the controlled error).

---

## 5. Dependencies

### 5.1 Rules (ADR-0019)

1. **Layer direction.**
   - A router imports its own module's schemas and service.
   - A service imports its own repository, the services of lower modules (rule 3), and `core`.
   - A repository imports its own models and `core`.
   - Models import only `core`: the declarative base and shared types. Foreign keys refer to other modules' tables by name, and no ORM relationship crosses modules.
   - Nothing imports a layer above it.
2. **Cross-feature calls go through services** (ADR-0001). A feature never imports another feature's repository, except where listed in rule 4.
3. **A fixed module order governs service-to-service calls**, including calls into `ledger`. A service may call only the services of modules in a **lower** rank. Modules of the same rank do not call each other. This makes cycles impossible by construction.

| Rank | Modules |
|---|---|
| 0 | `core` |
| 1 | `ledger` (internal), `auth` |
| 2 | `categories`, `accounts` |
| 3 | `transactions`, `transfers`, `reports.queries` |
| 4 | `budgets` |
| 5 | `reports.service` |

4. **Explicit exceptions** to the rules above:

| ID | Exception | Basis |
|---|---|---|
| E1 | Every router may use `auth.dependencies.current_user` and `core`. A router calls only its own module's service. | ADR-0006, ADR-0016 |
| E2 | Services outside `auth` receive the user only as a `core.identity.UserContext` (user ID, time zone, default currency) or its plain values. They never import `auth.models` and never call the `auth` service. | ADR-0016 |
| E3 | `reports.queries` may read any module's models. `budgets.service` may call `reports.queries` for spent amounts. | ADR-0010 |
| E4 | `categories` defines the reassignment interface. `ledger` and `budgets` implement it structurally, without importing `categories`. Only `app.main` wires them. | ADR-0018 |
| E5 | `app.main` (composition root), the Alembic model registry and the tests sit outside the order and may import any module. | ADR-0019 |
| E6 | `auth` is called by no other service. Its only outward surface is the `current_user` dependency and `UserContext`. | ADR-0016 |

The service-call graph that results (arrows point from caller to callee; every arrow points to a lower rank):

```mermaid
flowchart BT
    core["<b>core</b> (rank 0)"]
    auth["<b>auth</b> (rank 1)<br/>called by no service (E6)"]
    ledger["<b>ledger</b> (rank 1, internal)"]
    categories["<b>categories</b> (rank 2)"]
    accounts["<b>accounts</b> (rank 2)"]
    transactions["<b>transactions</b> (rank 3)"]
    transfers["<b>transfers</b> (rank 3)"]
    reportsq["<b>reports.queries</b> (rank 3)<br/>read-only data access"]
    budgets["<b>budgets</b> (rank 4)"]
    reportss["<b>reports.service</b> (rank 5)"]

    auth --> core
    ledger --> core
    categories --> core
    accounts --> ledger
    transactions --> accounts
    transactions --> categories
    transactions --> ledger
    transfers --> accounts
    transfers --> ledger
    reportsq --> ledger
    budgets --> categories
    budgets --> reportsq
    reportss --> reportsq
    reportss --> budgets
    reportss --> accounts
```

Not drawn, because they are not service-to-service calls:
- every router's use of `current_user` (E1);
- the reassignment wiring in `app.main` (E4);
- `reports.queries` reading other modules' models (E3).

| Module | Rank | Calls (services or internal modules) | Called by |
|---|---|---|---|
| `core` | 0 | nothing | everyone |
| `ledger` | 1 | `core` | `accounts`, `transactions`, `transfers`, `reports.queries`; registered as a reassigner by `app.main` (E4) |
| `auth` | 1 | `core` | no service (E6); its `current_user` dependency is used by every router (E1) |
| `categories` | 2 | `core`; the registered reassigners, without importing them (E4) | `transactions`, `budgets` |
| `accounts` | 2 | `ledger`, `core` | `transactions`, `transfers`, `reports.service` |
| `transactions` | 3 | `accounts`, `categories`, `ledger`, `core` | nobody |
| `transfers` | 3 | `accounts`, `ledger`, `core` | nobody |
| `reports.queries` | 3 | `ledger`, `core`; reads models (E3) | `budgets`, `reports.service` |
| `budgets` | 4 | `categories`, `reports.queries`, `core` | `reports.service` |
| `reports.service` | 5 | `budgets`, `accounts`, `reports.queries`, `core` | nobody |

### 5.2 How features communicate

- **Synchronous, in-process service calls.** There are no events, message buses or HTTP calls between modules. A calling service passes the `UserContext` and the same Session. All work joins **one transaction**, which only the outermost, router-facing use case completes. Nested methods never commit (ADR-0008, ADR-0020).
- **Results are plain objects.** A service returns ORM entities or simple data objects to callers inside the application. Only routers convert results to response schemas.
- **Domain errors propagate unchanged.** For example, `accounts` raises `BusinessRuleViolation` for an archived account, and the transfer request fails with that error (ADR-0009).

### 5.3 Places where a cycle would naturally appear, and how it is avoided

| Natural cycle | Why it appears | Resolution |
|---|---|---|
| `accounts` ↔ `transactions` | Accounts need entries for balance and delete checks; transactions need accounts for ownership and archive checks. | Entries live in the internal `ledger` module, below both (ADR-0015). |
| `categories` ↔ `budgets` | Budgets validate categories; deleting a category must reassign budgets (FR-CAT-05). | `categories` defines a small reassignment interface. `ledger` and `budgets` implement it structurally, and `app.main` registers both implementations. `categories` never imports `budgets` or `ledger` (ADR-0018). |
| `budgets` ↔ `reports` | Budgets need spent amounts from the FR-REP-00 helper; the dashboard needs budget progress. | `reports` is split into `reports.queries` (low: data access only) and `reports.service` (top). `budgets` uses the first, and `reports.service` uses `budgets`. |
| `auth` ↔ every feature | Account deletion must remove all of a user's data (FR-AUTH-08, SEC-DATA-07). | Removal by database cascade from the user, so `auth` does not import any feature (ADR-0017). |
| Every feature → `auth.models` | Services need the user's ID, time zone and default currency. | Routers pass an immutable `core.identity.UserContext`; the ORM User never leaves `auth` (ADR-0016). |

### 5.4 Enforcement

- Code review checklist item: "no upward import, no cross-feature repository import".
- The proposal (section 3.3) noted that an automated import-linter check could be added later if useful. This document does not adopt one. See open question Q-01.

---

## 6. The shared `core` package

`core` contains technical building blocks used by every module. It knows nothing about any feature.

| Component | Responsibility | ADR / requirement |
|---|---|---|
| `core.config` | One Pydantic Settings object, validated at startup. Fails fast on: invalid currencies; a missing or short JWT key, or a development default key in production; a missing or short rate-limit HMAC key; the in-memory email backend or Mailpit host in production | ADR-0005, ADR-0011, ADR-0023, NFR-MNT-03, FR-CUR-02, FR-AUTH-11 |
| `core.db` | Engine and session factory; per-request Session dependency (`expire_on_commit=False`; closes with rollback, never commits); the transaction helper that completes router-facing use cases (section 7.1); the "persist security state, then raise" operation; the declarative base for models; separate sessions for background tasks | ADR-0002, ADR-0008, ADR-0020, ADR-0021 |
| `core.security` | Argon2id hashing and verification; JWT issue and verify (HS256 pinned, `kid` lookup among current and previous keys, `iss`, `aud`, `exp`, `iat`, `typ`, leeway); secure random token generation and SHA-256 hashing | ADR-0005, SEC-AUTH-01 |
| `core.identity` | `UserContext` (immutable: user ID, time zone, default currency); `normalize_email`, the single canonical email normalisation used for identity lookup and the email-keyed rate-limit scopes | ADR-0016, ADR-0023 |
| `core.clock` | `Clock` interface with system and fixed implementations; the single "user's today" function from a clock and an IANA time zone | ADR-0011, NFR-TST-06, FR-TXN-08 |
| `core.currency` | `CurrencyRegistry` built from configuration; the reusable currency type for schemas (case-insensitive input, upper-case output) | ADR-0011, FR-CUR-01 to 04 |
| `core.money` | The `Money` type: accepts JSON strings only, strict format, `Decimal` without float conversion, range and 2 places; serialises to a 2-decimal string; input pattern up to 12 integer digits and 1 or 2 decimals. The output-only `AggregateMoney` type for computed aggregates (including budget remaining): serialised as a string with up to 18 integer digits and exactly 2 decimals, within the wider aggregate range. Each type has its own OpenAPI pattern (section 4.3) | FR-TXN-03, NFR-REL-03, NFR-API-05, D3 DQ-08 |
| `core.errors` | Domain error classes and the RFC 9457 exception handlers, including conversion of FastAPI validation errors | ADR-0009 |
| `core.logging` | Structured JSON logging, request ID, redaction of tokens, Authorization headers and sensitive fields | NFR-OBS-01 to 03 |
| `core.email` | `EmailSender` interface with SMTP and in-memory implementations, selected by configuration | ADR-0011, FR-AUTH-11 |
| `core.rate_limit` | PostgreSQL-backed fixed-window counters keyed by HMAC subjects with key versions, in four scopes: three email-keyed and one IP-keyed (section 3.2); read-only aggregated check across key versions; atomic upsert increment under the current key, as a separate operation; bounded sweep of expired rows on each counter write; deletion of a user's email-keyed counters | ADR-0007, ADR-0023 |
| `core.http` | Request-ID middleware, security headers, CORS setup, trusted proxy headers, shared pagination parameters and page schema | SEC-DATA-05/06, ADR-0012, FR-TXN-05, NFR-PERF-03 |

`core.rate_limit` owns its counter storage, because rate limiting is a technical concern, not a feature. This is the only persistent data in `core`.

---

## 7. Request lifecycle

### 7.1 Session and transaction lifecycle (ADR-0020)

This lifecycle applies to **database-backed endpoints**: every endpoint whose route depends on `get_session`. The OpenAPI documentation endpoints and the health endpoint do not follow it (section 7.2).

| Question | Answer |
|---|---|
| Who creates the Session? | The `core.db` `get_session` dependency: **one Session per request**, with `expire_on_commit=False`. A Session borrows a pool connection when it first runs SQL, so this is not necessarily one connection per request. |
| Does `current_user` use the same Session as the service? | Yes. FastAPI caches the dependency within a request, so the router, `current_user` and the services all receive the same Session. |
| When does the transaction begin? | At the first SQL statement (SQLAlchemy autobegin). On protected endpoints this is usually `current_user` loading the user. On other database-backed endpoints it is the service's first statement. Nobody calls `session.begin()`. Under `READ COMMITTED` this early start makes nothing stale, and a plain SELECT takes no row locks. |
| Who completes it? | The **service** owns completion, not necessarily initiation. Router-facing write use cases run inside the `core.db` helper, which commits once. Nested service calls join the transaction and never commit. Repositories only flush. |
| What does the helper do on errors? | It rolls back and re-raises unchanged. If the commit itself fails, it rolls back and re-raises; known constraint violations become domain errors (ADR-0009) and anything else becomes a generic 500. It refuses to nest, so misuse fails in tests. |
| Read-only requests? | No helper. The autobegun transaction is rolled back when the Session closes. |
| What closes the Session? | The dependency at the end of the request. It rolls back anything uncommitted and **never commits**. |
| Can a request have more than one transaction? | Only where an ADR requires it: sign-in (ADR-0005 rule 25: read, then hashing outside any transaction, then a new transaction) and failure-persistent security state (ADR-0021). |
| Background tasks? | They use their own Session from `core.db`, never the request Session (ADR-0011, ADR-0020). |

### 7.2 General lifecycle of a request

Endpoints fall into three classes: public, refresh-token and protected. The class decides only how step 2 authenticates the request. The numbered lifecycle below is the common lifecycle for **database-backed** endpoints, subject to each endpoint's own flow:
- read-only use cases skip step 7;
- the authentication flows in section 7.4 use the transaction rules defined there.

OpenAPI documentation and the health endpoint follow only the steps listed under "Which steps apply".

| Class | Endpoints (final list in D5) | Authentication in step 2 |
|---|---|---|
| **Public** (no access token required) | Registration; sign-in; password-reset request; password-reset completion; health endpoint; OpenAPI docs | No `current_user`, no JWT check, no `UserContext`. The endpoint's own schema and service validate the input. Abuse protection comes from rate limits where the SRS requires them (ADR-0007, ADR-0023). |
| **Refresh-token endpoints** (public with respect to JWT) | Token refresh; sign-out | No `current_user`. The opaque refresh token in the JSON body is the credential and is checked by the `auth` service under the family lock (ADR-0005). |
| **Protected** | Every other endpoint: profile, password change, account deletion, accounts, transactions, transfers, categories, budgets, reports | `current_user` verifies the JWT (ADR-0005 rule 4), loads the user and builds the `UserContext` (ADR-0016), otherwise 401. |

**Which steps apply.** The table below lists every step that a **database-backed** endpoint goes through: all protected and refresh-token endpoints, and the public endpoints for registration, sign-in and password reset. Two public endpoints follow only the steps they actually need:
- **OpenAPI documentation** (Swagger UI, ReDoc and the schema document) is served by FastAPI. It uses only steps 1 and 10 (middleware and headers). It has no Session, no service call and no database transaction.
- **Health endpoint** reports application and database status (NFR-REL-06). It uses steps 1 and 10 plus the minimal database reachability check it exists for. It calls no feature service, does not use the transaction helper and changes no data. Its exact mechanism is defined in D6 and D7.

| Step | Where | What happens |
|---|---|---|
| 1 | Middleware (`core.http`, `core.logging`) | Assign request ID; trusted proxy headers; CORS; start structured log context |
| 2 | Router: dependencies | For database-backed endpoints, `get_session` creates the Session, and the clock is injected where needed. **Protected endpoints:** `current_user` verifies the JWT and loads the user (the transaction autobegins here), otherwise 401, and builds the `UserContext`. **Public and refresh-token endpoints:** no `current_user`; the transaction autobegins at the service's first statement instead. |
| 3 | Router: schemas | Request body and query parameters are validated (syntax, unknown fields rejected, currency, `Money` as strings), otherwise 422. |
| 4 | Service | A router-facing write use case enters the `core.db` helper. It applies business rules, calls lower services (which join the transaction) and raises domain errors. |
| 5 | Repository | Runs user-scoped SQL and takes row locks where an ADR requires them. Flushes only. |
| 6 | Database | Executes the SQL; constraints are the last line of defence. |
| 7 | Service (helper exit) | Commits once on success; rolls back and re-raises on any error. Read-only use cases skip this step. |
| 8 | Router | Converts the result to a response schema (money as strings) with the right status code. |
| 9 | Exception handlers (`core.errors`) | Map domain or validation errors to RFC 9457 responses; unexpected errors become a generic 500 and are logged with a stack trace. |
| 10 | Teardown and middleware | The Session closes (rollback of anything uncommitted); security headers are added; the request log line is written, redacted. |

### 7.3 Example: create an expense

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant R as transactions.router
    participant A as auth.current_user
    participant S as transactions.service
    participant AS as accounts.service
    participant CS as categories.service
    participant L as ledger
    participant DB as PostgreSQL

    C->>R: POST /api/v1/transactions (Bearer token, JSON)
    R->>A: verify JWT, load user (same Session)
    A->>DB: SELECT user (transaction autobegins)
    A-->>R: UserContext (or 401)
    R->>R: validate body with schema (or 422)
    R->>S: create(ctx, data, session, clock)
    Note over S: enters core.db helper (no begin call)
    S->>AS: get account accepting entries (ctx.user_id, account_id)
    AS->>DB: select account by id AND owner
    AS-->>S: account (or NotFound / archived error)
    S->>CS: get usable category (ctx.user_id, category_id)
    CS-->>S: category (or NotFound)
    S->>S: type matches? date ≤ user's today (ctx.time_zone)?
    S->>L: add income/expense entry
    L->>DB: insert, flush
    Note over S: helper exit: commit once
    S->>DB: COMMIT
    S-->>R: created entry
    R-->>C: 201 + response schema (money as strings)
```

All database work in this example runs in the single transaction that autobegan at `current_user`. The calls to `accounts`, `categories` and `ledger` join it, and only `transactions.service` completes it.

### 7.4 Authentication flows with special transaction rules

| Flow | Transactions | Basis |
|---|---|---|
| Sign-in | 1. Read transaction (autobegun by the rate-limit check): the check is a **read-only** aggregation and increments nothing (ADR-0023 items 6 and 8). If the limit is already reached, the request returns 429 here: no Argon2id runs and no counter is written. Otherwise the service loads the user, copies the user ID and password hash into local variables, then ends the transaction explicitly with rollback. That rollback discards no counter data, because none was written. A guard asserts that no transaction is active. <br/>2. Argon2id verification against the local hash value (a dummy hash for unknown emails), with no transaction or connection held. <br/>3a. Success: a new transaction with `FOR SHARE` on the user, a check that the stored hash still equals the verified value, then the family and token are created and committed. <br/>3b. Failure: the failed-attempt counter increment is the **only** sign-in counter write. It is persisted through ADR-0021 in its own transaction, separate from the step-1 check, then 401. | ADR-0005, ADR-0020 (rule 9), ADR-0021, ADR-0023 |
| Refresh | One transaction under the family row lock (ADR-0005 rules 15–22). On genuine reuse: <br/>- save the family ID; <br/>- roll back; <br/>- reacquire `FOR UPDATE` on the family in a new transaction; <br/>- re-read its state (gone or already revoked: no change; active: revoke); <br/>- commit that change alone, then return 401. | ADR-0005, ADR-0021 (item 4) |
| Password change or reset | One transaction: `FOR UPDATE` on the user, hash update, revocation of all families, commit. | ADR-0005 rule 24 |
| Reset completion failure | The failed-attempt increments of the whole applicable counter set are persisted through ADR-0021 S2: `reset_complete_ip` always, plus `reset_complete` when the submitted token hash matches a reset-token row. The set is fixed by one token-hash lookup and reused for the increment. A request refused with 429 and a successful completion write no counter. Former Q-03, decided by D3 DQ-09 (section 12). | ADR-0021, ADR-0023 items 12 and 14 |

### 7.5 Background work

Password-reset delivery is the only background work in v1.0, and its behaviour is defined by ADR-0011. In this structure:
- the `auth` router schedules the task after the request-path service call (ADR-0016);
- the task uses its own Session from `core.db` (ADR-0020).

---

## 8. Directory structure

Representative files only. Nothing is created until the implementation phase.

```
personal-finance-management-system/
├── app/
│   ├── main.py                     # app factory: settings, middleware, handlers, routers, ADR-0018 registration
│   ├── core/
│   │   ├── config.py               # Settings (Pydantic Settings), startup validation
│   │   ├── db.py                   # sessions, transaction helper, security-state operation, base
│   │   ├── security.py             # Argon2id, JWT issue/verify, key ring by kid, token hashing
│   │   ├── identity.py             # UserContext, normalize_email
│   │   ├── clock.py                # Clock interface, system and fixed clocks, user_today()
│   │   ├── currency.py             # CurrencyRegistry, currency type for schemas
│   │   ├── money.py                # Money and AggregateMoney types: string-only input, Decimal, 2-decimal string output
│   │   ├── errors.py               # domain errors, RFC 9457 handlers
│   │   ├── logging.py              # JSON logging, request ID, redaction
│   │   ├── email.py                # EmailSender interface, SMTP and in-memory senders
│   │   ├── rate_limit.py           # HMAC-keyed counters, aggregated check, upsert, sweep
│   │   └── http.py                 # middleware, security headers, CORS, pagination
│   ├── auth/
│   │   ├── router.py
│   │   ├── schemas.py
│   │   ├── service.py              # register, sign-in, refresh, sign-out, profile, password, reset, delete
│   │   ├── repository.py           # users, token families, refresh tokens, reset tokens (with row locks)
│   │   ├── models.py               # User, TokenFamily, RefreshToken, PasswordResetToken
│   │   ├── dependencies.py         # current_user (ADR-0016)
│   │   ├── password_policy.py      # PWD-01 to PWD-07, blocklist lookup
│   │   └── data/
│   │       └── breached_passwords.txt   # PWD-08 versioned list
│   ├── ledger/
│   │   ├── models.py               # LedgerEntry
│   │   ├── repository.py           # add/update/delete entries, balance, has_entries, reassign category
│   │   └── service.py              # thin public interface used by features
│   ├── accounts/
│   │   ├── router.py
│   │   ├── schemas.py
│   │   ├── service.py
│   │   ├── repository.py
│   │   └── models.py               # Account
│   ├── transactions/
│   │   ├── router.py
│   │   ├── schemas.py              # filters, sort, pagination parameters
│   │   ├── service.py
│   │   └── repository.py           # list/filter queries over income and expense entries
│   ├── transfers/
│   │   ├── router.py
│   │   ├── schemas.py
│   │   ├── service.py
│   │   ├── repository.py
│   │   └── models.py               # Transfer
│   ├── categories/
│   │   ├── router.py
│   │   ├── schemas.py
│   │   ├── service.py
│   │   ├── repository.py
│   │   ├── models.py               # Category
│   │   ├── reassignment.py         # reassignment interface (ADR-0018)
│   │   └── seed.py                 # FR-CAT-01 default system categories (data, applied by migration)
│   ├── budgets/
│   │   ├── router.py
│   │   ├── schemas.py
│   │   ├── service.py
│   │   ├── repository.py
│   │   ├── models.py               # Budget
│   │   └── rules.py                # status thresholds (FR-BUD-05), pure
│   └── reports/
│       ├── router.py
│       ├── schemas.py
│       ├── service.py              # report and dashboard assembly
│       └── queries.py              # FR-REP-00 aggregation helpers (read-only)
├── migrations/                     # Alembic: env.py, versions/
├── tests/
│   ├── unit/                       # pure rules (ADR-0013)
│   ├── integration/                # endpoints against PostgreSQL (ADR-0013)
│   └── conftest.py
├── docs/
│   ├── requirements.md
│   ├── architecture/
│   └── adr/
├── .github/workflows/ci.yml        # ADR-0014 pipeline
├── Dockerfile
├── compose.yaml
├── alembic.ini
├── pyproject.toml
├── uv.lock
└── .env.example
```

Notes:

- `transactions` has no `models.py`, because income and expense entries are `ledger` entries (ADR-0004, ADR-0015).
- The concurrency tests implied by ADR-0005 and the performance data generator required by ADR-0003 need a home. Their folders are defined in D8 and are not shown here.
- Compared with the proposal sketch (section 7), this tree adds `ledger/`, `auth/dependencies.py`, `categories/reassignment.py`, `core/identity.py` and the extra `core` files. These follow from ADR-0015, ADR-0016, ADR-0018 and ADR-0022.

---

## 9. Decisions recorded from this document

Version 0.1 proposed P-01 to P-06. The owner approved them, some with conditions, and the owner's review raised further issues. All of them are now accepted ADRs:

| Origin | ADR | Decision |
|---|---|---|
| P-01 | ADR-0015 | Internal `ledger` module owning ledger entries and the balance query |
| P-02 + E2 correction | ADR-0016 | `current_user` in `auth`; immutable `core.identity.UserContext` for other features; router schedules the reset task (behaviour stays in ADR-0011) |
| P-03 (with conditions) | ADR-0017 | User deletion through ownership cascades; D3 defines keys and `ON DELETE` behaviour; D8 proves them on PostgreSQL |
| P-04 | ADR-0018 | Category reassignment interface implemented by `ledger` and `budgets` |
| P-05 + P-06 (scope clarified) | ADR-0019 | Module dependency rules: models import only `core`, fixed rank order for service calls, exceptions E1–E6 |
| Review issue 1 | ADR-0020 | Session lifecycle: one Session per request, autobegin, service-owned completion, helper semantics |
| Review issue 4 (gap A) | ADR-0021 | Narrow allowlist of security state that survives a failed request, with discard-then-persist mechanism |
| Review issue 5 (gap B) | ADR-0022 | HMAC rate-limit keys, canonical email normalisation, rotation continuity, retention, deletion |

ADR-0022 has since been superseded by ADR-0023, which restates its valid items and adds the IP-keyed reset-completion scope (D3 DQ-09). The table above records the origin of each ADR and is not changed.

The money contract (section 4.3) restates SRS requirements, so it needs no ADR. It is binding on D5 and D6.

## 10. Support for testing, maintainability and future expansion

### 10.1 Testing (ADR-0013)

- **Unit tests** target pure functions with no database:
  - `auth.password_policy`;
  - `budgets.rules`;
  - `core.currency`, `core.money`;
  - `core.clock.user_today`;
  - JWT verification in `core.security`.
- **Integration tests** call routers through the test client against real PostgreSQL. Each test runs in a rolled-back transaction. They exercise the whole lifecycle in section 7.
- **Replaceable parts.** The clock and the email sender are injected (ADR-0011). Tests swap in the fixed clock and the in-memory sender through FastAPI dependency overrides, with no mocking of repositories.
- **Isolation tests (AC-03).** User scoping is concentrated in repositories, so one test pattern per resource type covers every endpoint of that module.
- **Real-commit test group.** Some tests need real commits on separate connections. D8 defines how they are kept separate from the rollback-isolated tests. This group covers:
  - concurrency tests (ADR-0005);
  - security state persisting across a 401 (ADR-0021);
  - the two-user deletion test, including email-keyed rate-limit counters (ADR-0017, ADR-0023);
  - PostgreSQL `NO ACTION` versus `RESTRICT` behaviour (ADR-0017).
- **Schema guard test.** Fails if a table with an owner column lacks a cascading ownership foreign key (ADR-0017).
- **Money contract tests.** JSON numbers, exponents and three decimals are rejected; outputs are 2-decimal strings (section 4.3).
- **Nesting guard.** A nested use of the transaction helper fails immediately in tests (ADR-0020).

### 10.2 Maintainability

- Each feature folder has the same shape, so a reader who knows one module knows all of them.
- Each business rule has exactly one home: a service, `ledger`, `reports.queries` or a pure rule file.
- The module order makes the impact of a change predictable: changing a low module may affect modules above it, never below.
- The modules most often changed together (for example a transaction rule and its schema) are in the same folder.

### 10.3 Future expansion (examples, not commitments)

| Future need | Where it fits |
|---|---|
| Administrator role (F8) | Role checks in `current_user` (ADR-0006); a new `admin` module above `auth` with its own router. User data stays out of reach (SRS 3.3). |
| Recurring transactions (F9, Could) | A new module above `transactions` that calls the `transactions` service. A scheduler would be a new decision. |
| CSV export (F10, FR-EXP-01, Could) | A read operation in `reports` or `transactions`, reusing existing filters. |
| Sub-categories (FR-CAT-06, Could) | Inside `categories`; callers are unaffected. |
| Durable email outbox (ADR-0011 future option) | Replaces the background task behind the same `auth` operation and `core.email`. |
| Async stack (ADR-0002 exit path) | Confined to `core.db`, repositories and route signatures. |
| Extracting a module into a service | The clear service interface and the absence of cycles make extraction possible, though it is not planned. |

---

## 11. Assumptions

1. **File name.** This file uses the name you gave, `02-component-architecture.md`. The proposal's deliverable table (section 2, D2) listed `02-components.md`. The proposal was not changed.
2. **One TokenFamily lock path.** All row locks required by ADR-0005 (TokenFamily `FOR UPDATE`; User `FOR SHARE` and `FOR UPDATE`) are taken by `auth.repository` methods called from `auth.service`. No other module touches these entities.
3. **System categories are seeded data.** The default categories (FR-CAT-01) are inserted by a migration, not created at runtime.
4. **"Activity list" placement.** FR-TRF-06 allows transfers to appear in an account's activity list, marked as transfers. If D5 includes such an endpoint, it belongs to `accounts` and reads through `ledger`.
5. **Budget copy (FR-BUD-06, Should)** is a `budgets` service operation with no new dependencies.
6. **Normalisation rule.** `normalize_email` trims surrounding whitespace and lower-cases with Unicode awareness, with no provider-specific rewrites (ADR-0023 item 1). The exact function and its test cases are fixed in D6.
7. **Bounded rate-limit overshoot.** Concurrent attempts for the same subject can exceed a limit by at most the number in flight at that moment (ADR-0023, item 8). This is accepted because the SRS states the limits as examples.
8. **Dashboard snapshot.** Multi-statement reads such as the dashboard run under `READ COMMITTED`, so sections could reflect slightly different moments during concurrent writes by the same user. A read-only `REPEATABLE READ` transaction was considered and not adopted for v1.0.
9. **Sign-out credential.** Sign-out is listed as a refresh-token endpoint, because ADR-0005 accepts refresh tokens only at the refresh and sign-out endpoints. **D5 must explicitly decide** whether sign-out requires only the refresh token, or both the refresh token and a valid access token. If D5 decides on both, sign-out moves to a combined class in section 7.2, and D2 is updated accordingly.

## 12. Open questions

| ID | Question | Suggested default |
|---|---|---|
| Q-01 | Should module dependency rules be enforced automatically (for example with import-linter in CI)? This would be a new tool under ADR-0014. | Not in v1.0; review checklist only. Revisit if violations appear. |
| Q-02 | Should transfers expose the two legs in API responses, or only the transfer with source and destination? | Decide in D5 (API design). It does not affect components. |
| Q-03 | **Closed.** What identifies the requester for the reset-completion rate limit (ADR-0021 S2, ADR-0022 item 12)? | **Decided by D3 DQ-09** (account-based and IP-based counters) and recorded in ADR-0023 items 2, 12, 13 and 14: scope `reset_complete` with an HMAC of the normalised email of the account identified by the submitted token's row, and scope `reset_complete_ip` with an HMAC of the client IP address (section 3.2). The trusted client address and its textual form remain D6/D7 details (ADR-0023 item 13). |

### 12.1 Reconciliation items not applied in version 0.7

Version 0.7 applies only the six items listed in section 13. The following items of the approved D4 follow-up governance report v0.4 are not applied yet, and this document's text on these points is not yet aligned with the accepted ADRs. Until a later version applies them, the accepted ADRs are binding:

- R-D2-04: `core.config` startup checks for the country-to-currency mapping, the fallback currency and the breached-password blocklist; no database connection at startup (ADR-0029).
- R-D2-05: the public currency-suggestion endpoint, without a Session (ADR-0029).
- R-D2-06: health endpoint liveness and readiness (D4 OD-9).
- R-D2-07: section 7.3 example without the D4 locks (ADR-0024).
- R-D2-08: section 7.4 password change, reset completion and user deletion outside one transaction (ADR-0025).
- R-D2-09: section 7.1 requests with more than one transaction; no automatic retry (ADR-0024, ADR-0025).
- R-D2-10: section 11 assumption 2 and the user `FOR KEY SHARE` lock (ADR-0024).
- R-D2-14: section 7.2 write-specific `current_user` for write routes (ADR-0024).

Q-02 and assumption 9 stay open for D5 (R-D2-13).

## 13. Revision history

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-13 | First draft: modules, layers, `core`, dependency rules, request lifecycle, directory structure, proposals P-01 to P-06. |
| 0.2 | 2026-12-13 | Owner review applied. P-01 to P-06 recorded as ADR-0015 to ADR-0019. Added session and transaction lifecycle (7.1, ADR-0020), authentication transaction rules (7.4, ADR-0021), `UserContext` and canonical email normalisation (`core.identity`, ADR-0016, ADR-0022), dependency rank table with exceptions E1–E6 (5.1, ADR-0019), money contract for D5 and D6 (4.3), and expanded testing notes. Sequence diagram updated for autobegin. Still awaiting independent review. |
| 0.3 | 2026-12-13 | Independent review clarifications. Section 7.4: sign-in read transaction explicitly ended (values copied to locals, rollback, guard) before Argon2id (ADR-0020 rule 9); refresh reuse revocation reacquires and re-reads the family lock before an independent commit (ADR-0021 item 4). Q-03 marked unresolved, with an owner decision required before D5. ADR-0020, ADR-0021 and ADR-0022 clarified in place. Still awaiting independent review. |
| 0.4 | 2026-12-13 | Section 7.2 distinguishes public endpoints, refresh-token endpoints and protected endpoints; step 2 of the lifecycle and the 7.1 "when does the transaction begin" answer apply `current_user` only to protected endpoints. No transaction or authentication rule changed. Still awaiting independent review. |
| 0.5 | 2026-12-13 | Sections 7.1 and 7.2: the Session and transaction lifecycle applies to database-backed endpoints. OpenAPI documentation and the health endpoint follow only the steps they need, with no service call, transaction helper or data change. Assumption 9: D5 must explicitly decide the sign-out credential and update D2 if the classification changes. No authentication or transaction rule changed. Still awaiting independent review. |
| 0.6 | 2026-12-13 | Section 7.2: the opening sentence now limits the common numbered lifecycle to database-backed endpoints, subject to their read/write and authentication flows. Section 7.4 sign-in row: the initial rate-limit check is a read-only aggregation and increments nothing; a blocked request returns 429 before Argon2id and writes nothing; the failed-attempt increment is the only sign-in counter write, persisted separately through ADR-0021. Section 6 `core.rate_limit` row now says the check is read-only and the sweep runs on counter writes. This restates ADR-0020 rule 9 and ADR-0022 items 6 and 8; no new decision. Still awaiting independent review. |
| 0.7 | 2026-12-13 | Draft. Version 0.6 was approved on 2026-12-13 and is kept unchanged. Six reconciliation items: (1) section 1 notation names proposals P-01 to P-06; (2) header version, status and baseline; (3) section 10.3 CSV export reference corrected to F10, FR-EXP-01; (4) section 4.3 money contract: `Money` keeps the FR-TXN-03 limit for inputs and stored values, and a new output-only `AggregateMoney` type carries the D3 DQ-08 aggregate range with a controlled error (also sections 4.2, 6 and 8); (5) Q-03 closed by D3 DQ-09 and ADR-0023, and section 7.4 reset-completion row updated; (6) section 3.2 documents the four rate-limit scopes of ADR-0023, email-keyed and IP-keyed, and account deletion removes only the email-keyed counters. References to ADR-0022 that describe current behaviour now cite ADR-0023 (sections 3.2, 6, 7.2, 7.4, 10.1, 11); sections 8 and 9 keep their historical references, with a note in section 9. New section 12.1 lists the reconciliation items not yet applied. No other decision changed. **Revision 2** (independent review corrections): section 4.3 item 1 adds computed budget remaining (budget amount minus budget spent) to `AggregateMoney`, with the same range check and controlled error, while budget amounts stay `Money`; section 4.3 item 6 and the section 6 `core.money` row give `Money` and `AggregateMoney` separate OpenAPI patterns. Awaiting owner review. |
