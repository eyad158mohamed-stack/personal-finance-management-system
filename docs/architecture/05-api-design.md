# D5: API Design and Endpoint Catalogue

| Field | Value |
|---|---|
| Document | API design guidelines and endpoint catalogue |
| Phase | 2: System Architecture, deliverable D5 |
| Version | 0.1 r1 |
| Status | **Approved** by the owner on 2026-12-14 (decision register DR-45). Choices that need the owner are listed in the architecture decision register (`architecture-decision-register.md`, IDs DR-nn) and are Proposed until approved. |
| Date | 2026-12-13 |
| Baseline | SRS v0.3; requirements-change register v1.1; D1 v0.2; D2 v0.7 revision 2; D3 v0.8 revision 1 (Proposed); D4 v0.2; ADR-0000 to ADR-0032 (ADR-0022 superseded); ADR-0033 r2 (Proposed) |
| Author | Eyad Mohamed Hosni (owner), drafted with Claude |

---

## 1. Purpose and scope

D5 is the HTTP contract. It fixes:

- URL, naming, method and status-code rules (NFR-API-01, 02, 05);
- the error format and the **error-code catalogue** (NFR-API-04, ADR-0009), including every "code in D5" left open by D4, ADR-0024 to ADR-0029 and the register placeholders D5-RC01-1 to 3 and D5-RC02-1 to 3;
- pagination, filtering and sorting (FR-TXN-05 to 07, NFR-PERF-03);
- money, date and currency formats (D2 §4.3, NFR-API-05, FR-CUR-04);
- every endpoint, with its authentication class, requirement IDs, request and response schema, success status and error codes.

It restates no ADR. Where behaviour comes from an ADR or D4 diagram, the row cites it. Cross-cutting mechanisms (how a header is set, how a constraint violation is mapped) are in D6.

**What is not decided here:** anything in the decision register marked Proposed. D5 uses the recommended option so that the contract is complete; if the owner chooses otherwise, the cited rows change.

---

## 2. General conventions

| # | Rule | Source |
|---|---|---|
| G-1 | All resource endpoints live under `/api/v1`. A breaking change needs `/api/v2`. Adding an optional request field, a response field, an endpoint or an error code is not breaking; clients must ignore unknown response fields and treat an unknown `code` by its HTTP status. | NFR-API-02 |
| G-2 | OpenAPI is served at `/openapi.json`, Swagger UI at `/docs`, ReDoc at `/redoc` (outside `/api/v1`, as D1 §4 lists them). Health is at `/health/live` and `/health/ready` (section 10). | NFR-API-03, D1, NFR-REL-06 |
| G-3 | JSON bodies only (`application/json`); errors use `application/problem+json`. A request body with another content type gets 415 `unsupported_media_type`. | NFR-API-01, ADR-0009 |
| G-4 | Field and query-parameter names are `snake_case`. Collection paths are plural nouns in kebab-case (`/budgets`, `/password-reset`). | NFR-API-05 |
| G-5 | Identifiers are UUID strings (canonical lower-case form on output; any valid UUID form accepted on input). A malformed UUID in a path gives 422 `validation_error`. | SEC-AUTHZ-05 |
| G-6 | Dates are `YYYY-MM-DD`. Budget months are `YYYY-MM`. Timestamps are output only, RFC 3339 in UTC with a `Z` suffix and microseconds (`2026-12-13T10:15:30.123456Z`). | NFR-API-05, NFR-REL-05 |
| G-7 | Money is a JSON string with its currency code beside it. `Money` (input and individual stored values) and `AggregateMoney` (output-only aggregates) follow D2 §4.3 exactly, including the OpenAPI patterns. JSON numbers are rejected with 422. | D2 §4.3, NFR-API-05, FR-TXN-03 |
| G-8 | Currency codes are case-insensitive on input and returned in upper case. Every currency input is validated by the central `core.currency` type (allow-list). | FR-CUR-01 to 04 |
| G-9 | **Unknown fields are rejected** with 422, in bodies and in query strings. Server-controlled fields (`id`, `user_id`, `role`, `status`, `created_at`, `updated_at`, `archived_at`, `balance`, `currency` of a transaction) are not part of any request schema, so sending one is an unknown field. **Proposed exception (DR-50):** on registration (E-01) and profile update (E-09), `role` and `status` are dropped before validation and never applied, so that SRS AC-01 ("the created user has role `user` and status `active`") can pass; they still do not appear in the OpenAPI schema (AC-14). | ADR-0006, SEC-AUTHZ-04, D2 §7.2 step 3, AC-01, AC-14 |
| G-10 | Create is `POST` on the collection: **201** with the created resource and a `Location` header. Read is `GET`: 200. Partial update is `PATCH`: 200 with the updated resource. Delete is `DELETE`: **204** with no body. Actions that are not CRUD are `POST` on a sub-path. | NFR-API-01 |
| G-11 | **PATCH semantics** (ADR-0027, ADR-0033 r2): only supplied fields are applied; a supplied field counts as set even with its current value; `null` clears an optional field (`description`, `notes`) and is a 422 on a required one; an empty object `{}` is valid, writes nothing and returns 200 with the current representation (DR-05). | ADR-0027 items 1–2, ADR-0033 |
| G-12 | Another user's resource and a missing resource are indistinguishable: **404** with the same body. This applies to path IDs **and to referenced IDs** in request bodies and to `replacement_category_id` (an `account_id`, `category_id` or replacement category that is missing or not visible to the requester). Filter IDs in list queries are not references: an unknown or foreign filter ID matches nothing (E-20). | SEC-AUTHZ-02, ADR-0006, register RC-01-AC8 |
| G-13 | Text fields: `name` and `full_name` have surrounding whitespace removed before validation; an empty result is a 422. `description` and `notes` are stored as sent. Passwords are never trimmed (PWD-03). | DQ-02 lengths; PWD-03; DR-21 |
| G-14 | Every response carries `X-Request-ID` (D6 §5). Responses to authenticated requests and to every `auth` endpoint carry `Cache-Control: no-store`. | NFR-OBS-01, D6 §6 |

### 2.1 Authentication classes

Each endpoint in section 6 has one of these classes. The class decides step 2 of the D2 §7.2 lifecycle.

| Class | Meaning | Source |
|---|---|---|
| **P** Public | No access token. `auth` public endpoints and docs. | D2 §7.2 |
| **P-NS** Public, no Session | Public and touches no database (suggestion endpoint, docs, liveness). | ADR-0029 item 4; R-D2-05 |
| **RT** Refresh-token | The opaque refresh token in the JSON body is the credential. | ADR-0005 rules 3, 8; DR-02 |
| **A-R** Authenticated read / `auth` flow | `Authorization: Bearer` access token; plain `current_user` (no user lock). Used by read-only routes and by the `auth` profile, password and deletion flows (AM-3: not "write routes"). | ADR-0005 rule 4, ADR-0006, ADR-0016, ADR-0024 item 4 |
| **A-W** Authenticated write route | Bearer token; **write-specific `current_user`** whose user query is `SELECT … FOR KEY SHARE`, the first statement of the transaction; a user that is gone gives 401. | ADR-0024 item 4; R-D2-14 |

An authentication failure on A-R or A-W is always 401 `authentication_failed` with `WWW-Authenticate: Bearer`, whatever the cause (ADR-0005 rule 6; N-4).

---

## 3. Error format (ADR-0009)

Every error is RFC 9457 Problem Details:

```json
{
  "type": "about:blank",
  "title": "Unprocessable Content",
  "status": 422,
  "detail": "The request contains invalid fields.",
  "code": "validation_error",
  "errors": [
    {"location": "body", "field": "amount", "code": "money_format", "message": "Use at most 2 decimal places, for example \"12.50\"."}
  ]
}
```

| Member | Rule |
|---|---|
| `type` | Always `about:blank`; the meaning is carried by `code`. |
| `title` | The HTTP reason phrase of `status`. |
| `status` | The HTTP status. |
| `detail` | A fixed human-readable message per `code`. It never contains a token, a hash, an email address, a password, an SQL fragment or a stack trace (NFR-OBS-02, SEC-AUTH-07). |
| `code` | Stable machine-readable code from section 4. |
| `errors` | Present only for 422 field errors: a list of `{location, field, code, message}`. `location` is `body`, `query` or `path`; `field` is a dotted path (`items.0.amount`). Password-policy failures use `field: "password"` or `"new_password"` and one entry per failed rule (PWD-07). |

No other member is added (ADR-0009 lists two extension members). The request ID is in the `X-Request-ID` header.

---

## 4. Error-code catalogue

### 4.1 Generic codes

| Status | `code` | When | Source |
|---|---|---|---|
| 401 | `authentication_failed` | Any access-token failure; user gone (N-4, ADR-0024 item 4); sign-in failure (known or unknown email, SEC-AUTH-05); any refresh failure (ADR-0005 rules 15–17); the sign-in success transaction finding a changed hash or no user (ADR-0025 item 6). One body for all. | ADR-0005, ADR-0009 |
| 404 | `not_found` | Unknown route. | — |
| 405 | `method_not_allowed` | Known path, wrong method. | — |
| 409 | `concurrent_modification` | (a) A transaction edit whose re-check of an unsupplied validation field fails (ADR-0024 item 8, OD-3); (b) a credential flow whose revalidation finds the stored password hash changed (ADR-0025 item 4); (c) a PostgreSQL deadlock (40P01) or serialisation failure (40001) (ADR-0024 item 13; DR-03). Nothing is written. The server never retries; the client may retry the request. | ADR-0024, ADR-0025, DR-03 |
| 413 | `payload_too_large` | Body above the configured limit (D6 §6). | D6 |
| 415 | `unsupported_media_type` | Body not JSON. | G-3 |
| 422 | `validation_error` | Schema validation: types, formats, lengths, ranges, unknown fields, JSON numbers for money, malformed JSON. `errors` lists the fields. | SEC-DATA-03, D2 §4.3 |
| 422 | `aggregate_out_of_range` | A computed aggregate (balance, report figure, budget spent or remaining) outside ±999,999,999,999,999,999.99. No partial body is returned. | D3 §5.3 (F-04), D2 §4.3 item 4; DR-04 |
| 429 | `rate_limited` | A rate-limit check refused the request. `Retry-After` (seconds until the latest limiting window ends) is set. Identical for known and unknown emails. | SEC-AUTH-04, ADR-0023 item 11 |
| 500 | `internal_error` | Any unexpected error, including a transfer-edit statement affecting other than one row (ADR-0024 item 9) and a failed security-state commit (ADR-0021 item 6). Generic body. | NFR-OBS-03, ADR-0009 |

### 4.2 Domain codes

| Status | `code` | Endpoint(s) | Meaning | Source |
|---|---|---|---|---|
| 409 | `email_already_registered` | Register | Unique index on normalised email (D3 I-01) | AC-01, ADR-0025 item 5 |
| 422 | `password_policy_violation` | Register, password change, reset completion | One `errors` entry per failed rule, with rule codes `pwd_min_length` (PWD-01), `pwd_max_length` (PWD-02), `pwd_breached` (PWD-05), `pwd_equals_email` (PWD-06) | FR-AUTH-02, PWD-07 |
| 422 | `unsupported_currency` | Every currency input, including registration `default_currency` (never falls back) | Not on the allow-list or not a 3-letter code | FR-CUR-01, AC-15; **D5-RC02-2** |
| 422 | `current_password_incorrect` | Password change, user deletion | The confirmation password does not verify. Nothing written. | FR-AUTH-07, FR-AUTH-08, ADR-0025 item 4 |
| 422 | `reset_token_invalid` | Reset completion | Token unknown, expired, used, replaced, or its user gone; one body for all (S2 increment applies, ADR-0025 item 4) | FR-AUTH-09, SEC-AUTH-06 |
| 404 | `account_not_found` | Accounts by path; any `account_id` reference | Missing or another user's account | SEC-AUTHZ-02; **D5-RC01-3** |
| 404 | `transaction_not_found` | Transactions by path | Missing, another user's, or a transfer leg ID (legs are not transactions) | ADR-0024 item 8 step 1 |
| 404 | `transfer_not_found` | Transfers by path | Missing or another user's | ADR-0024 item 9 |
| 404 | `category_not_found` | Categories by path; any `category_id` or `replacement_category_id` | Missing, another user's, deleted concurrently, **or a system category named in a rename or delete** (the requester-scoped predicate finds 0 rows) | ADR-0024 item 5, ADR-0026 items 3 and 5; DR-10 |
| 404 | `budget_not_found` | Budgets by path | Missing or another user's | ADR-0024 item 10 |
| 409 | `account_name_taken` | Account create, rename | Unique `(user_id, name)` (D3 I-09) | FR-ACC-02 |
| 409 | `account_in_use` | Account delete | Account has entries or transfers (DP-16 check, or the `NO ACTION` FK backstop) | FR-ACC-06, ADR-0024 item 7 |
| 409 | `account_currency_locked` | Account update with `currency` | Account has an entry or transfer (service check, or composite-FK backstop) | FR-ACC-07 |
| 422 | `account_archived` | Transaction create or edit; transfer create or edit | The resulting account (or either transfer account) is archived | FR-ACC-05, AC-06, register RC-01; **D5-RC01-1** |
| 422 | `currency_mismatch` | Transaction move; transfer create | Resulting account's currency differs from the entry's, or the two transfer accounts differ | FR-TRF-03, AC-06, register RC-01.2; **D5-RC01-2** |
| 422 | `same_account` | Transfer create | `from_account_id` equals `to_account_id` | FR-TRF-03 |
| 422 | `date_in_future` | Transaction and transfer create and edit | Date later than the user's today | FR-TXN-08, FR-TRF-07, AC-12 |
| 422 | `category_type_mismatch` | Transaction create and edit; budget create and edit; category delete with replacement | Category type differs from the transaction type; budget category not `expense`; replacement of the other type | FR-TXN-02, FR-BUD-01, FR-CAT-05, AC-07 |
| 409 | `category_name_taken` | Category create, rename | Case-insensitive clash with the user's or a system category of the same type | FR-CAT-04 |
| 409 | `category_in_use` | Category delete without replacement | Used by transactions or budgets; a replacement is required | FR-CAT-05, ADR-0026 item 2 |
| 422 | `replacement_is_same_category` | Category delete | Replacement ID equals the deleted ID; rejected before any lock | ADR-0026 item 1.1 |
| 409 | `budget_already_exists` | Budget create and edit (copy skips instead) | Unique `(user_id, category_id, currency, month)` | FR-BUD-02, AC-08 |
| 409 | `budget_reassignment_conflict` | Category delete with replacement | Reassignment would duplicate a budget | FR-CAT-05, ADR-0026 item 1.4 |
| 422 | `same_month` | Budget copy | Source and target month are equal | FR-BUD-06 |

**Order of checks.** Schema (422 `validation_error`) runs before authentication-dependent work only for public endpoints; on A-R and A-W endpoints FastAPI resolves `current_user` first, so an unauthenticated request gets 401 even with an invalid body. Within a service, the order is the one in the cited D4 diagram or ADR; a test asserts only one error per request.

---

## 5. Pagination, filtering and sorting

| Rule | Value | Source |
|---|---|---|
| Parameters | `page` (integer ≥ 1, default 1); `page_size` (integer 1 to 100, default 20). Out of range gives 422. | FR-TXN-05, AC-10 |
| Envelope | `{"items": [...], "total": 45, "page": 3, "page_size": 20}`. `total` counts all matching rows. A page beyond the end returns `items: []` with the true `total`. | FR-TXN-05, AC-10 |
| Stable order | Every sort ends with a unique tie-breaker (`id`), so pages never overlap. | D3 §9.2 |
| Bounded lists | Every response array whose length grows with user-created records is paginated. Arrays bounded by configuration (currencies) or by the request (at most 12 months) are not. Report endpoints that list accounts or categories paginate those rows and compute their totals over **all** rows. | NFR-PERF-03; DR-12 |
| Date ranges | `date_from` and `date_to` are inclusive. `date_from > date_to` gives 422. | FR-TXN-06, FR-REP-01 |
| Amount ranges | `amount_min` and `amount_max` are `Money` (strictly positive, ≤ 2 decimals). `amount_min > amount_max` gives 422. | FR-TXN-06, D3 §1.4 |
| Text search | `q`: 1 to 255 characters; case-insensitive substring of `description`; `%`, `_` and `\` are escaped, so they match literally. | FR-TXN-06, D3 §9.2 (DP-13) |
| Sort syntax | `sort` takes one value; a leading `-` means descending. | FR-TXN-07 |

---

## 6. Endpoint catalogue

"Errors" lists the domain codes beyond the generic 401, 422 `validation_error`, 429 and 500 that may apply.

### 6.1 Authentication and profile (`auth`)

| # | Method and path | Class | Request | Success | Errors | Requirements | Behaviour source |
|---|---|---|---|---|---|---|---|
| E-01 | `POST /api/v1/auth/register` | P | `email`, `password`, `full_name`; optional `country`, `default_currency` | 201 `UserProfile`; `Location: /api/v1/users/me` | `email_already_registered`, `password_policy_violation`, `unsupported_currency` | FR-AUTH-01, 02, PWD-01–08, AC-01, AC-14, RC-02.1 | SD-03; ADR-0025 item 5; ADR-0029 items 1–3, 5 (**D5-RC02-1**) |
| E-02 | `GET /api/v1/auth/currency-suggestion?country=EG` | P-NS | `country` optional, any string | 200 `{"currency": "EGP"}` | none (a missing or malformed country gives the fallback) | FR-AUTH-12 (Should), RC-02-AC4 | ADR-0029 item 4 (**D5-RC02-3**) |
| E-03 | `POST /api/v1/auth/sign-in` | P | `email`, `password` (1–128 characters) | 200 `TokenPair` | `authentication_failed`, `rate_limited` | FR-AUTH-03, SEC-AUTH-04, 05, AC-02 | SD-04; ADR-0005 rule 25, ADR-0020 rule 9, ADR-0021 S1, ADR-0023 |
| E-04 | `POST /api/v1/auth/refresh` | RT | `refresh_token` | 200 `TokenPair` | `authentication_failed` | FR-AUTH-04, SEC-AUTH-03, AC-02 | SD-06, SD-07; ADR-0005 rules 15–22, ADR-0021 S3 |
| E-05 | `POST /api/v1/auth/sign-out` | RT | `refresh_token` | **204**, also for an unknown token (N-9) | none | FR-AUTH-05, AC-02 | SD-08; ADR-0005 rule 23; DR-02 |
| E-06 | `POST /api/v1/auth/password-reset/request` | P | `email` | **202** with the fixed body `{"detail": "If the email is registered, a reset message will be sent."}`, identical for every email | `rate_limited` (identical for unknown emails) | FR-AUTH-09 (a)(b), SEC-AUTH-04, AC-13 | SD-10; ADR-0011, ADR-0028 |
| E-07 | `POST /api/v1/auth/password-reset/complete` | P | `token` (string, 1–256 characters), `new_password` (string; **shape only**, policy in the service, N-6) | **204** | `reset_token_invalid`, `password_policy_violation`, `rate_limited` | FR-AUTH-09 (c), SEC-AUTH-04, 06, AC-13 | SD-11; ADR-0023 item 12, ADR-0025, ADR-0021 S2 |
| E-08 | `GET /api/v1/users/me` | A-R | — | 200 `UserProfile` | — | FR-AUTH-06 | ADR-0016 |
| E-09 | `PATCH /api/v1/users/me` | A-R | any of `full_name`, `default_currency`, `time_zone` (IANA name) | 200 `UserProfile` | `unsupported_currency` | FR-AUTH-06, AC-14, SEC-AUTHZ-04 | ADR-0024 item 2 (the `UPDATE` is the lock); ADR-0027, ADR-0033 |
| E-10 | `POST /api/v1/users/me/password` | A-R | `current_password`, `new_password` | **204** | `current_password_incorrect`, `password_policy_violation`, `concurrent_modification` | FR-AUTH-07 | SD-09; ADR-0025 |
| E-11 | `POST /api/v1/users/me/deletion` | A-R | `password` | **204** | `current_password_incorrect`, `concurrent_modification` | FR-AUTH-08, SEC-DATA-07 | SD-12; ADR-0017, ADR-0023 item 10, ADR-0025 |

Notes:

- **E-01.** Registration does not sign in. A malformed `country` is never a 422 (ADR-0029 item 1). The response never contains `password`, `role` or `status`.
- **E-05 credential (D2 assumption 9; DR-02).** Sign-out takes the refresh token only. An access token is not required: the refresh token identifies the family to revoke, the access token may already be expired when a client signs out, and ADR-0005 rule 8 already limits refresh tokens to this endpoint and refresh. If the owner chooses "both", E-05 becomes A-R plus RT and D2 §7.2 changes.
- **E-06 and E-07.** No response ever contains a reset token, a hash or a link (SEC-AUTH-07).
- **E-11.** `POST …/deletion` instead of `DELETE /users/me` with a body, because a body on `DELETE` has no defined semantics in HTTP and some intermediaries drop it.
- **Email** cannot be changed in v1.0 (no requirement; ADR-0025 item 9 relies on it).

Schemas:

```json
// UserProfile
{"id": "4f8c…", "email": "eyad@example.com", "full_name": "Eyad Mohamed", "default_currency": "EGP",
 "time_zone": "Africa/Cairo", "created_at": "2026-12-13T10:15:30.123456Z", "updated_at": "2026-12-13T10:15:30.123456Z"}
// TokenPair
{"access_token": "eyJ…", "token_type": "bearer", "expires_in": 900, "refresh_token": "Q2x…"}
```

`expires_in` is the access-token lifetime in seconds (SEC-AUTH-02). The refresh token is 256 random bits encoded base64url without padding (43 characters; ADR-0005 rule 2).

### 6.2 Accounts (`accounts`)

| # | Method and path | Class | Request | Success | Errors | Requirements | Behaviour source |
|---|---|---|---|---|---|---|---|
| E-12 | `POST /api/v1/accounts` | A-W | `name`, `type`; optional `currency` (default: user's default currency), `opening_balance` (`Money`, may be negative, default `"0.00"`) | 201 `Account` | `account_name_taken`, `unsupported_currency` | FR-ACC-01, 02, AC-15 | D3 §4.6 |
| E-13 | `GET /api/v1/accounts?archived=&page=&page_size=` | A-R | `archived` optional boolean (absent: all) | 200 page of `Account`, sorted by `name`, then `id` | — | FR-ACC-03, 04 | ADR-0003 |
| E-14 | `GET /api/v1/accounts/{account_id}` | A-R | — | 200 `Account` | `account_not_found`, `aggregate_out_of_range` | FR-ACC-03, 04 | ADR-0003 |
| E-15 | `PATCH /api/v1/accounts/{account_id}` | A-W | any of `name`, `currency` | 200 `Account` | `account_not_found`, `account_name_taken`, `account_currency_locked`, `unsupported_currency` | FR-ACC-02, 03, 07 | ADR-0024 items 3, 10; ADR-0027, ADR-0033 |
| E-16 | `POST /api/v1/accounts/{account_id}/archive` | A-W | no body | 200 `Account`; idempotent (already archived: nothing written, `archived_at` kept) | `account_not_found` | FR-ACC-03, 05 | ADR-0024 item 3 |
| E-17 | `POST /api/v1/accounts/{account_id}/unarchive` | A-W | no body | 200 `Account`; idempotent | `account_not_found` | FR-ACC-05 | ADR-0024 item 3 |
| E-18 | `DELETE /api/v1/accounts/{account_id}` | A-W | — | 204 | `account_not_found`, `account_in_use` | FR-ACC-06 | SD-17b; ADR-0024 item 7 (DP-16) |

```json
// Account
{"id": "…", "name": "Cash", "type": "cash", "currency": "EGP", "opening_balance": "1000.00",
 "balance": "1300.00", "archived": false, "archived_at": null,
 "created_at": "…", "updated_at": "…"}
```

`balance` is `AggregateMoney` (FR-ACC-04, D2 §4.3). `type` and `opening_balance` are not updatable in v1.0 (no requirement); sending them in a PATCH is an unknown field. An account activity list (FR-TRF-06 "may appear") is not in v1.0 (DR-17).

### 6.3 Transactions (`transactions`)

| # | Method and path | Class | Request | Success | Errors | Requirements | Behaviour source |
|---|---|---|---|---|---|---|---|
| E-19 | `POST /api/v1/transactions` | A-W | `account_id`, `type` (`income`/`expense`), `amount` (`Money` > 0), `date`, `category_id`; optional `description` (≤ 255), `notes` (≤ 2,000) | 201 `Transaction` | `account_not_found`, `account_archived`, `category_not_found`, `category_type_mismatch`, `date_in_future` | FR-TXN-01–03, 08, FR-ACC-05, AC-04, 05, 07, 12, RC-01-AC1 | SD-13; ADR-0024 items 5, 6 |
| E-20 | `GET /api/v1/transactions` | A-R | filters and sort below | 200 page of `Transaction` | `account_not_found` and `category_not_found` are **not** raised for filter IDs: an unknown or foreign ID simply matches nothing | FR-TXN-05–07, AC-03, AC-10 | D3 §9.2 |
| E-21 | `GET /api/v1/transactions/{transaction_id}` | A-R | — | 200 `Transaction` | `transaction_not_found` | FR-TXN-04 | — |
| E-22 | `PATCH /api/v1/transactions/{transaction_id}` | A-W | any of `account_id`, `type`, `amount`, `date`, `category_id`, `description`, `notes` | 200 `Transaction` | `transaction_not_found`, `account_not_found`, `account_archived`, `currency_mismatch`, `category_not_found`, `category_type_mismatch`, `date_in_future`, `concurrent_modification` | FR-TXN-04, FR-ACC-08, AC-04, RC-01-AC2, AC3, AC6–AC8 | SD-14; ADR-0024 item 8; ADR-0027, ADR-0033 |
| E-23 | `DELETE /api/v1/transactions/{transaction_id}` | A-W | — | 204 | `transaction_not_found` | FR-TXN-04, RC-01-AC5 | ADR-0024 item 10 (no account lock) |

**E-20 query parameters.** `date_from`, `date_to`, `account_id`, `category_id`, `type`, `amount_min`, `amount_max`, `q`, `sort` ∈ {`-date` (default), `date`, `-amount`, `amount`}, `page`, `page_size`. Order: date sorts use `entry_date`, then `created_at` in the same direction, then `id` (D3 I-19); amount sorts use `amount`, then `id`. Transfer legs never appear (D3 I-19 `transfer_id IS NULL`; FR-TRF-04).

**E-22 notes.** Changing `type` without `category_id` keeps the stored category, so a type change normally needs a matching `category_id` (otherwise `category_type_mismatch`). Moving to another user's account gives `account_not_found` and writes nothing (RC-01-AC8). The `currency` of a transaction always follows its account and is never input.

```json
// Transaction
{"id": "…", "account_id": "…", "type": "expense", "amount": "250.00", "currency": "EGP",
 "date": "2026-03-14", "category_id": "…", "description": "Groceries", "notes": null,
 "created_at": "…", "updated_at": "…"}
```

`created_at` and `updated_at` satisfy FR-TXN-09; `updated_at` follows ADR-0033 r2.

### 6.4 Transfers (`transfers`)

| # | Method and path | Class | Request | Success | Errors | Requirements | Behaviour source |
|---|---|---|---|---|---|---|---|
| E-24 | `POST /api/v1/transfers` | A-W | `from_account_id`, `to_account_id`, `amount` (`Money` > 0), `date`; optional `description` (≤ 255) | 201 `Transfer` | `account_not_found`, `same_account`, `account_archived`, `currency_mismatch`, `date_in_future` | FR-TRF-01–03, 07, AC-06, AC-12 | SD-15; ADR-0024 item 6 |
| E-25 | `GET /api/v1/transfers?date_from=&date_to=&account_id=&sort=&page=&page_size=` | A-R | `account_id` matches either side; `sort` ∈ {`-date` (default), `date`} with `created_at`, `id` tie-breakers | 200 page of `Transfer` | — | FR-TRF-06 | D3 I-15 |
| E-26 | `GET /api/v1/transfers/{transfer_id}` | A-R | — | 200 `Transfer` | `transfer_not_found` | FR-TRF-06 | — |
| E-27 | `PATCH /api/v1/transfers/{transfer_id}` | A-W | any of `amount`, `date`, `description` (the accounts cannot change, MD-3) | 200 `Transfer` | `transfer_not_found`, `account_archived`, `date_in_future` | FR-TRF-05, 07, RC-01-AC4 | SD-16; ADR-0024 item 9; ADR-0033 item 4 |
| E-28 | `DELETE /api/v1/transfers/{transfer_id}` | A-W | — | 204 | `transfer_not_found` | FR-TRF-05, AC-06, RC-01-AC5 | ADR-0024 item 9 |

```json
// Transfer (legs are not exposed: D2 Q-02, DR-09)
{"id": "…", "from_account_id": "…", "to_account_id": "…", "amount": "200.00", "currency": "EGP",
 "date": "2026-03-14", "description": null, "created_at": "…", "updated_at": "…"}
```

### 6.5 Categories (`categories`)

| # | Method and path | Class | Request | Success | Errors | Requirements | Behaviour source |
|---|---|---|---|---|---|---|---|
| E-29 | `GET /api/v1/categories?type=&page=&page_size=` | A-R | `type` optional | 200 page of `Category` (system and own), sorted by `type`, lower-case `name`, `id` | — | FR-CAT-01, 02 | D3 §4.7 |
| E-30 | `GET /api/v1/categories/{category_id}` | A-R | — | 200 `Category` (system or own) | `category_not_found` | FR-CAT-02 | — |
| E-31 | `POST /api/v1/categories` | A-W | `name`, `type` | 201 `Category` | `category_name_taken` | FR-CAT-03, 04 | D3 §4.7 |
| E-32 | `PATCH /api/v1/categories/{category_id}` | A-W | `name` (the type cannot change; `type` is an unknown field) | 200 `Category` | `category_not_found` (also for a system category), `category_name_taken` | FR-CAT-02–04, AC-07 | ADR-0024 item 10; ADR-0027, ADR-0033 |
| E-33 | `DELETE /api/v1/categories/{category_id}?replacement_category_id=` | A-W | optional replacement | 204 | `category_not_found` (deleted category: missing, foreign or system; replacement: missing or foreign), `replacement_is_same_category`, `category_type_mismatch`, `category_in_use`, `budget_reassignment_conflict` | FR-CAT-02, 05, AC-07 | SD-18; ADR-0026 |

```json
// Category
{"id": "…", "name": "Groceries", "type": "expense", "is_system": true, "created_at": "…", "updated_at": "…"}
```

### 6.6 Budgets (`budgets`)

| # | Method and path | Class | Request | Success | Errors | Requirements | Behaviour source |
|---|---|---|---|---|---|---|---|
| E-34 | `POST /api/v1/budgets` | A-W | `category_id`, `currency`, `month` (`YYYY-MM`), `amount` (`Money` > 0) | 201 `Budget` | `category_not_found`, `category_type_mismatch`, `unsupported_currency`, `budget_already_exists` | FR-BUD-01, 02, AC-08 | ADR-0024 item 5 |
| E-35 | `GET /api/v1/budgets?month=&currency=&category_id=&page=&page_size=` | A-R | filters optional | 200 page of `Budget`, sorted by `month` descending, `currency`, `category_id`, `id` | `aggregate_out_of_range` | FR-BUD-03–05 | D3 I-14, I-21 |
| E-36 | `GET /api/v1/budgets/{budget_id}` | A-R | — | 200 `Budget` | `budget_not_found`, `aggregate_out_of_range` | FR-BUD-03–05 | — |
| E-37 | `PATCH /api/v1/budgets/{budget_id}` | A-W | any of `category_id`, `currency`, `month`, `amount` | 200 `Budget` | `budget_not_found`, `category_not_found`, `category_type_mismatch`, `unsupported_currency`, `budget_already_exists` | FR-BUD-03 | ADR-0024 item 10 (Q-1); ADR-0027, ADR-0033 |
| E-38 | `DELETE /api/v1/budgets/{budget_id}` | A-W | — | 204 | `budget_not_found` | FR-BUD-03 | ADR-0024 item 10 |
| E-39 | `POST /api/v1/budgets/copy` | A-W | `source_month`, `target_month` | 200 `{"created": 3, "skipped": 2}` | `same_month` | FR-BUD-06 (Should) | **Lock sequence Proposed: DR-08** |

```json
// Budget
{"id": "…", "category_id": "…", "currency": "EGP", "month": "2026-03", "amount": "400.00",
 "spent": "340.00", "remaining": "60.00", "percentage_used": "85.00", "status": "warning",
 "created_at": "…", "updated_at": "…"}
```

- `spent` and `remaining` are `AggregateMoney`; `amount` is `Money` (D2 §4.3).
- `status` is decided on exact `Decimal` values: `on_track` when `spent × 100 < amount × 80`; `warning` when `amount × 80 ≤ spent × 100 ≤ amount × 100`; `exceeded` otherwise (FR-BUD-05).
- `percentage_used` is `spent / amount × 100`, rounded half-up to 2 decimals, as a string (DR-22). It is for display; `status` never uses the rounded value.
- **E-39** copies each source-month budget whose `(category, currency)` has no budget in the target month, and skips the rest (FR-BUD-06). A source budget whose category was deleted concurrently is counted as skipped (DR-08).

### 6.7 Reports (`reports`)

Every report and every dashboard section carries `"kind": "performance"` or `"kind": "balance"` (FR-REP-00). All amounts are `AggregateMoney`, grouped by currency, never converted (FR-REP-05). Any report can return `aggregate_out_of_range`.

| # | Method and path | Class | Parameters | Response | Requirements |
|---|---|---|---|---|---|
| E-40 | `GET /api/v1/reports/summary` | A-R | `date_from`, `date_to` (required); `currency` optional | `{"kind": "performance", "date_from", "date_to", "currencies": [{"currency", "income", "expenses", "net"}]}`; currencies with any income or expense in the range, sorted by code | FR-REP-00, 01, 05, AC-05, AC-09 |
| E-41 | `GET /api/v1/reports/spending-by-category` | A-R | `date_from`, `date_to` (required); `currency` optional; `page`, `page_size` | `{"kind": "performance", "totals": [{"currency", "expenses"}], "items": [{"currency", "category_id", "category_name", "amount", "share"}], "total", "page", "page_size"}`; items sorted by `currency`, `amount` descending, `category_id`; `share` = amount ÷ currency total × 100, string, half-up, 2 decimals | FR-REP-02, 05, AC-09 |
| E-42 | `GET /api/v1/reports/monthly-trend` | A-R | `months` 1 to 12 (default 12); `currency` optional | `{"kind": "performance", "currencies": [{"currency", "months": [{"month": "2026-03", "income", "expenses"}]}]}`; the window is the last `months` calendar months **including** the current month in the user's time zone; months with no activity show `"0.00"` | FR-REP-03, 05, AC-09 |
| E-43 | `GET /api/v1/reports/balances` | A-R | `page`, `page_size` | `{"kind": "balance", "totals": [{"currency", "balance"}], "items": [{"account_id", "name", "currency", "archived", "balance"}], "total", "page", "page_size"}`; archived accounts included; totals over all accounts | FR-REP-00, 04, 05, FR-ACC-05, AC-09 |
| E-44 | `GET /api/v1/reports/dashboard` | A-R | — | three sections, below | FR-REP-06 (Should), AC-09 |

**E-44 sections** (current month in the user's time zone):

```json
{
  "month": "2026-12",
  "month_summary": {"kind": "performance", "currencies": [{"currency": "EGP", "income": "1000.00", "expenses": "300.00", "net": "700.00"}]},
  "account_balances": {"kind": "balance", "totals": [{"currency": "EGP", "balance": "2700.00"}], "items": [/* as E-43 items, at most 100 */], "total": 2},
  "budget_status": {"kind": "performance", "items": [/* Budget, at most 100 */], "total": 3}
}
```

The account-balances section gives per-currency totals over all accounts and per-account rows (at most 100, sorted by `name`, `id`, archived included), so AC-09 can observe both sides of a transfer; the rest are in E-43. The budget section lists at most 100 budgets of the month (sorted as E-35) with the full count in `total`; the rest are in E-35 with `month=` (DR-12).

### 6.8 Operational endpoints

| # | Path | Class | Response | Source |
|---|---|---|---|---|
| E-45 | `GET /health/live` | P-NS | 200 `{"status": "ok"}`. Never touches PostgreSQL. | NFR-REL-06; OD-9 (N-11); DR-13 |
| E-46 | `GET /health/ready` | P, own short connection (no Session, no helper) | 200 `{"status": "ok", "database": "ok"}`, or **503** `{"status": "unavailable", "database": "unavailable"}`; no error detail | NFR-REL-06; D2 §7.2; DR-13 |
| E-47 | `GET /openapi.json`, `/docs`, `/redoc` | P-NS | FastAPI defaults | NFR-API-03, D1 |

---

## 7. OpenAPI requirements

1. Every endpoint has request and response schemas, at least one example per schema, and each documented error status with an example Problem Details body (SRS §9.2 item 5).
2. `Money` and `AggregateMoney` are `type: string` with the D2 §4.3 patterns; no money field is `number`.
3. No request schema contains `role`, `status`, `id`, `user_id`, `created_at`, `updated_at`, `archived_at` or `balance` (AC-14, SEC-AUTHZ-04).
4. Security schemes: `bearerAuth` (HTTP bearer, JWT) on A-R and A-W endpoints only.
5. The generated document is committed as a CI artifact, not hand-written (D7 §6).

---

## 8. Resolution of open items assigned to D5

| Item | Source | Resolution in D5 | Status |
|---|---|---|---|
| D5-RC01-1 | Register §3.4 | 422 `account_archived` | Proposed (DR-14) |
| D5-RC01-2 | Register §3.4 | 422 `currency_mismatch` | Proposed (DR-14) |
| D5-RC01-3 | Register §3.4 | 404 `account_not_found`, identical for missing and foreign | Proposed (DR-14) |
| D5-RC02-1 | Register §4.4 | E-01 fields `country`, `default_currency` | Proposed (DR-14) |
| D5-RC02-2 | Register §4.4 | 422 `unsupported_currency` | Proposed (DR-14) |
| D5-RC02-3 | Register §4.4 | E-02 | Proposed (DR-14) |
| 409 concurrent modification (OD-3) | D4 §6.3 | 409 `concurrent_modification` | Proposed (DR-14) |
| 401 for a deleted user (N-4) | D4 §6.3 | Confirmed: 401 `authentication_failed` | Proposed (DR-14) |
| Sign-out success status (N-9) | D4 §6.3 | 204, also for an unknown token | Proposed (DR-14) |
| System or foreign category in a deletion (OD-6, ADR-0026 item 5) | D4 §6.3 | 404 `category_not_found` | Proposed (DR-10) |
| Sign-out credential (D2 assumption 9) | D2 §11 | Refresh token only | Proposed (DR-02) |
| ETag / `If-Match` (OD-2) | D4 §6.3 | Not in v1.0 | Deferred (DR-16) |
| Reset-completion schema shape only (N-6) | D4 §6.3 | E-07 | Proposed (DR-14) |
| Suggestion endpoint path and module (R-D2-05) | D2 §12.1 | E-02, `auth` router, no Session | Proposed (DR-14) |
| Write-specific `current_user` per route (R-D2-14) | D2 §12.1 | Class A-W in section 6 | Proposed (DR-14) |
| Transfer legs in the API (D2 Q-02) | D2 §12 | Not exposed | Proposed (DR-09) |
| Deadlock code (U-2, ADR-0024 item 13) | ADR-0024 | 409 `concurrent_modification` | Proposed (DR-03) |
| Aggregate-range error (D3 F-04) | D3 §14.3 | 422 `aggregate_out_of_range` | Proposed (DR-04) |
| Budget-copy API (ADR-0024 Consequences) | ADR-0024 | E-39 | Proposed (DR-08) |
| Empty PATCH response | ADR-0033 r2 | 200, nothing written | Proposed (DR-05) |

---

## 9. Test expectations (inputs to D8)

| ID | Level | Expectation |
|---|---|---|
| T-API-1 | Contract | The OpenAPI document lists exactly E-01 to E-47; every endpoint has schemas and examples; money fields are strings with the D2 patterns; no request schema contains a server-controlled field (AC-14). |
| T-API-2 | Integration | Every error response is `application/problem+json` with `type`, `title`, `status`, `detail`, `code`; 422 bodies have `errors`; no body contains a token, hash, email address or SQL text. |
| T-API-3 | Integration | Each code in section 4 is produced by at least one test. |
| T-API-4 | Integration | Unknown body fields and unknown query parameters give 422 on every endpoint (parametrised); the only exception is `role` and `status` on E-01 and E-09 (DR-50). |
| T-API-5 | Integration | Pagination: AC-10, a page past the end, `page_size` 0 and 101, stable order with equal dates. |
| T-API-6 | Integration | Every A-R and A-W endpoint returns the same 401 body for a missing, malformed, expired, wrongly signed, wrong-`typ` token and for a deleted user. |
| T-API-7 | Integration | Each path-ID endpoint returns the same 404 body for a missing ID and for another user's ID (AC-03), and the same for referenced IDs (RC-01-AC8). |
| T-API-8 | Integration | Empty PATCH on each updatable resource returns 200, writes nothing, and leaves `updated_at` unchanged (ADR-0033 r2 case (c)). |
| T-API-9 | Integration | `Retry-After` on 429 is a positive integer and identical in shape for known and unknown emails. |
| T-API-10 | Integration | Reports and dashboard sections carry the correct `kind`; AC-09. |

---

## 10. Revision history

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-13 | First draft: conventions, error format and catalogue, pagination, endpoint catalogue E-01 to E-47, OpenAPI rules, resolution of the D5 placeholders, tests. Proposed. |
| 0.1 r1 | 2026-12-13 | References to ADR-0033 updated from r1 to r2 (baseline, G-11, §6 note, empty-PATCH row, T-API-8). No semantic change. Proposed. |
