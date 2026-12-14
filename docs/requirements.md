# Personal Finance Management System: Requirements Specification

| Field | Value |
|---|---|
| Document | Software Requirements Specification (SRS) |
| Phase | 1: Requirements Engineering |
| Version | 0.3 (revised after second owner review) |
| Status | Awaiting owner final approval |
| Date | 2026-12-13 |
| Author | Eyad Mohamed Hosni (owner), drafted with Claude |

---

## 1. Introduction

### 1.1 Purpose

This document defines **what** the Personal Finance Management System (PFMS) must do and **how well** it must do it. It is the reference for every later phase: architecture, database design, implementation, testing and deployment. Design and implementation details (table layouts, class names, folder structure) are deliberately left out; they belong to later phases.

### 1.2 Product summary

PFMS is a backend REST API that lets individuals record and understand their personal finances: the accounts they hold, the money that flows in and out of them, how that spending is categorized, and whether they are staying within the budgets they set. It is a backend only; any client (web, mobile, CLI) can consume it through a documented HTTP API.

### 1.3 Target technology stack

| Concern | Choice |
|---|---|
| Language | Python 3.12+ |
| Web framework | FastAPI |
| Database | PostgreSQL 16+ |
| ORM / data access | SQLAlchemy 2.x (with Alembic for migrations) |
| Validation and serialization | Pydantic v2 |
| Testing | Pytest |
| Packaging and runtime | Docker and Docker Compose |

### 1.4 Definitions

| Term | Meaning |
|---|---|
| User | A registered person who owns financial data in the system. |
| Account | A place where money is held, such as a bank account, cash wallet, credit card or savings account. Each account has exactly one currency. Not to be confused with a user login. |
| Transaction | A single dated movement of money into or out of one account: income or expense. |
| Posted transaction | A transaction that has been recorded in the system. In v1.0 every recorded transaction and transfer is posted immediately; there is no pending, scheduled or future-dated state. |
| Transfer | A movement of money between two accounts owned by the same user, in the same currency. Recorded as a linked pair of entries so both balances stay correct. A transfer is neither income nor expense. |
| Opening balance | The amount an account holds when it is added to the system. It affects the account balance but is not income. |
| Category | A label that classifies an income or expense transaction, such as Groceries, Rent or Salary. Transfers have no category. |
| Budget | A spending limit for one expense category, in one currency, over one calendar month. |
| User's today | The current calendar date in the user's configured IANA time zone, which defaults to UTC (see FR-AUTH-06). |
| Financial performance figures | Figures that describe what a user earned and spent over a period: income, expenses, net, spending by category, monthly trend and budget usage. They exclude transfers and opening balances. |
| Account balance | The amount an account holds at a point in time. It includes the opening balance and transfers (see FR-ACC-04). |
| Supported currency | A currency on the configured allow-list (see FR-CUR-01). |

### 1.5 Requirement conventions

- Every requirement has a unique ID (for example `FR-TXN-03`) so tests, issues and commits can reference it. IDs are never reused; a removed or deferred requirement keeps its ID and is marked as such.
- Priorities use **MoSCoW**: **Must** (required for version 1.0), **Should** (important, planned for 1.0 if time allows), **Could** (desirable, later), **Won't** (explicitly out of scope for v1.0).
- "The system" means the PFMS backend API.

---

## 2. Project objectives

### 2.1 Product objectives

| ID | Objective |
|---|---|
| OBJ-01 | Let a user securely register, sign in and manage only their own financial data. |
| OBJ-02 | Let a user record accounts, income, expenses and transfers accurately, with exact decimal money handling. |
| OBJ-03 | Let a user organize transactions with categories and find them again through filtering and search. |
| OBJ-04 | Let a user set monthly budgets per category and see how actual spending compares. |
| OBJ-05 | Give a user clear summaries of their finances: balances, income versus expenses, and spending by category over a period, grouped by currency. |

### 2.2 Engineering and learning objectives

| ID | Objective |
|---|---|
| OBJ-06 | Follow a layered, maintainable architecture with clear separation between API, business logic and data access. |
| OBJ-07 | Design a normalized, constraint-backed relational schema with versioned migrations. |
| OBJ-08 | Build automated tests (unit and integration) from the start, with measurable coverage. |
| OBJ-09 | Apply security best practices for authentication, authorization and data protection (OWASP API Security Top 10 and NIST SP 800-63B password guidance as references). |
| OBJ-10 | Run the whole system reproducibly with Docker, ready for a cloud deployment. |

### 2.3 Success measures

- All **Must** requirements implemented and covered by passing automated tests.
- Test coverage at or above 85%.
- A new developer can start the full stack with one command (`docker compose up`) and reach the API docs.
- No user can read or change another user's data (verified by dedicated tests).

---

## 3. Stakeholders and user roles

### 3.1 Stakeholders

| Stakeholder | Interest |
|---|---|
| End user | Track and understand personal money accurately and privately. |
| Owner / developer | Build a production-quality system and learn professional practice. |
| Operator | Deploy the service, run migrations, watch health and logs. This is an infrastructure responsibility, not an application role. |
| Client developers | Consume a stable, well-documented API. |

### 3.2 User roles (v1.0)

| Role | Description | Can do | Cannot do |
|---|---|---|---|
| **Anonymous visitor** | Not signed in. | Register, sign in, request a password reset, complete a password reset, view API docs and the health endpoint. | Access any financial data. |
| **Standard user** | A registered, signed-in person. The only authenticated role in v1.0. | Full create, read, update and delete on their **own** accounts, transactions, transfers, categories and budgets; view their own reports; manage their own profile and password; delete their own account. | See or change any other user's data. |

### 3.3 Future roles (not in v1.0)

An **Administrator** role (manage users and their status, never their financial data) is deferred. v1.0 must stay extensible for it, as required by NFR-MNT-06 and SEC-AUTHZ-03, but builds no admin endpoints.

---

## 4. Core features (overview)

| # | Feature | Summary | Priority |
|---|---|---|---|
| F1 | Authentication and user management | Register, sign in, token refresh, sign out, profile, password change, password reset, account deletion. | Must |
| F2 | Financial accounts | Create and manage accounts (bank, cash, credit card, savings), each with one currency and an opening balance. | Must |
| F3 | Transactions | Record income and expenses against accounts; edit, delete, list with filters, sort and pagination. | Must |
| F4 | Transfers | Move money between two of the user's accounts in the same currency as one atomic operation. | Must |
| F5 | Categories | Default system categories plus user-defined categories for income and expenses. | Must |
| F6 | Budgets | Monthly spending limits per expense category and currency, with progress tracking. | Must |
| F7 | Reports and dashboard | Balances, income versus expense, spending by category, monthly trend, all grouped by currency and excluding transfers. | Must |
| F8 | Administration | User listing and activation control for administrators. | **Won't (v1.0)** |
| F9 | Recurring transactions | Templates that generate transactions on a schedule (for example monthly rent). | Could |
| F10 | Data export | Export transactions to CSV. | Could |

---

## 5. Functional requirements

### 5.1 Authentication and user management (F1)

| ID | Requirement | Priority |
|---|---|---|
| FR-AUTH-01 | The system shall let a visitor register with email, password and full name. Email must be unique (case-insensitive). Every new user is created with role `user` and status `active`, regardless of anything in the request (see NFR-MNT-06). | Must |
| FR-AUTH-02 | The system shall apply the password policy in section 7.2 (PWD-01 to PWD-08) whenever a password is set: at registration, password change and password reset. | Must |
| FR-AUTH-03 | The system shall let a registered user sign in with email and password and receive a short-lived access token and a longer-lived refresh token. | Must |
| FR-AUTH-04 | The system shall let a user obtain a new access token using a valid refresh token. | Must |
| FR-AUTH-05 | The system shall let a user sign out, which invalidates their refresh token. | Must |
| FR-AUTH-06 | The system shall let a signed-in user view and update their profile: full name, default currency (must be a supported currency, FR-CUR-01) and time zone (a valid IANA name, for example `Africa/Cairo`; default `UTC`). The profile endpoint cannot change role or status. | Must |
| FR-AUTH-07 | The system shall let a signed-in user change their password by providing the current password. Changing the password invalidates all existing refresh tokens. | Must |
| FR-AUTH-08 | The system shall let a user permanently delete their own account and all their financial data, after confirming their password. | Must |
| FR-AUTH-09 | The system shall support password reset: (a) a visitor requests a reset for an email; the system always responds with the same accepted response whether or not the email exists; (b) if the email belongs to a user, the system creates a single-use, time-limited reset token and hands a reset message to the configured **email delivery backend** (see FR-AUTH-11); (c) the visitor submits the token with a new password; on success all refresh tokens of that user are invalidated. Reset tokens shall never be written to logs or returned in any API response. | Must |
| FR-AUTH-10 | *(Deferred with F8.)* Rejecting sign-in for users deactivated by an administrator. See FR-ADM-02. | Won't (v1.0) |
| FR-AUTH-11 | Outgoing email shall go through a pluggable delivery backend selected by configuration: **SMTP** (real delivery) and **in-memory** (tests only). In local development, SMTP points at a local mail-catcher container (Mailpit) started by Docker Compose, so developers read reset emails in its web inbox and no message leaves the machine. The application shall refuse to start in the production environment if the in-memory backend or the development mail-catcher host is configured. | Must |

### 5.2 Financial accounts (F2)

| ID | Requirement | Priority |
|---|---|---|
| FR-ACC-01 | The system shall let a user create an account with: name, type (`checking`, `savings`, `cash`, `credit_card`, `other`), currency (a supported currency, FR-CUR-01; defaults to the user's default currency), and opening balance (default 0; may be negative, for example an existing credit card debt). | Must |
| FR-ACC-02 | Account names shall be unique per user. | Must |
| FR-ACC-03 | The system shall let a user list, view, rename and archive their accounts. | Must |
| FR-ACC-04 | An account's **current balance** shall equal its opening balance, plus posted income, minus posted expenses, plus transfers in, minus transfers out. The balance shall be derived from posted entries, never maintained as an independently editable value, so it cannot diverge from them. | Must |
| FR-ACC-05 | An archived account shall keep its history and appear in reports, but shall reject new transactions and new transfers in or out. It can be unarchived. | Must |
| FR-ACC-06 | The system shall only allow an account to be permanently deleted if it has no transactions or transfers. Otherwise the user must archive it. | Must |
| FR-ACC-07 | The currency of an account cannot be changed after it has any transaction or transfer. | Must |
| FR-ACC-08 | Creating, editing (including changing amount, type or account) or deleting a transaction or transfer shall be reflected in every affected account balance in the same database transaction. | Must |

### 5.3 Transactions (F3)

| ID | Requirement | Priority |
|---|---|---|
| FR-TXN-01 | The system shall let a user create a transaction with: account, type (`income` or `expense`), amount (strictly positive), date, category, and optional description (max 255 characters) and notes (max 2,000 characters). The transaction's currency is the account's currency. | Must |
| FR-TXN-02 | The transaction's category type shall match the transaction type (an expense cannot use an income category). | Must |
| FR-TXN-03 | Amounts shall be stored and calculated as exact decimals, never floating point, with at most 2 decimal places and a maximum of 999,999,999,999.99. | Must |
| FR-TXN-04 | The system shall let a user view, update and delete their own transactions. Updates and deletes immediately affect balances, budgets and reports. | Must |
| FR-TXN-05 | The system shall list a user's transactions with pagination (default 20, maximum 100 per page) and return the total count. | Must |
| FR-TXN-06 | The system shall filter the transaction list by date range, account, category, type and amount range, and search by text in the description. | Must |
| FR-TXN-07 | The system shall sort the transaction list by date or amount, ascending or descending. Default is newest first. | Must |
| FR-TXN-08 | A transaction date shall not be later than the user's today. Future-dated and scheduled transactions are deferred to a later release. | Must |
| FR-TXN-09 | The system shall record when each transaction was created and last updated. | Must |

### 5.4 Transfers (F4)

| ID | Requirement | Priority |
|---|---|---|
| FR-TRF-01 | The system shall let a user transfer a strictly positive amount from one of their accounts to another of their accounts on a given date, with an optional description. | Must |
| FR-TRF-02 | A transfer shall be atomic: both sides are recorded, or neither is. | Must |
| FR-TRF-03 | Source and destination accounts must be different, both active (not archived), and have the same currency. Transfers between currencies are rejected. | Must |
| FR-TRF-04 | Transfers shall change account balances but shall **not** count as income or expense anywhere: not in reports, budgets or the dashboard (see FR-REP-00). | Must |
| FR-TRF-05 | Editing or deleting a transfer shall affect both sides together, atomically. | Must |
| FR-TRF-06 | Transfers have no category. They are listed by a dedicated transfer endpoint and may appear in an account's activity list, marked as transfers. | Must |
| FR-TRF-07 | The transfer date rule is the same as FR-TXN-08: not later than the user's today. Amount rules are the same as FR-TXN-03. | Must |

### 5.5 Categories (F5)

| ID | Requirement | Priority |
|---|---|---|
| FR-CAT-01 | The system shall provide a default set of system categories for income (for example Salary, Freelance, Other income) and expenses (for example Groceries, Rent, Transport, Utilities, Entertainment, Health, Other). | Must |
| FR-CAT-02 | System categories shall be visible to all users and cannot be edited or deleted by users. | Must |
| FR-CAT-03 | The system shall let a user create, rename and delete their own categories, each with a type (`income` or `expense`). The type cannot be changed after creation. | Must |
| FR-CAT-04 | Category names shall be unique per user and type, including against system category names (case-insensitive). | Must |
| FR-CAT-05 | A user category that is used by transactions or budgets cannot be deleted unless the user chooses a replacement category of the same type, to which the system reassigns them in one database transaction. If reassignment would create two budgets for the same category, month and currency, the deletion is rejected with a conflict error. | Must |
| FR-CAT-06 | Categories may have one level of sub-categories (for example Transport > Fuel). | Could |

### 5.6 Budgets (F6)

| ID | Requirement | Priority |
|---|---|---|
| FR-BUD-01 | The system shall let a user set a budget for an expense category, a supported currency and a calendar month, with a strictly positive amount. | Must |
| FR-BUD-02 | Only one budget may exist per user, category, currency and month. | Must |
| FR-BUD-03 | The system shall let a user view, update and delete their budgets. | Must |
| FR-BUD-04 | For each budget the system shall report: budget amount, amount spent, amount remaining, and percentage used. **Amount spent** is the sum of posted expenses in that category, dated in that month, in accounts of the budget's currency. Transfers are never counted. | Must |
| FR-BUD-05 | The system shall flag a budget as `on_track` (below 80% used), `warning` (80% up to and including 100%) or `exceeded` (over 100%). | Must |
| FR-BUD-06 | The system shall let a user copy all budgets from one month to another, skipping any that already exist in the target month. | Should |

### 5.7 Reports and dashboard (F7)

| ID | Requirement | Priority |
|---|---|---|
| FR-REP-00 | **Global rule, two kinds of figures.** (a) **Financial performance figures** (income, expenses, net, spending by category, monthly trend, budget spent, remaining and percentage) shall exclude both transfers and opening balances; they count only posted income and expense transactions. (b) **Account balances** (per account and per-currency totals of balances) shall include opening balances and transfers, as defined in FR-ACC-04. Every report and dashboard section shall state which kind it is and follow the matching rule. | Must |
| FR-REP-01 | The system shall provide a summary for a chosen date range: total income, total expenses and net (income minus expenses), per currency. | Must |
| FR-REP-02 | The system shall provide spending by category for a chosen date range, with amount and share of total, per currency. | Must |
| FR-REP-03 | The system shall provide a monthly trend of income and expenses for up to the last 12 months, per currency. Months with no activity show zero. | Must |
| FR-REP-04 | The system shall list all accounts with current balances (FR-ACC-04) and a total of balances per currency. | Must |
| FR-REP-05 | Reports shall never add amounts of different currencies together. Every total is grouped by currency, and no conversion is performed. | Must |
| FR-REP-06 | The system shall provide a dashboard endpoint with three sections: (1) **current month summary** (income, expenses, net; the month is determined in the user's time zone), a performance section that excludes opening balances and transfers; (2) **account balances**, a balance section that includes opening balances and transfers; (3) **budget status** for the current month, a performance section that excludes opening balances and transfers. All sections group amounts by currency (FR-REP-05). | Should |

### 5.8 Currencies (cross-cutting)

| ID | Requirement | Priority |
|---|---|---|
| FR-CUR-01 | The system shall accept only currencies on a configurable allow-list of ISO 4217 codes. The initial list is EGP, USD, EUR, GBP, SAR and AED. | Must |
| FR-CUR-02 | Only currencies with at most two decimal places may be added to the allow-list in v1.0. The system shall refuse to start if the configured list contains an unknown code or a currency with more than two decimal places. | Must |
| FR-CUR-03 | Currency validation (code format, allow-list membership, decimal places) shall be implemented in one central place and reused for profiles, accounts, budgets and report filters, so currencies can be added by configuration without code changes elsewhere. | Must |
| FR-CUR-04 | Currency codes are case-insensitive on input and always returned in upper case. | Must |

### 5.9 Administration (F8): deferred

| ID | Requirement | Priority |
|---|---|---|
| FR-ADM-01 | An administrator shall be able to list users with pagination and search by email. | Won't (v1.0) |
| FR-ADM-02 | An administrator shall be able to deactivate and reactivate a user; deactivated users cannot sign in or refresh tokens. | Won't (v1.0) |
| FR-ADM-03 | The first administrator shall be created by a command-line script, never through the public API. | Won't (v1.0) |

### 5.10 Later features

| ID | Requirement | Priority |
|---|---|---|
| FR-REC-01 | Recurring transaction templates (daily, weekly, monthly, yearly) that generate transactions automatically. | Could |
| FR-EXP-01 | Export a user's transactions for a period to CSV. | Could |

---

## 6. Non-functional requirements

### 6.1 Performance and scalability

| ID | Requirement |
|---|---|
| NFR-PERF-01 | Read endpoints shall respond in under 300 ms at the 95th percentile for a user with 50,000 transactions, on a single container with modest resources (2 vCPU, 2 GB RAM). |
| NFR-PERF-02 | Write endpoints shall respond in under 500 ms at the 95th percentile under the same conditions, excluding password hashing time on authentication endpoints. |
| NFR-PERF-03 | All list endpoints shall be paginated; no endpoint returns an unbounded list. |
| NFR-PERF-04 | The API process shall be stateless: any shared state (refresh tokens, reset tokens, rate-limit counters) lives in PostgreSQL, so the API can scale horizontally. |
| NFR-PERF-05 | Database queries used by filters, balances and reports shall be backed by appropriate indexes. |

### 6.2 Reliability and data integrity

| ID | Requirement |
|---|---|
| NFR-REL-01 | Every multi-step write (for example a transfer, a category reassignment) shall run inside a single database transaction. |
| NFR-REL-02 | Data integrity shall be enforced in the database as well as in the application: foreign keys, unique constraints, NOT NULL and check constraints (for example positive amounts). |
| NFR-REL-03 | Money shall use PostgreSQL `NUMERIC` and Python `Decimal` end to end; floats are forbidden for money. |
| NFR-REL-04 | All schema changes shall go through versioned migrations (Alembic); no manual schema edits. |
| NFR-REL-05 | All timestamps shall be stored in UTC with time zone information. Transaction and transfer dates are calendar dates without time. |
| NFR-REL-06 | The system shall expose a health endpoint reporting application and database status. |
| NFR-REL-07 | Balance correctness shall be verified by tests that compare every account's reported balance against an independent recomputation from its posted entries after mixed create, edit and delete operations. |

### 6.3 Maintainability

| ID | Requirement |
|---|---|
| NFR-MNT-01 | The code shall follow a layered architecture: API (routers) → services (business rules) → repositories (data access) → models. Business rules shall not live in route handlers. |
| NFR-MNT-02 | Code shall be formatted and linted automatically (Ruff) and type checked (mypy) with zero errors on the main branch. |
| NFR-MNT-03 | Configuration shall come from environment variables, validated at startup (Pydantic Settings). |
| NFR-MNT-04 | Public functions and modules shall have type hints; non-obvious decisions shall be recorded as short Architecture Decision Records in `docs/adr/`. |
| NFR-MNT-05 | The project shall use Git with small, focused commits and pull requests. |
| NFR-MNT-06 | The user model shall carry a **role** field and a **status** field so administrator functionality can be added later without restructuring. In v1.0: the only allowed role is `user`; status defaults to `active` and every user stays `active`; no public API endpoint or request field can set or change either field; no deactivation functionality is implemented. Authorization shall be performed by one central, reusable mechanism. |

### 6.4 Testability and quality

| ID | Requirement |
|---|---|
| NFR-TST-01 | Unit tests shall cover business logic in the service layer. |
| NFR-TST-02 | Integration tests shall exercise every endpoint against a real PostgreSQL database (in Docker), not SQLite. |
| NFR-TST-03 | Line coverage shall be at least 85% overall. |
| NFR-TST-04 | The full test suite shall run with a single command and in CI on every push and pull request. |
| NFR-TST-05 | Each test shall be independent: it sets up its own data and leaves no state behind. |
| NFR-TST-06 | Tests that depend on "today" shall use a controllable clock, not the real system time. |

### 6.5 Usability of the API

| ID | Requirement |
|---|---|
| NFR-API-01 | The API shall follow REST conventions with JSON bodies and correct HTTP status codes. |
| NFR-API-02 | The API shall be versioned under the `/api/v1` prefix. |
| NFR-API-03 | The API shall publish interactive OpenAPI documentation (Swagger UI and ReDoc). |
| NFR-API-04 | Errors shall use one consistent JSON shape with a machine-readable code, a human-readable message, and field details for validation errors. |
| NFR-API-05 | Field names shall use `snake_case`; dates use ISO 8601; money is sent as a string (for example `"12.50"`) together with its currency code. |

### 6.6 Observability

| ID | Requirement |
|---|---|
| NFR-OBS-01 | The system shall write structured (JSON) logs with a request ID for each request. |
| NFR-OBS-02 | Logs shall never contain passwords, access tokens, refresh tokens, password reset tokens, URLs containing tokens, email message bodies, or full financial records. Request logging shall redact the `Authorization` header and any token fields or query parameters. |
| NFR-OBS-03 | Unhandled errors shall be logged with a stack trace server-side and return a generic 500 response to the client. |

### 6.7 Portability and deployment

| ID | Requirement |
|---|---|
| NFR-DEP-01 | The application shall run as a Docker image built with a multi-stage Dockerfile, running as a non-root user. |
| NFR-DEP-02 | Docker Compose shall start the API, PostgreSQL and the Mailpit mail catcher for local development with one command. Mailpit is a development-only service. |
| NFR-DEP-03 | The same image shall run in development, test and production, configured only by environment variables. |
| NFR-DEP-04 | Database migrations shall be runnable as a separate, explicit step at deploy time. |

---

## 7. Security requirements

The OWASP API Security Top 10 (2023) and NIST SP 800-63B are the reference checklists.

### 7.1 Authentication and tokens

| ID | Requirement |
|---|---|
| SEC-AUTH-01 | Passwords shall be hashed with Argon2id. Plain-text passwords are never stored or logged. (bcrypt is not used because it silently ignores input beyond 72 bytes, which conflicts with PWD-02.) |
| SEC-AUTH-02 | Access tokens shall be signed JWTs with a lifetime of 15 minutes. |
| SEC-AUTH-03 | Refresh tokens shall have a lifetime of 7 days, be stored server-side only as a hash, be rotated on every use, and be revocable. |
| SEC-AUTH-04 | Sign-in, password reset request and password reset completion shall be rate-limited (for example 5 failed sign-in attempts per email per 15 minutes, and 3 reset requests per email per hour). Counters are stored per NFR-PERF-04. |
| SEC-AUTH-05 | Sign-in failures shall return the same generic message whether the email exists or not, to prevent account enumeration. |
| SEC-AUTH-06 | Password reset tokens shall be generated with a cryptographically secure random generator (at least 256 bits), stored only as a hash, single-use, expire after 30 minutes, and be invalidated when a newer one is issued or the password changes. |
| SEC-AUTH-07 | Password reset tokens shall reach the user only through the email delivery backend (FR-AUTH-11). They shall never appear in logs, API responses, error messages or metrics. |

### 7.2 Password policy

| ID | Requirement |
|---|---|
| PWD-01 | Minimum length: **15 characters** (because v1.0 has no multi-factor authentication). |
| PWD-02 | Maximum length: **128 characters**, so long passphrases are welcome while bounding hashing cost. |
| PWD-03 | All printable Unicode characters, including spaces, shall be allowed. Passwords are normalized with Unicode NFKC before length checks and hashing. Leading and trailing spaces are kept, not trimmed. |
| PWD-04 | No composition rules: the system shall not require upper case, digits or symbols. |
| PWD-05 | The system shall reject passwords found in a list of commonly used and previously breached passwords. In v1.0 this is an offline list shipped with the application drawn from a documented public corpus of common and breached passwords, see PWD-08), checked case-insensitively after NFKC normalization, so no external service is called. |
| PWD-06 | The system shall reject a password that exactly matches the user's email address (case-insensitive). Passwords that merely contain part of the email are allowed. |
| PWD-07 | Rejected passwords shall return a clear validation message stating which rule failed. Passwords shall have no expiry and no forced periodic change. |
| PWD-08 | The blocklist shall be a versioned data file in the repository, filtered to entries that could otherwise pass PWD-01 and PWD-02 (shorter entries can never be chosen, so they add no protection). Its source, version or date, licence and the steps to regenerate it shall be documented in a third-party notice in `docs/`. The candidate source is the SecLists project (MIT licence); the final choice is confirmed when the list is added. |

### 7.3 Authorization

| ID | Requirement |
|---|---|
| SEC-AUTHZ-01 | Every request for a resource shall verify that the resource belongs to the signed-in user (object-level authorization). |
| SEC-AUTHZ-02 | Requests for another user's resource shall return **404 Not Found**, not 403, so the system does not reveal that the resource exists. |
| SEC-AUTHZ-03 | Authorization shall be enforced on the server by the central mechanism of NFR-MNT-06. No endpoint in v1.0 grants privileges beyond the signed-in user's own data, and no role can be set through the public API. |
| SEC-AUTHZ-04 | Clients shall not be able to set server-controlled fields (owner, role, status, timestamps, IDs, balances) through request bodies or query parameters on any endpoint, including registration and profile update (mass-assignment protection). Such fields are ignored or rejected, never applied. |
| SEC-AUTHZ-05 | Resource identifiers exposed in the API shall be UUIDs, not sequential integers. |

### 7.4 Data protection

| ID | Requirement |
|---|---|
| SEC-DATA-01 | All traffic in production shall use HTTPS (TLS terminated at the proxy or platform). |
| SEC-DATA-02 | Secrets (JWT signing key, database password, SMTP credentials) shall come from environment variables or a secret manager and never be committed to Git. |
| SEC-DATA-03 | All input shall be validated with Pydantic schemas (types, lengths, ranges, formats). |
| SEC-DATA-04 | All database access shall use the ORM or parameterized queries; string-built SQL is forbidden. |
| SEC-DATA-05 | CORS shall allow only configured origins. |
| SEC-DATA-06 | Responses shall include standard security headers where relevant to an API. |
| SEC-DATA-07 | Deleting a user shall remove all their personal and financial data, tokens and pending reset tokens (right to erasure). |

### 7.5 Secure development

| ID | Requirement |
|---|---|
| SEC-DEV-01 | Dependencies shall be pinned and scanned for known vulnerabilities (for example `pip-audit`) in CI. |
| SEC-DEV-02 | Static security analysis (for example Bandit, or Ruff security rules) shall run in CI. |
| SEC-DEV-03 | The Docker image shall use a slim base image and run as a non-root user. |

---

## 8. Scope and limitations

### 8.1 In scope (version 1.0)

- REST API backend for features F1 to F7.
- Multiple currencies across accounts (one currency per account), with all totals grouped by currency.
- PostgreSQL database with migrations.
- Email delivery through SMTP for password reset, with a local mail catcher for development.
- Automated test suite and CI pipeline.
- Dockerized local development and a production-ready image.
- API documentation through OpenAPI.

### 8.2 Out of scope (Won't, for version 1.0)

| Item | Reason |
|---|---|
| Administrator role, admin endpoints and user deactivation (F8, FR-AUTH-10, FR-ADM-*) | Deferred by owner decision. The architecture stays extensible (NFR-MNT-06). |
| Currencies with 0 or 3 decimal places (for example JPY, KWD) | Need precision rules per currency; the allow-list (FR-CUR-02) prevents them in v1.0. |
| Currency conversion, exchange rates, cross-currency transfers and combined multi-currency totals | Requires an external rates source and subtle rounding rules. |
| Future-dated and scheduled transactions | Deferred by owner decision; planned with scheduling in a later release. |
| Recurring transactions (F9) | Could priority; not required for v1.0. |
| Frontend web or mobile app | Focus is backend engineering. |
| Bank integrations and automatic import (Open Banking, Plaid) | High complexity, third-party contracts and compliance. |
| Investments, stocks, crypto, loans and amortization | Different domain with market data. |
| Shared or household accounts (multiple users on one account) | Complicates authorization. |
| Choosing and operating a production email provider | v1.0 supports any SMTP server through configuration; selecting a provider is a deployment decision. |
| Multi-factor authentication | Future enhancement; compensated in v1.0 by PWD-01 and PWD-05. |
| Email address verification at registration | Future enhancement. |
| Receipt and file uploads | Requires object storage and file scanning. |
| Tax calculation or financial advice | Legal and regulatory concerns. |

### 8.3 Assumptions

- Each user manages their own personal finances; there is no sharing between users.
- Users enter data manually through a client of the API.
- The expected scale is small to medium: up to thousands of users and up to 50,000 transactions per user.
- All amounts in one account share that account's currency.
- Supported currencies all use at most 2 decimal places (FR-CUR-01, FR-CUR-02).

### 8.4 Constraints

- Technology stack is fixed as listed in section 1.3.
- The project is built incrementally by one developer, phase by phase.
- Hosting must be possible on a low-cost container platform.

---

## 9. Acceptance criteria

### 9.1 Feature-level acceptance criteria

Written as Given / When / Then. Each becomes at least one automated test.

**AC-01 Registration and password policy (FR-AUTH-01, FR-AUTH-02, PWD-01 to PWD-08)**
- Given a visitor, when they register with a new email and a valid password, then the system returns 201 with the user profile and no password field.
- Given an email that is already registered (in any letter case), when a visitor registers with it, then the system returns 409.
- Given a 14-character password, when a visitor registers, then the system returns 422 with a field-level error naming the length rule.
- Given a 15-character password made only of lowercase letters and spaces that is not on the breached list, when a visitor registers, then registration succeeds.
- Given a 128-character passphrase, registration succeeds; given a 129-character password, the system returns 422.
- Given a password on the breached-password list (the test uses its own small fixture list), when a visitor registers, then the system returns 422.
- Given the email `eyad@example.com`, when a visitor registers with the password `EYAD@example.com`, then the system returns 422 (exact match, case-insensitive). With the password `eyad loves long walks by the nile`, registration succeeds (containing part of the email is allowed).
- Given a registration request that also sends `role: "admin"` or `status: "inactive"`, then the created user has role `user` and status `active`.

**AC-02 Sign-in and tokens (FR-AUTH-03 to FR-AUTH-05, SEC-AUTH-05)**
- Given valid credentials, when the user signs in, then they receive an access token and a refresh token.
- Given a wrong password or an unknown email, when someone signs in, then the system returns 401 with the same generic message in both cases.
- Given a refresh token that was already used, or the user signed out, when it is used again, then the system returns 401.

**AC-03 Data isolation (SEC-AUTHZ-01, SEC-AUTHZ-02)**
- Given user A and user B each with an account, transaction, transfer, category and budget, when user A requests, updates or deletes any of user B's resources by ID, then the system returns 404 and nothing changes.
- Given user A, when they list transactions, then only user A's transactions are returned.

**AC-04 Balances stay consistent with posted entries (FR-ACC-04, FR-ACC-08, NFR-REL-07)**
- Given an account with opening balance 1,000.00, when the user adds income 500.00 and an expense 200.00, then the current balance is 1,300.00.
- When the user then edits the expense to 250.00, the balance is 1,250.00. When they move that expense to another account, the first balance is 1,500.00 and the other account decreases by 250.00. When they delete it, both balances reflect no expense.
- After any sequence of creates, edits and deletes of transactions and transfers, every reported balance equals an independent recomputation from posted entries.

**AC-05 Money precision (FR-TXN-03, NFR-REL-03)**
- Given three expenses of 0.10, 0.20 and 0.30, when the user views the period summary, then total expenses are exactly `"0.60"`.
- Given an amount with three decimal places, or a zero or negative amount, when the user creates a transaction, then the system returns 422.

**AC-06 Transfers (FR-TRF-01 to FR-TRF-05)**
- Given account X with 500.00 and account Y with 0.00 in the same currency, when the user transfers 200.00 from X to Y, then X shows 300.00 and Y shows 200.00.
- Given accounts in different currencies, when the user tries a transfer between them, then the system returns 422 and no balances change.
- Given an archived source or destination account, the transfer is rejected with 422.
- Given a database failure part-way through a transfer, then neither side is saved.
- Given an existing transfer, when the user deletes it, then both balances return to their previous values.

**AC-07 Category rules (FR-TXN-02, FR-CAT-02, FR-CAT-05)**
- Given an expense transaction, when the user assigns an income category, then the system returns 422.
- Given a system category, when a user tries to edit or delete it, then the system refuses.
- Given a user category used by transactions, when the user deletes it with a replacement of the same type, then all its transactions move to the replacement. A replacement of the other type is rejected with 422.

**AC-08 Budgets (FR-BUD-01 to FR-BUD-05)**
- Given a Groceries budget of 400.00 EGP for March, when the user records Groceries expenses of 340.00 EGP in March, then the budget shows spent 340.00, remaining 60.00, 85% used and status `warning`.
- Given that budget, a Groceries expense of 50.00 USD and a transfer between EGP accounts in March do not change the spent amount.
- Given an existing Groceries EGP budget for March, when the user creates another one for the same category, currency and month, then the system returns 409.

**AC-09 Reports: performance figures versus balances, grouped by currency (FR-REP-00 to FR-REP-06, FR-TRF-04, FR-CUR-01)**
- Given income 1,000.00 and expenses 300.00 in EGP, and a 500.00 EGP transfer between two EGP accounts in the same month, when the user requests the monthly summary, spending by category, monthly trend and dashboard, then income is 1,000.00, expenses are 300.00, net is 700.00, and no figure includes the 500.00.
- Given an account opened with a balance of 2,000.00, then that amount appears in the account balance and the balance total but not in income, net, spending by category or the trend.
- Given that same data in the current month, when the user requests the dashboard, then its account-balance section includes the 2,000.00 opening balance and both sides of the transfer, while its month summary and budget-status sections exclude the opening balance and the transfer.
- Given income in EGP and USD, when the user requests any report, then totals are returned separately per currency and are never added together.
- Given transactions across several months, when the user requests the monthly trend, then each month shows correct totals and months with no activity show zero.

**AC-10 Pagination and filtering (FR-TXN-05 to FR-TXN-07)**
- Given 45 transactions, when the user requests page 3 with page size 20, then 5 items are returned along with a total count of 45.
- Given a page size of 500, when requested, then the system returns 422 because the maximum is 100.
- Given filters for a date range and category, then only matching transactions are returned.

**AC-11 Administration (deferred with F8)**
- Kept as a placeholder ID. Will be defined when FR-ADM-01 to FR-ADM-03 are scheduled. Not part of v1.0 acceptance.

**AC-12 Transaction dates (FR-TXN-08, FR-TRF-07, FR-AUTH-06)**
- Given a user whose time zone is `Africa/Cairo` and a controlled clock, when they create a transaction or transfer dated their today, then it succeeds.
- When they create one dated their tomorrow, then the system returns 422.
- Given a user in `Pacific/Kiritimati` (UTC+14) at a moment when their local date is already one day ahead of UTC, a transaction dated their local today is accepted.

**AC-13 Password reset (FR-AUTH-09, FR-AUTH-11, SEC-AUTH-06, SEC-AUTH-07, NFR-OBS-02)**
- Given any email, registered or not, when a visitor requests a reset, then the system returns the same 202 response.
- Given a registered email and the in-memory delivery backend, then exactly one reset message is delivered to that address and the API response contains no token.
- Given the captured application logs for the whole reset flow, then they contain neither the reset token nor its hash.
- Given a valid token and a policy-compliant new password, the reset succeeds, the token cannot be reused, and all previous refresh tokens stop working.
- Given a token older than 30 minutes, the reset is rejected.
- Given the production environment setting with the in-memory backend or the Mailpit host configured, then the application refuses to start.

**AC-14 User role and status cannot change (FR-AUTH-01, FR-AUTH-06, NFR-MNT-06, SEC-AUTHZ-03, SEC-AUTHZ-04)**
- Given a newly registered user, then their stored role is `user` and their status is `active`.
- Given a signed-in user, when they send `role` or `status` in a profile update, then neither field changes.
- Given the published OpenAPI document, then no v1.0 endpoint accepts `role` or `status` as input and no endpoint deactivates a user.

**AC-15 Currency allow-list (FR-CUR-01 to FR-CUR-04)**
- Given the default configuration, when a user creates an account in `egp`, then it succeeds and the account currency is returned as `EGP`.
- When a user creates an account, budget or profile default currency of `JPY` or `XYZ`, then the system returns 422.
- Given a configuration that adds a currency with three decimal places (for example `KWD`) or an unknown code, then the application refuses to start.
- Given a configuration that adds `CAD`, then accounts in `CAD` can be created without code changes.

### 9.2 Release-level acceptance (Definition of Done for version 1.0)

Version 1.0 is accepted when all of the following are true:

1. Every **Must** requirement is implemented and traced to at least one passing automated test.
2. Acceptance criteria AC-01 to AC-10 and AC-12 to AC-15 pass as automated integration tests against PostgreSQL.
3. Test coverage is at least 85% and the CI pipeline (lint, type check, tests, security scan) is green on `main`.
4. `docker compose up` starts the API, database and mail catcher on a clean machine, and migrations apply from an empty database.
5. OpenAPI docs are available and every endpoint has request and response schemas and example values.
6. No secrets are present in the repository, and dependency and static security scans report no high-severity issues.
7. The README explains setup, configuration, running tests and the project structure.
8. No admin endpoint exists, every user is `active` with role `user`, and no API request can change a user's role or status.

---

## 10. Traceability

Each requirement ID will be referenced from:

- the tests that verify it (test names or docstrings),
- the issues and pull requests that implement it,
- the Architecture Decision Records that justify design choices behind it.

Deferred requirements (`Won't (v1.0)`) keep their IDs so they can be picked up later without renumbering. A traceability matrix (requirement → test) will be added in the testing phase.

---

## 11. Decision log and open items

### 11.1 Owner decisions (2026-12-13, two review rounds)

| # | Decision | Affected requirements |
|---|---|---|
| D-01 | Multiple currencies across accounts, one currency per account, same-currency transfers only, no conversion, all totals grouped by currency. | FR-ACC-01, FR-TRF-03, FR-BUD-01/02/04, FR-REP-01 to 06 |
| D-02 | Administrator functionality deferred from v1.0; architecture stays extensible for roles. | F8, FR-AUTH-10, FR-ADM-01 to 03, NFR-MNT-06, SEC-AUTHZ-03 |
| D-03 | Recurring transactions remain Could. | F9, FR-REC-01 |
| D-04 | Password minimum 15, maximum 128, breached-password check, no composition rules. | FR-AUTH-02, PWD-01 to 08, SEC-AUTH-01 |
| D-05 | No future-dated transactions in v1.0. | FR-TXN-08, FR-TRF-07 |
| D-06 | Password reset tokens never logged; delivered by email through a pluggable backend, with Mailpit in development. | FR-AUTH-09, FR-AUTH-11, SEC-AUTH-06/07, NFR-OBS-02, NFR-DEP-02 |
| D-07 | (was A-01) "Today" is the current date in the user's IANA time zone, default UTC. | FR-AUTH-06, FR-TXN-08, FR-TRF-07, FR-REP-06, AC-12 |
| D-08 | (was A-02) Configurable, centrally validated currency allow-list of currencies with at most two decimals; initially EGP, USD, EUR, GBP, SAR, AED. | FR-CUR-01 to 04, FR-ACC-01, FR-AUTH-06, FR-BUD-01, AC-15 |
| D-09 | (was A-03) Offline breached-password list bundled with the app, with documented source, licence and update steps. | PWD-05, PWD-08 |
| D-10 | (was A-04) New users are always `active` with role `user`; no v1.0 endpoint can change status or role; deactivation deferred with admin. | FR-AUTH-01, NFR-MNT-06, SEC-AUTHZ-04, AC-14 |
| D-11 | FR-REP-00 split into performance figures (exclude opening balances and transfers) and account balances (include them); dashboard follows both. | FR-REP-00, FR-REP-06, AC-09 |
| D-12 | PWD-06 narrowed to exact email match only. | PWD-06, AC-01 |

### 11.2 Remaining open items

None. All open items from version 0.2 were resolved as D-07 to D-10.

---

## 12. Revision history

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-13 | Initial draft for review. |
| 0.2 | 2026-12-13 | Applied owner decisions D-01 to D-06; fixed reset-token logging contradiction; made balance consistency and transfer exclusion explicit; budgets gained a currency; added AC-12 and AC-13 (AC-11 kept as a deferred placeholder); consistency pass. |
| 0.3 | 2026-12-13 | Applied D-07 to D-12: currency allow-list (FR-CUR-01 to 04), breached-list sourcing (PWD-08), fixed user role and status, split performance figures from balances in FR-REP-00 and FR-REP-06, narrowed PWD-06; added AC-14 and AC-15; resolved all open items. |
