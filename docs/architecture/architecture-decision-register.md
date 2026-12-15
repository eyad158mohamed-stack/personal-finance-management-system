# Architecture Decision Register: open items across D1 to D10 and the ADRs

| Field | Value |
|---|---|
| Document | Consolidated register of every unresolved or recently resolved architecture item |
| Phase | 2: System Architecture (completion) |
| Version | 0.1 r7 |
| Status | **Approved** by the owner on 2026-12-14 (DR-45). Items marked Accepted below were decided by the owner on 2026-12-14 or 2026-12-15, and DR-46 is marked Completed; every other recommendation stays Proposed until the owner approves it. Nothing here changes an approved document or an accepted ADR. |
| Date | 2026-12-13 |
| Sources searched | SRS v0.3; register v1.1; architecture proposal v0.3; D1 v0.2; D2 v0.6 and v0.7 r2 (§11, §12, §12.1); D3 v0.8 r1 (§14.3); D4 scope v0.7, D4 v0.2 (§6.3), decision report; governance report v0.4; ADR-0000 to ADR-0033; D5 to D10 v0.1 |

## 1. Classification

| Class | Meaning | Count |
|---|---|---|
| **MUST** | Must be decided before the Phase 3 task that implements it starts. Each has one recommendation and exact wording. | 22 |
| **CAN** | Can be defined during implementation; D5 to D8 already propose a default that works. | 19 |
| **DEFERRED** | Beyond v1.0. | 9 |
| **RESOLVED** | Already decided by the owner; listed so nothing looks open by mistake. | 14 groups |

"Before" names the first Phase 3 task (section G of the handoff) that depends on the item. Optional improvements are never MUST.

---

## 2. MUST RESOLVE BEFORE IMPLEMENTATION

### DR-01 Same-value PATCH and `updated_at` (ADR-0033 r2)

- **Recommendation.** Accept ADR-0033 r2: empty PATCH issues no `UPDATE` and leaves `updated_at` unchanged; any PATCH with at least one supplied field issues one `UPDATE` whose `SET` list is exactly the supplied columns plus `updated_at`, even for equal values; T-UPD-1 cases (a) to (d).
- **Trade-off.** Deterministic `SET` lists and full ADR-0027 item 2 semantics, against one extra (harmless) write for a same-value PATCH, which writes `updated_at` (set to the transaction timestamp per ADR-0033 r2 item 6, so the stored value need not differ from or be later than the previous one); the plain ORM-assignment path becomes non-conforming.
- **Affects.** ADR-0033; D3 v0.8 r1 §1.3, §11.3, §11.5, F-11; D5 G-11; D6 §4.3; D8 T-UPD-1, T-API-8.
- **Exact wording.** ADR-0033 r2 items 2, 3 and 5 as written.
- **Before.** First update use case (task 6). **Status:** Accepted by the owner on 2026-12-14 (ADR-0033 r2 accepted).

### DR-02 Sign-out credential (D2 assumption 9)

- **Recommendation.** Refresh token only, in the JSON body; 204 also for an unknown token.
- **Trade-off.** Works when the access token has expired; anyone holding the refresh token can already use it, so requiring an access token adds no protection. Against: a stolen refresh token can sign the session out (it could also rotate it).
- **Affects.** D5 E-05; D2 §7.2 class unchanged; D4 SD-08; AC-02.
- **Exact wording.** "Sign-out accepts only the refresh token in the JSON body and returns 204, also when the token is unknown, used or expired."
- **Before.** Task 8 (sign-in, refresh, sign-out). **Status:** Accepted by the owner on 2026-12-14 ("accept all recommendations").

### DR-03 Deadlock and serialisation failures (ADR-0024 item 13, Q-3)

- **Recommendation.** Map SQLSTATE 40P01 and 40001 to **409 `concurrent_modification`**; no automatic server retry in v1.0; log `db.conflict` at WARNING.
- **Trade-off.** Consistent with OD-3 and ADR-0020 (one transaction per request); clients must retry. A server retry would hide rare deadlocks but needs a new ADR.
- **Affects.** D5 §4.1; D6 §4.6, §5; D8 T-ERR-2.
- **Exact wording.** "A deadlock (40P01) or serialisation failure (40001) returns 409 `concurrent_modification` with nothing written. The server does not retry."
- **Before.** Task 4 (`core.errors`). **Status:** Accepted by the owner on 2026-12-14 (recommended option).

### DR-04 Aggregate outside the supported range (D3 F-04)

- **Recommendation.** **422 `aggregate_out_of_range`**, fixed detail, no partial body.
- **Trade-off.** Signals a domain limit rather than a server fault (500) and is testable; for a parameterless GET a client cannot fix it, but the range (10^18) is unreachable at SRS scale (50,000 × 10^12 = 5 × 10^16).
- **Affects.** D3 §5.3, F-04; D2 §4.3 item 4; D5 §4.1; D6 §5; D8 T-AGG-2.
- **Exact wording.** "An aggregate whose absolute value exceeds 999,999,999,999,999,999.99 returns 422 with code `aggregate_out_of_range`."
- **Before.** Task 6 (accounts: first balance aggregate). **Status:** Accepted by the owner on 2026-12-14 ("accept all recommendations").

### DR-05 Empty PATCH response

- **Recommendation.** 200 with the current representation; nothing written; `updated_at` unchanged.
- **Trade-off.** Matches ADR-0033 r2 and treats `{}` as a valid no-op; the alternative 422 would reject a harmless request and differ from a same-value body.
- **Affects.** D5 G-11; ADR-0033 r2 item 2; D8 T-API-8.
- **Exact wording.** "`PATCH` with an empty object returns 200 with the resource as stored and writes nothing."
- **Before.** Task 6 (accounts: first partial update). **Status:** Accepted by the owner on 2026-12-14 ("accept all recommendations").

### DR-06 Client address for `reset_complete_ip` (D3 F-08, ADR-0023 item 13)

- **Recommendation.** `core.http` applies Uvicorn's `ProxyHeadersMiddleware` with `PFMS_TRUSTED_PROXIES` = proxy addresses (Uvicorn's own handling off); `request.client.host`; IPv4-mapped → IPv4; IPv4 dotted; IPv6 as its /64 in compressed form; unparsable → `unknown`.
- **Trade-off.** /64 grouping stops one subscriber rotating addresses but groups the members of one /64; the `unknown` bucket is shared, which only happens in tests or misconfiguration.
- **Affects.** D6 §3.6; D7 §2, §7; D8 T-IP-1.
- **Exact wording.** D6 §3.6 "Client address" steps 1 to 4.
- **Before.** Task 9 (rate limits, password reset, user deletion). **Status:** Accepted by the owner on 2026-12-14 ("accept all recommendations").

### DR-07 Rate-limit values for reset completion (ADR-0023 item 4)

- **Recommendation.** `reset_complete`: 5 failed completions per account per 15 minutes. `reset_complete_ip`: 20 per address per 15 minutes. Sign-in 5/15 min and reset request 3/hour (SRS examples). All configurable.
- **Trade-off.** 20 per address leaves room for several users behind one NAT while still limiting token guessing (tokens have 256 bits, so guessing is infeasible anyway; the limit mainly stops abuse).
- **Affects.** D6 §2.2; D7 §9.2 overlap period (longest window 1 hour); D8 T-S2.
- **Exact wording.** The four default rows of D6 §2.2.
- **Before.** Task 9 (rate limits, password reset, user deletion). **Status:** Accepted by the owner on 2026-12-14 ("accept all recommendations").

### DR-08 Budget-copy concurrency (FR-BUD-06; ADR-0024 Consequences; D3 F-10)

- **Recommendation.** D6 §4.5: user `FOR KEY SHARE`; plain read of source budgets; each distinct category `FOR KEY SHARE` (requester or system), one statement each, ascending `id`; `INSERT … ON CONFLICT DO NOTHING` per budget; 0-row category → skipped. Record it as a new ADR if approved (D9 §3).
- **Trade-off.** Follows the ADR-0024 order and never locks existing budgets; a copy racing a deletion of the same category may skip that category, which matches "skip" semantics. Alternative (lock target budgets) adds locks with no benefit.
- **Affects.** ADR-0024 (complement); D3 F-10; D5 E-39; D6 §4.5; D8 T-BUD-COPY-1 to 3.
- **Exact wording.** D6 §4.5 steps 1 to 4.
- **Before.** FR-BUD-06 task only (Should); not needed if FR-BUD-06 is not delivered (DR-44). **Status:** Accepted by the owner on 2026-12-15; recorded as ADR-0035.

### DR-09 Transfer legs in the API (D2 Q-02)

- **Recommendation.** Not exposed; a transfer is one resource with `from_account_id`, `to_account_id`, `amount`, `currency`, `date`, `description`.
- **Trade-off.** Keeps `ledger` internal (ADR-0015) and the contract small; a later version can add legs without breaking clients.
- **Affects.** D2 Q-02; D5 §6.4.
- **Exact wording.** "Transfer responses never include leg IDs or leg rows."
- **Before.** Task 12 (transfers). **Status:** Accepted by the owner on 2026-12-14 ("accept all recommendations").

### DR-10 System or foreign category named in a rename or delete (ADR-0026 item 5, OD-6)

- **Recommendation.** 404 `category_not_found`, as the requester-scoped lock of ADR-0024 item 5 returns 0 rows.
- **Trade-off.** No extra query and consistent with ADR-0024 ("0 rows gives 404"); against: a client sees 404 for a category it can read. A 403 would need a second read and a reading of ADR-0024 the owner has not made.
- **Affects.** D5 §4.2, E-32, E-33; AC-07 ("the system refuses"); D8 T-CAT-13.
- **Exact wording.** "Renaming or deleting a system category, or naming another user's category, returns 404 `category_not_found`."
- **Before.** Task 10 (categories). **Status:** Accepted by the owner on 2026-12-14 ("accept all recommendations").

### DR-11 `updated_at` value source (ADR-0033 item 7)

- **Recommendation.** PostgreSQL `now()` set explicitly in the Core `UPDATE`; same source as the `created_at` default.
- **Trade-off.** Consistent source without clock plumbing, but not monotonic per row: `now()` is the writing transaction's start time, so a transaction that started earlier and waited for the row lock can commit an earlier `updated_at` than the previous writer (D6 §4.3 item 4). `updated_at` is informational and is not used for ordering or concurrency detection. Tests must not assume distinct or monotonic timestamps: they check that every partial-update `UPDATE` sets `updated_at` to the database transaction timestamp (`now()`), and that an empty PATCH issues no `UPDATE` and leaves the value unchanged. Using the injected clock would make `updated_at` and `created_at` come from different sources.
- **Affects.** D6 §4.3; ADR-0033 item 7.
- **Exact wording.** "`updated_at` is set to PostgreSQL `now()`, the start timestamp of the current database transaction, in every `UPDATE` of a partial update. An empty PATCH issues no `UPDATE` and leaves `updated_at` unchanged."
- **Before.** Task 6 (accounts: first partial update). **Status:** Accepted by the owner on 2026-12-14 ("accept all recommendations").

### DR-12 Bounded lists in reports and dashboard (NFR-PERF-03 vs FR-REP-02, 04, 06)

- **Recommendation.** D5 §5 "Bounded lists": balances and spending-by-category paginate their rows and compute totals over all rows; the dashboard balances section gives per-currency totals over all accounts plus at most 100 account rows with `total`, so AC-09 can see both sides of a transfer; the dashboard budget section lists at most 100 budgets with `total`.
- **Trade-off.** Meets "no unbounded list" literally; a client needing every row pages. Real users rarely exceed 100.
- **Affects.** D5 E-41, E-43, E-44; AC-09 tests.
- **Exact wording.** D5 §5 row "Bounded lists" and §6.7 notes.
- **Before.** Task 14 (reports and dashboard). **Status:** Accepted by the owner on 2026-12-14 ("accept all recommendations").

### DR-13 Health endpoints (NFR-REL-06, OD-9)

- **Recommendation.** `/health/live` (no I/O) and `/health/ready` (`SELECT 1`, 503 on failure), outside `/api/v1`.
- **Trade-off.** Separates restart from routing as OD-9 asks; two paths instead of one.
- **Affects.** D2 §7.2 (R-D2-06); D5 E-45, E-46; D6 §10; D7 §2, §5; T-CFG-2.
- **Exact wording.** D6 §10 table.
- **Before.** Task 2 (app skeleton). **Status:** Accepted by the owner on 2026-12-14 (recommended option).

### DR-14 D5 error-code catalogue and status mapping

- **Recommendation.** Approve D5 §3 and §4 as the error contract, including the register placeholders D5-RC01-1 (422 `account_archived`), D5-RC01-2 (422 `currency_mismatch`), D5-RC01-3 (404 `account_not_found`), D5-RC02-1 to 3, and: `current_password_incorrect` 422, `reset_token_invalid` 422, `category_in_use` 409, `replacement_is_same_category` 422.
- **Trade-off.** 422 for business-rule failures follows AC-06 and AC-07; 409 for state conflicts follows AC-01 and AC-08.
- **Affects.** D5; register §3.4, §4.4 (placeholders answered); every AC test.
- **Exact wording.** D5 §4 tables.
- **Before.** Task 4. **Status:** Accepted by the owner on 2026-12-14 (recommended option).

### DR-19 ISO data sources and reserved country codes (FR-CUR-02, ADR-0029 Q-6)

- **Recommendation.** Vendored data files: ISO 4217 code → minor units; the 249 officially assigned ISO 3166-1 alpha-2 codes; each with source and date. `UK`, `EU`, `XK` and other reserved or user-assigned codes are not assigned and get the fallback.
- **Trade-off.** No runtime dependency or network; files need a manual refresh when ISO changes (rare). A library (`pycountry`) would add a dependency and lacks ISO 4217 minor units.
- **Affects.** D6 §8.1, §8.2; RC-02-AC3; AC-15; T-RC02-AC3, T-CFG-1.
- **Exact wording.** D6 §8.1 first bullet and §8.2 first two bullets.
- **Before.** Task 3 (`core.config`, `core.currency`). **Status:** Accepted by the owner on 2026-12-14 (recommended option).

### DR-20 Mapping keys validated at startup (ADR-0029 follow-up)

- **Recommendation.** A country-to-currency mapping key that is not an assigned alpha-2 code stops startup.
- **Trade-off.** Catches typos (`UK` for `GB`) that would otherwise silently never match; same fail-fast style as RC-02-AC5.
- **Affects.** D6 §2.2, §2.3, §8.2; T-CFG-1.
- **Exact wording.** "The application refuses to start if a mapping key, upper-cased, is not an officially assigned ISO 3166-1 alpha-2 code."
- **Before.** Task 3. **Status:** Accepted by the owner on 2026-12-14 (recommended option).

### DR-32 Reset email content (FR-AUTH-09, SEC-AUTH-07)

- **Recommendation.** Plain text with the token and, if `PFMS_PASSWORD_RESET_URL` is set, `{url}#token={token}` (fragment).
- **Trade-off.** A fragment never reaches servers or proxy logs (NFR-OBS-02); clients must read the fragment. A query-string link would leak into access logs.
- **Affects.** D6 §2.2, §3.7; AC-13.
- **Exact wording.** D6 §3.7.
- **Before.** Task 9 (rate limits, password reset, user deletion). **Status:** Accepted by the owner on 2026-12-14 ("accept all recommendations").

### DR-35 Argon2id parameters (SEC-AUTH-01)

- **Recommendation.** m = 19,456 KiB, t = 2, p = 1 (OWASP Password Storage Cheat Sheet minimum), configurable upwards, benchmarked in Phase 3.
- **Trade-off.** Bounded memory (about 760 MiB worst case at 40 threads, inside 2 GB); stronger settings (46 MiB) would risk memory under concurrent sign-ins.
- **Affects.** D6 §2.2, §3.2.
- **Exact wording.** D6 §3.2 "Hashing" row.
- **Before.** Task 7 (registration: password policy and hashing). **Status:** Accepted by the owner on 2026-12-14 ("accept all recommendations").

### DR-45 Approve the Phase 2 completion documents

- **Recommendation.** Review and approve, each separately or together: D3 v0.8 r1, ADR-0033 r2, D5, D6, D7, D8, D9 (`docs/adr/README.md`), D10, this register.
- **Trade-off.** —
- **Affects.** Definition of Architecture Complete (handoff §F).
- **Before.** Task 1. **Status:** Accepted by the owner on 2026-12-14 (the deliverables listed in the recommendation are Approved).

### DR-46 Baseline the documents in git (owner-run)

- **Recommendation.** Copy the mirror files listed in handoff §H to the laptop repository and commit them on a documentation branch through the Git thread, then merge to `main` when the owner decides. Today the laptop lacks: register v1.1 committed, ADR-0023 to ADR-0033, D2 v0.7, D3 v0.8 and D5 to D10.
- **Trade-off.** —
- **Affects.** All documents; NFR-MNT-05.
- **Before.** Task 1. **Status:** Completed by the owner on 2026-12-14: commit f6458dd388df0bfb82d91f35941b70c3cd9ad5a8 on branch `docs/phase2-baseline` (parent 437c05d), pushed to GitHub; all 67 manifest files verified by SHA-256 against the remote, exactly 27 paths changed; independent audit verdict B. Merging to `main` remains at the owner's discretion.

### DR-47 D2 §12.1 reconciliation items (R-D2-04 to 10, 14)

- **Recommendation.** No D2 v0.8 before coding: the accepted ADRs bind (Q-4), and D5 to D7 now carry R-D2-04 (D6 §2.3), R-D2-05 (D5 E-02), R-D2-06 (D6 §10), R-D2-14 (D5 §2.1). R-D2-07 to 10 are wording only. Apply all of them in one D2 v0.8 after Phase 3 starts, or leave D2 as is.
- **Trade-off.** Avoids churn now; a reader of D2 alone sees older wording, mitigated by D2 §12.1 itself.
- **Affects.** D2 v0.7 §12.1.
- **Exact wording.** "D2 v0.7 stays as is until Phase 3; §12.1 items are carried by ADR-0024, ADR-0025, ADR-0029 and D5 to D7."
- **Before.** Task 1 (confirmation only). **Status:** Accepted by the owner on 2026-12-14 (recommended option: D2 v0.7 stays as is until Phase 3).

### DR-50 `role` and `status` sent at registration: SRS AC-01 versus ADR-0006 (contradiction found by the final audit)

- **Finding.** SRS AC-01: "Given a registration request that also sends `role: "admin"` or `status: "inactive"`, then **the created user** has role `user` and status `active`", so the request must succeed. ADR-0006 (accepted) and D2 §4.2: request schemas "reject unknown fields", so the same request returns 422 and creates no user. SEC-AUTHZ-04 allows either ("ignored or rejected"). AC-01 is part of the v1.0 Definition of Done (SRS §9.2 item 2). Neither document may be edited.
- **Recommendation.** A complementary ADR (G-1) that adds one narrow exception to ADR-0006: on registration and profile update only, the two field names `role` and `status` are removed from the body before validation and never applied; every other unknown field is still rejected. They are not declared in the schemas, so the OpenAPI criterion of AC-14 still holds.
- **Trade-off.** Satisfies AC-01 literally and keeps ADR-0006 valid everywhere else; against: two field names are silently dropped, which a client could misread. The alternative, reading AC-01 as satisfied by a 422, changes the meaning of an approved acceptance criterion and would need a requirements-change register entry.
- **Affects.** ADR-0006 (complement); D5 G-9, E-01, E-09; D8 AC-01, AC-14, T-API-4 (excludes these two names on E-01 and E-09).
- **Exact wording.** "On `POST /auth/register` and `PATCH /users/me`, the members `role` and `status`, if present, are discarded before schema validation and never applied. Any other unknown member is rejected with 422."
- **Before.** Task 7 (registration). **Status:** Accepted by the owner on 2026-12-14; recorded as ADR-0034 (Accepted).

---

## 3. CAN BE DEFINED DURING IMPLEMENTATION

| ID | Item | Default proposed | Where |
|---|---|---|---|
| DR-18 | Breached-password list source (PWD-08 "confirmed when the list is added") | SecLists, MIT, filtered 15–128 code points | D6 §3.2 |
| DR-21 | Whitespace trimming of `name` and `full_name` | Trim, reject empty | D5 G-13 |
| DR-22 | Percentage representation and rounding | String, half-up, 2 decimals; status from exact values | D5 §6.6 |
| DR-23 | Default country-to-currency mapping content | EG, US, GB, SA, AE; euro-area countries added by deployment config | D6 §2.2 |
| DR-24 | System category IDs (D3 F-03) | Fixed literal UUIDs in the seed migration | D6 §4.7 |
| DR-25 | Monthly-trend window | Last N months including the current month in the user's time zone | D5 E-42 |
| DR-26 | Stale status lines of approved documents (SRS v0.3, D1 v0.2, D4 v0.1, D4 v0.2) | Leave unchanged, as AM-10 did for scope v0.7 and the decision report; the handoff inventory records the approvals | Handoff §A |
| DR-27 | Scope v0.5: laptop and mirror copies differ (found earlier) | Compare and reconcile during DR-46; the mirror is not authoritative for that file | DR-46 |
| DR-28 | Statement or lock timeouts | None in v1.0 except the readiness check | D6 §10 |
| DR-29 | Performance tool | Locust (proposal §4 candidate) | D8 §2 |
| DR-30 | Production CORS origins | Empty until a client exists | D6 §2.2 |
| DR-31 | JWT issuer and audience values; email sender address | `pfms`, `pfms-api`; deployment value | D6 §2.2 |
| DR-33 | Pool sizes | 5 + 5 per container | D6 §2.2, D7 §7 |
| DR-34 | Constraint naming convention | D6 §4.4 | D6 §4.4 |
| DR-36 | Logging library | Standard `logging` with a JSON formatter (no new dependency); `structlog` acceptable | D6 §7 |
| DR-37 | Rate-limit grace and sweep batch | 60 s, 100 rows | D6 §2.2 |
| DR-38 | mypy strictness | `--strict` | D7 §6 |
| DR-40 | Request body limit | 64 KiB | D6 §6 |
| DR-44 | Delivery of Should requirements in v1.0 (FR-AUTH-12, FR-BUD-06, FR-REP-06) | Plan all three; FR-BUD-06 last | Handoff §G |

---

## 4. DEFERRED BEYOND V1.0

| ID | Item | Source |
|---|---|---|
| DR-15 | Automatic dependency-rule enforcement (import-linter) | D2 Q-01 (suggested default: not in v1.0) |
| DR-16 | ETag / `If-Match` optimistic concurrency | OD-2, ADR-0024 item 8, ADR-0027 |
| DR-17 | Account activity list including transfers | FR-TRF-06 ("may"), D2 assumption 4 |
| DR-39 | Server-side retry after deadlock | ADR-0024 item 13 (only if DR-03 proves insufficient) |
| DR-41 | Image vulnerability scanning beyond `pip-audit` | D7 §6 |
| DR-42 | Metrics, tracing, alerting | D7 §7 (not in SRS) |
| DR-43 | Backup and restore objectives | D7 §7 (not in SRS) |
| DR-48 | Durable email outbox | ADR-0011 rule 6 |
| DR-49 | Administrator role, Could features (F8, F9, F10, FR-CAT-06) | SRS §8.2 |

---

## 5. ALREADY RESOLVED (for completeness)

| Item | Resolved by |
|---|---|
| D2 Q-03 reset-completion subject | DQ-09, ADR-0023 |
| D3 F-01, F-02, F-05, F-06, F-07, F-09 | Register RC-02, ADR-0029, D2 v0.7, ADR-0023, D3 v0.5/v0.7 |
| D3 audit B-1 to B-7 | Owner approval of the audit (B-5 continues as DR-01) |
| Governance G-1 to G-5, AM-1 to AM-13 | Governance report v0.4 |
| ADR-0024 to 0032 Q-1 to Q-7 | Owner decisions, ADRs accepted |
| R-D4-2 (user lock drawn in the service) | AM-4: no D4 v0.3; ADR-0024 binds |
| Historical headers of scope v0.7 and the decision report (R-HDR-3, 4) | AM-10: leave unchanged |
| D2 v0.6 and D3 v0.7 status headers (X-14) | Superseded by D2 v0.7 and D3 v0.8 |
| Dashboard snapshot isolation | D2 assumption 8: `READ COMMITTED`, not adopted |
| N-13 changed-columns rule | OD-8, ADR-0027 (with DR-01) |
| T-LOCK-8 placement | AM-12 → D8 §6.4 |
| Test IDs for MD-4, N-3, N-10 | Q-7 → D8 §6.5 (T-RST-REQ-1, 2, T-RST-TASK-1, 2; Proposed with D8) |
| Budget-edit concurrency | Q-1, ADR-0024 item 10 |
| Reserved D3 numbering for DP ADRs | ADR-0030 to 0032 |

---

## 6. Revision history

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-13 | First version. Proposed. |
| 0.1 r1 | 2026-12-13 | Correction pass: DR-11 trade-off no longer claims `now()` is monotonic per row; DR-01 and DR-50 status lines state that owner approval is required. No decision changed. Proposed. |
| 0.1 r2 | 2026-12-13 | Final consistency correction: DR-11 tests no longer assume distinct or monotonic timestamps; exact wording names the transaction timestamp and the empty-PATCH rule. Mechanism unchanged. Proposed. |
| 0.1 r3 | 2026-12-13 | DR-01 now cites ADR-0033 r2 (title, recommendation, exact wording); recommendation states that an empty PATCH leaves `updated_at` unchanged; trade-off says a same-value PATCH writes `updated_at` and no longer implies it advances. Status unchanged. Proposed. |
| 0.1 r4 | 2026-12-13 | DR-05 (trade-off, Affects) and DR-45 (approval list) now cite ADR-0033 r2. No decision or status changed. Proposed. |
| 0.1 r5 | 2026-12-14 | Owner decisions of 2026-12-14 recorded: DR-45 approved; DR-01 accepted (ADR-0033 r2 Accepted); DR-50 accepted (ADR-0034 created, Accepted); DR-03, DR-13, DR-14, DR-19, DR-20 accepted as recommended. Register Approved. No other item changed. |
| 0.1 r6 | 2026-12-14 | Owner decisions of 2026-12-14 recorded: DR-46 completed (Phase 2 baseline commit f6458dd on `docs/phase2-baseline`); DR-47 accepted as recommended. No other item changed. |
| 0.1 r7 | 2026-12-15 | Owner decisions recorded: DR-02, 04, 05, 06, 07, 09, 10, 11, 12, 32, 35 accepted as recommended on 2026-12-14; DR-08 accepted on 2026-12-15 (ADR-0035). No other item changed. |
