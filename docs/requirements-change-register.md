# Personal Finance Management System: Requirements Change Register

| Field | Value |
|---|---|
| Document | Register of approved requirements changes that apply alongside the SRS |
| Version | 1.1 |
| Status | **Approved.** The owner approved version 1.1 on 2026-12-13, after independent review, as the final requirements-change register baseline (A-12). Version 1.1 adds the owner decisions of 2026-12-13 that followed the independent review of v1.0: five new acceptance criteria, two priorities and one clarification (section 2.2). Version 1.0 is kept unchanged (section 6). |
| Date | 2026-12-13 |
| Baseline | SRS v0.3 (`docs/requirements.md`), **unchanged**; D4 scope v0.7, section 4 (approved); D4 v0.2 (approved); D4 follow-up governance report v0.4 (approved) |
| Author | Eyad Mohamed Hosni (owner), drafted with Claude |

---

## 1. Purpose and rules

**SRS v0.3 is not changed.** This register records approved changes to the requirements as separate, versioned entries. D5 and later deliverables treat it as an approved requirements source **alongside** SRS v0.3 (owner decision G-3).

The following rules were approved by the owner under AM-5 on 2026-12-13.

1. **Entry identifiers.** `RC-nn` identifies an entry:
   - **RC-01** records change request **CR-1**;
   - **RC-02** records change request **CR-2**.

   Each entry is divided into numbered changes, `RC-nn.m`.
2. **Acceptance criteria.**
   - Each acceptance criterion has its own ID, `RC-nn-ACk`.
   - Each criterion belongs to exactly one change.
   - Every change has at least one criterion.
3. **New requirement IDs.** **FR-AUTH-12** and **FR-CUR-05** are **reserved and defined in this register**.
   - Their full text is in RC-02.2 and RC-02.3.
   - Neither ID appears in SRS v0.3 (checked: the SRS ends at FR-AUTH-11 and FR-CUR-04).
   - Following SRS §1.5 ("IDs are never reused"), the SRS will never use these IDs for anything else.
4. **Precedence.**
   - Each entry adds to or clarifies **only** the SRS items it names in its "SRS items affected" table.
   - Where an entry and a named SRS item differ, the entry applies to that item.
   - Every other SRS requirement applies unchanged, including items the entry lists as related but unchanged.
5. **New entries.** A new RC entry, or a change to an existing one, needs the owner's approval and a new register version. Earlier versions of this file shall be preserved in Git history and recorded in the revision history. Until an earlier version has been committed, its unchanged copy must be retained separately.
6. **Wording source.**
   - Change texts and the acceptance criteria RC-01-AC1 to AC7 and RC-02-AC1 to AC5 come from D4 scope v0.7 §4, unchanged in meaning.
   - RC-01-AC8 and RC-02-AC6 to AC9 were added by owner decision A-8 and are worded exactly as approved.
   - The register adds no other criterion or requirement.
7. **Planned test references.** `T-RCnn-ACk` names the planned D8 functional acceptance test for criterion `RC-nn-ACk`. D8 may rename it, and this register is then updated. A D4 concurrency test listed next to a criterion is an additional variant. It **never replaces** the functional acceptance test.

---

## 2. Approval records

### 2.1 Existing approved decisions (recorded in v1.0)

| # | Date | Approver | What was approved | Source |
|---|---|---|---|---|
| A-1 | 2026-12-13 | Owner | **Underlying decisions:** MD-2 (archived accounts, corrected in scope v0.4); R-2 (CR-1 extended to FR-ACC-05); Q-3 (raise a change request for the same-currency restriction; archived history may be deleted) | Scope v0.7 §1, §2.4, §6 |
| A-2 | 2026-12-13 | Owner | **Underlying decisions:** MD-5 (registration currency); Q-1 (fallback, initially EGP); Q-2 (suggestion endpoint: yes); Q-4 (raise a change request for MD-5); R-1 (every mapping entry validated, startup refused); R-3 (missing, malformed or unmapped country gives the fallback; an unsupported explicit currency gives 422) | Scope v0.7 §1, §2.7, §6 |
| A-3 | 2026-12-13 | Owner | **D4 scope v0.7 formally approved after independent review**, including the CR-1 and CR-2 texts and acceptance criteria in §4 | Scope v0.7; project record of the approval |
| A-4 | 2026-12-13 | Owner | **G-3, option (b), with clarification:** SRS v0.3 remains unchanged; a separate, versioned register records CR-1 and CR-2 with their approval, exact scope, source decisions and traceability; D5 treats it as an approved requirements source alongside SRS v0.3 | Governance report v0.4 §3 |
| A-5 | 2026-12-13 | Owner | **AM-5:** register path, entry IDs RC-01 = CR-1 and RC-02 = CR-2, FR-AUTH-12 and FR-CUR-05 reserved and defined here, precedence limited to the SRS items named, new entries need owner approval, "subject to explicit acceptance criteria and traceability" | Governance report v0.4 §10 |
| A-6 | 2026-12-13 | Owner | **AM-6:** currency resolution in `core.currency`; the public suggestion endpoint in the `auth` router, without a database session | Governance report v0.4 §10 |
| A-7 | 2026-12-13 | Owner | Governance report v0.4 approved; instruction to create this register as version 1.0 | Owner instruction for step 2 |

### 2.2 New owner decisions (v1.1)

These were made by the owner on 2026-12-13, after the independent review of v1.0. They are new decisions, not restatements of earlier ones.

| # | Date | Approver | Decision | Applied in |
|---|---|---|---|---|
| A-8 | 2026-12-13 | Owner | **Five acceptance criteria added**, worded as approved: RC-01-AC8, RC-02-AC6, RC-02-AC7, RC-02-AC8 and RC-02-AC9. Existing criteria are preserved without change of meaning. | §3.3, §4.3 |
| A-9 | 2026-12-13 | Owner | **Priorities:** FR-AUTH-12 **Should**; FR-CUR-05 **Must**. | §4.2 |
| A-10 | 2026-12-13 | Owner | **Clarification of RC-02-AC4:** "every case above" refers to the country cases in RC-02-AC2 and RC-02-AC3. The suggestion endpoint accepts a country code, not an explicit currency, so RC-02-AC1 is not applicable to its comparison. | §4.3 |
| A-11 | 2026-12-13 | Owner | Independent review of v1.0 completed. Instruction to create version 1.1 with A-8 to A-10, planned D8 test references for every new criterion, and updated traceability. | This version |
| A-12 | 2026-12-13 | Owner | **Version 1.1 approved** as the final requirements-change register baseline, after its independent review passed. | This version |

**Approval of this register version.** The owner approved version 1.1 on 2026-12-13 (A-12).

---

## 3. RC-01: archived accounts and moving transactions (CR-1)

| Field | Value |
|---|---|
| Change request | CR-1 (D4 scope v0.7 §4) |
| Approval | A-1, A-3, A-4, A-5 |
| Source decisions | MD-2 (as corrected in scope v0.4), R-2, Q-3; reflected in D4 v0.2 and OD-1 (re-check under lock, owner clarification) |
| Reason (from scope v0.7 §4) | FR-ACC-05 covers only *new* transactions and transfers and says nothing about editing or deleting existing ones. FR-ACC-08 allows changing a transaction's account without any condition. Without a same-currency rule, an edit could silently change the transaction's currency, which amounts to a conversion without FX, excluded by D-01. |

### 3.1 SRS items affected (precedence applies only to these)

| SRS item | Current text (SRS v0.3, unchanged) | Kind of change | Change |
|---|---|---|---|
| **FR-ACC-05** (Must) | "An archived account shall keep its history and appear in reports, but shall reject new transactions and new transfers in or out. It can be unarchived." | Addition | RC-01.1 |
| **FR-ACC-08** (Must) | "Creating, editing (including changing amount, type or account) or deleting a transaction or transfer shall be reflected in every affected account balance in the same database transaction." | Addition | RC-01.2 |

**Related but unchanged:** FR-TXN-04 (view, update, delete transactions); FR-TRF-05 (transfer edit and delete atomic); FR-ACC-06 (account deletion); FR-ACC-07 (account currency immutable). They still apply exactly as written in SRS v0.3.

### 3.2 Changes

**RC-01.1, addition to FR-ACC-05:**

> "Creating a transaction or transfer requires every account involved to be active. Editing a transaction requires the resulting transaction to reference an active account; a transaction may be moved out of an archived account into an active account, but cannot be edited while it remains in an archived account. Editing a transfer requires both of its accounts to be active. Deleting an existing transaction or transfer is allowed even when an account involved is archived."

**RC-01.2, addition to FR-ACC-08:**

> "A transaction may be moved to another account only if that account belongs to the user, is active, and has the same currency as the transaction. Changing a transaction's currency is not supported; the user deletes the transaction and creates a new one."

**Priority:** both additions take the priority of the SRS item they extend, Must.

### 3.3 Acceptance criteria

AC1 to AC7 are those of scope v0.7 §4 (CR-1), unchanged in meaning, one ID each. AC8 was added by owner decision A-8.

| ID | Criterion | Change |
|---|---|---|
| RC-01-AC1 | Creating a transaction in an archived account is rejected. | RC-01.1 |
| RC-01-AC2 | Editing a transaction that stays in an archived account is rejected. | RC-01.1 |
| RC-01-AC3 | Moving a transaction from an archived account to an active account of the same currency succeeds. | RC-01.1 |
| RC-01-AC4 | Editing a transfer with an archived account is rejected. | RC-01.1 |
| RC-01-AC5 | Deleting a transaction or transfer in an archived account succeeds, and the balances reflect it. | RC-01.1 |
| RC-01-AC6 | A move to an account in another currency is rejected. | RC-01.2 |
| RC-01-AC7 | A move to an archived account is rejected. | RC-01.2 |
| RC-01-AC8 | Moving a transaction to an account belonging to another user is rejected, and neither user's financial data is modified. | RC-01.2 |

**About AC1.** Scope v0.7 says "Creating in an archived account is rejected", without naming the kind of record. AC1 covers transactions. Transfers into or out of an archived account are already rejected by FR-ACC-05 as written, so that part needs no new criterion.

**About AC8 (checked against approved documents; no conflict).**
- **Rejection is the established 404.**
  - SEC-AUTHZ-02: "Requests for another user's resource shall return **404 Not Found**, not 403".
  - ADR-0006: a lookup is "by ID **and** owner", and finding nothing "raises `NotFound`, which maps to 404".
  - SRS AC-03: a request on another user's resource by ID "returns 404 and nothing changes".
  - D4 SD-14 step 8 selects the resulting account "by id and user". For another user's account it finds 0 rows, and step 9 returns "not found (code in D5)". That is the `NotFound` path, so the status is 404, and only the error `code` value is left to D5.
- **Neither user's data is modified.**
  - Before step 9, SD-14 has written nothing. Steps 1 to 8 are the user lock, a plain read of the entry and the optional category and account locks.
  - The helper rolls back on the error (ADR-0020 rule 4).
  - The account statement is scoped to the requester, so the other user's account row is not even locked. This is the requester-scoped principle of OD-6 and N-8.

**Error codes.** Scope v0.7 §4 adds: "Error codes are defined in D5." This is a D5 obligation (section 3.4), not a testable criterion.

### 3.4 Traceability

| Criterion | Change | D4 v0.2 diagrams (steps) | Planned ADR | D5 placeholders | Planned D8 test | D4 concurrency variants (additional, not a replacement) |
|---|---|---|---|---|---|---|
| RC-01-AC1 | RC-01.1 | SD-13 steps 15–18 (account `FOR SHARE`, must be active); SD-17a steps 1–8 (archive commits first, so the waiting write fails) | ADR-0024 | D5-RC01-1 | T-RC01-AC1 | — |
| RC-01-AC2 | RC-01.1 | SD-14 steps 8–9 (resulting account locked) and 14–17 (validation on the locked state) | ADR-0024 | D5-RC01-1 | T-RC01-AC2 | T-EDIT-1 |
| RC-01-AC3 | RC-01.1 | SD-14 steps 8–9 and 14–17 | ADR-0024 | — (success) | T-RC01-AC3 | T-EDIT-8 |
| RC-01-AC4 | RC-01.1 | SD-16 steps 5–7 (both accounts `FOR SHARE`, both active) | ADR-0024 | D5-RC01-1 | T-RC01-AC4 | T-TRF-E3 |
| RC-01-AC5 | RC-01.1 | SD-14 steps 22–27 (delete always allowed, no account lock); SD-16 steps 18–23 (delete always allowed, legs cascade) | ADR-0024 | — (success) | T-RC01-AC5 | — |
| RC-01-AC6 | RC-01.2 | SD-14 steps 14–17 (currency-mismatch error) | ADR-0024 | D5-RC01-2 | T-RC01-AC6 | — |
| RC-01-AC7 | RC-01.2 | SD-14 steps 14–17 (resulting account archived) | ADR-0024 | D5-RC01-1 | T-RC01-AC7 | T-EDIT-1 |
| RC-01-AC8 | RC-01.2 | SD-14 steps 8–9 (resulting account selected by id **and user**; 0 rows gives not found before any write) | ADR-0024 (requester-scoped account lock); accepted ADR-0006 (404 for another user's resource) | D5-RC01-3 | T-RC01-AC8 | — |

**D5 placeholders for RC-01:**
- **D5-RC01-1:** the archived-account error code and status.
- **D5-RC01-2:** the currency-mismatch error code and status.
- **D5-RC01-3 (new in v1.1):** the error `code` value for a destination account that is not found. The status is 404 (SEC-AUTHZ-02, ADR-0006). The response must be identical for an account that does not exist and one that belongs to another user.

**Planned D8 test T-RC01-AC8:**
1. Set up users A and B, each with an account in the same currency, and A with a transaction.
2. A moves the transaction to B's account.
3. Expect 404, with the same body as for a nonexistent account ID.
4. Check through a separate connection that A's transaction, both users' accounts, entries and computed balances are unchanged.

ADR-0024 is the approved number for "Global lock order, lock modes and edit concurrency" (governance report v0.4 §9). It has not been created yet. ADR-0006 is accepted. The planned ADR-0029 covers registration currency, so it does not apply to RC-01.

---

## 4. RC-02: registration currency, fallback and suggestion endpoint (CR-2)

| Field | Value |
|---|---|
| Change request | CR-2 (D4 scope v0.7 §4) |
| Approval | A-2, A-3, A-4, A-5, A-6 |
| Source decisions | MD-5, Q-1, Q-2, Q-4, R-1, R-3; D3 DQ-03 (configurable country-to-currency mapping, user may override, allow-list applies, no conversion); OD-9 N-11 (startup validation) |
| Reason (from scope v0.7 §4) | Registration gains two optional inputs, the system gains a configurable fallback currency, and there is a new public endpoint. None of these is in the SRS. |

### 4.1 SRS items affected (precedence applies only to these)

| SRS item | Current text (SRS v0.3, unchanged) | Kind of change | Change |
|---|---|---|---|
| **FR-AUTH-01** (Must) | "The system shall let a visitor register with email, password and full name. Email must be unique (case-insensitive). Every new user is created with role `user` and status `active`, regardless of anything in the request (see NFR-MNT-06)." | Addition | RC-02.1 |
| **FR-AUTH-12** (new, defined here) | — | New requirement | RC-02.2 |
| **FR-CUR-05** (new, defined here) | — | New requirement | RC-02.3 |

**Related but unchanged:**
- FR-CUR-01 (allow-list), FR-CUR-02 (startup refusal for the allow-list itself), FR-CUR-03 (central validation) and FR-CUR-04 (case handling).
- FR-AUTH-02 (password policy) and FR-AUTH-06 (profile, including changing the default currency).
- The FR-AUTH-01 rules on email uniqueness, role and status still apply as written.

### 4.2 Changes

**RC-02.1, addition to FR-AUTH-01:**

> "The visitor may also provide a country (ISO 3166-1 alpha-2) and a default currency. If a default currency is provided, it must be a supported currency, otherwise registration is rejected. If none is provided, the currency mapped to the country is used; if the country is missing, malformed or has no mapping, the configured fallback currency is used. The country is not stored."

**RC-02.2, new requirement FR-AUTH-12:**

> "The system shall provide a public, read-only endpoint that returns the suggested default currency for a country code, using exactly the same resolution as registration, including the fallback for a missing, malformed or unmapped country."

**RC-02.3, new requirement FR-CUR-05:**

> "The country-to-currency mapping and the fallback currency (initially EGP) shall be configurable. The system shall refuse to start if the fallback currency, or any currency in the mapping, is not on the supported allow-list. Invalid mapping entries are never skipped or replaced."

**Priority:**
- RC-02.1 takes the priority of FR-AUTH-01, **Must**.
- **FR-AUTH-12: Should** (owner decision A-9). SRS §1.5: "important, planned for 1.0 if time allows".
- **FR-CUR-05: Must** (owner decision A-9).

### 4.3 Acceptance criteria

AC1 to AC5 are those of scope v0.7 §4 (CR-2), unchanged in meaning, one ID each. AC6 to AC9 were added by owner decision A-8.

| ID | Criterion | Change |
|---|---|---|
| RC-02-AC1 | An unsupported explicit currency returns 422. | RC-02.1 |
| RC-02-AC2 | A mapped country gives its currency. | RC-02.1 |
| RC-02-AC3 | A missing, malformed or unmapped country gives the fallback, with no error. | RC-02.1 |
| RC-02-AC4 | The suggestion endpoint returns the same value registration would choose, for every case in RC-02-AC2 and RC-02-AC3. | RC-02.2 |
| RC-02-AC5 | Startup fails when the fallback, or any mapping entry, is not on the allow-list. | RC-02.3 |
| RC-02-AC6 | The country supplied during registration is not persisted in the user's record or any other application data store. | RC-02.1 |
| RC-02-AC7 | When a supported default currency is explicitly provided during registration, the new user's default currency is set to that value, regardless of the country mapping or fallback. | RC-02.1 |
| RC-02-AC8 | When no fallback currency is explicitly configured, the system uses EGP as its fallback currency. | RC-02.3 |
| RC-02-AC9 | Changing the configured fallback currency to another supported currency changes the fallback used for subsequent registration and suggestion requests. | RC-02.3 |

**About AC4 (owner-approved clarification A-10).** "Every case above" refers to the country cases in RC-02-AC2 and RC-02-AC3. The suggestion endpoint accepts a country code, not an explicit currency, so RC-02-AC1 does not apply to its comparison. The AC4 wording is unchanged from v1.0.

**Checked against approved documents (no conflict found):**
- **AC6.** D3 §14.2: "No country column is stored". Scope v0.7 §2.7: "Only `default_currency` is stored". D4 SD-03 step 21. Registration writes only the user row (SD-03 steps 17–20).
- **AC7.** Scope v0.7 §2.7 resolution step 1: a `default_currency` that passes validation "is used"; D4 SD-03 steps 6–11.
- **AC8.** Scope v0.7: "configurable global fallback, initially EGP"; CR-2 FR-CUR-05: "the fallback currency (initially EGP) shall be configurable". AC8 reads "initially" as the value used when none is configured. **Interaction to note:** the allow-list is configurable (FR-CUR-01). If EGP were removed from it and no fallback were configured, startup would fail under AC5, as intended.
- **AC9.** Configuration comes from environment variables and is validated at startup (NFR-MNT-03, ADR-0011, D4 SD-02 steps 3–8). No approved document provides runtime reloading. **Reading for review:** "subsequent requests" means requests served after the changed configuration takes effect, which is the next application start. The new fallback must pass AC5. This reading introduces no reloading requirement. The criterion's wording is unchanged.

### 4.4 Traceability

| Criterion | Change | D4 v0.2 diagrams (steps) | Planned ADR | D5 placeholders | Planned D8 test |
|---|---|---|---|---|---|
| RC-02-AC1 | RC-02.1 | SD-03 steps 6–11 (one resolution function; explicit currency, 422 if unsupported, never falls back) | ADR-0029 | D5-RC02-1, D5-RC02-2 | T-RC02-AC1 |
| RC-02-AC2 | RC-02.1 | SD-03 steps 1–3 (country never rejected by the schema) and 6–11 (mapped currency) | ADR-0029 | D5-RC02-1 | T-RC02-AC2 |
| RC-02-AC3 | RC-02.1 | SD-03 steps 1–3 and 6–11 (fallback for a missing, malformed or unmapped country) | ADR-0029 | D5-RC02-1 | T-RC02-AC3 |
| RC-02-AC4 | RC-02.2 | SD-03 steps 23–27 (suggestion endpoint, same function, no Session) | ADR-0029; module placement per AM-6 (`core.currency`, `auth` router) | D5-RC02-3 | T-RC02-AC4 |
| RC-02-AC5 | RC-02.3 | SD-02 step 8 (fallback and every mapping entry validated) and step 14 (fail fast) | ADR-0029 | — (configuration, D6) | T-RC02-AC5 |
| RC-02-AC6 | RC-02.1 | SD-03 step 21 (country not stored); steps 17–20 (one insert, the user row) | ADR-0029 | D5-RC02-1 | T-RC02-AC6 |
| RC-02-AC7 | RC-02.1 | SD-03 steps 6–11 (explicit supported currency used) | ADR-0029 | D5-RC02-1 | T-RC02-AC7 |
| RC-02-AC8 | RC-02.3 | SD-02 steps 3–8 (Settings from the environment; fallback validated); SD-03 steps 6–11 (fallback used) | ADR-0029 | — (configuration, D6) | T-RC02-AC8 |
| RC-02-AC9 | RC-02.3 | SD-02 steps 3–8; SD-03 steps 6–11 and 23–27 | ADR-0029 | — (configuration, D6) | T-RC02-AC9 |

**D5 placeholders for RC-02** (unchanged from v1.0):
- **D5-RC02-1:** the registration request fields `country` and `default_currency`.
- **D5-RC02-2:** the 422 error code for an unsupported explicit currency.
- **D5-RC02-3:** the suggestion endpoint's path, request and response schema, and error behaviour.

**Planned D8 tests for the new criteria (functional acceptance tests):**
- **T-RC02-AC6:**
  1. Register with a country.
  2. Check that no column of any application table holds the supplied country value. The check scans the schema through `information_schema`, as the D3 §7.4 schema guard does.
  3. Check that the user row has no country attribute.
- **T-RC02-AC7:** register with a supported explicit currency that differs from the country's mapped currency and from the fallback. The stored default currency equals the explicit value.
- **T-RC02-AC8:** start the application with no fallback configured. Registration with an unmapped country, and the suggestion endpoint, both give EGP.
- **T-RC02-AC9:**
  1. Start with fallback X, then restart with a different supported fallback Y.
  2. Requests with an unmapped country, to both registration and the suggestion endpoint, give X before the restart and Y after it.

No D4 concurrency test applies to RC-02.

ADR-0029 is the approved number for "Registration currency resolution and startup validation" (governance report v0.4 §9). It has not been created yet.

---

## 5. Observations from v1.0 and how they were resolved

| # | Observation (v1.0) | Resolution (v1.1) |
|---|---|---|
| O-1 | "The country is not stored" had no acceptance criterion | RC-02-AC6 (A-8) |
| O-2 | No criterion for a supported explicit currency being used | RC-02-AC7 (A-8) |
| O-3 | No CR-1 criterion for the destination account belonging to the user | RC-01-AC8 (A-8) |
| O-4 | No priority for FR-AUTH-12 or FR-CUR-05 | FR-AUTH-12 Should, FR-CUR-05 Must (A-9) |
| O-5 | Reading of "every case above" in RC-02-AC4 | Confirmed (A-10) |
| O-6 | Fallback configurability and initial value not tested | RC-02-AC8 and RC-02-AC9 (A-8) |

**For review in v1.1** (readings, not changes):
- **AC9:** a configuration change takes effect at the next application start (§4.3).
- **FR-AUTH-12 is Should, but its criterion RC-02-AC4 stays in the register.** If the endpoint is not delivered in v1.0, AC4 and the suggestion half of AC9 do not apply. Registration and AC1 to AC3 are unaffected.

---

## 6. Revision history

| Version | Date | Change |
|---|---|---|
| 1.0 | 2026-12-13 | First version: RC-01 (CR-1) and RC-02 (CR-2) recorded from D4 scope v0.7 §4 with approval records, numbered changes, numbered acceptance criteria and traceability. FR-AUTH-12 and FR-CUR-05 reserved and defined. SRS v0.3 unchanged. |
| 1.1 | 2026-12-13 | Owner decisions A-8 to A-11 after the independent review of v1.0. **Added** RC-01-AC8, RC-02-AC6, RC-02-AC7, RC-02-AC8 and RC-02-AC9. **Priorities:** FR-AUTH-12 Should, FR-CUR-05 Must. **Clarification:** RC-02-AC4. **Traceability** tables rebuilt per criterion, with planned D8 tests T-RC01-AC1 to AC8 and T-RC02-AC1 to AC9; concurrency variants marked as additional. **New D5 placeholder:** D5-RC01-3. §2 split into existing and new decisions; §5 observations resolved. Existing criteria unchanged. v1.0 is kept as a separate copy, because it was never committed (`work/rcr/requirements-change-register-v1.0.md` in the project files). **Approved by the owner on 2026-12-13 as the final baseline (A-12).** |
