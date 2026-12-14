# Personal Finance Management System: Requirements Change Register

| Field | Value |
|---|---|
| Document | Register of approved requirements changes that apply alongside the SRS |
| Version | 1.0 |
| Status | **Draft for independent review.** Created on the owner's instruction of 2026-12-13 (governance report v0.4, step 2). The change requests it records were already approved by the owner; section 2 records those approvals. |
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
5. **New entries.** A new RC entry, or a change to an existing one, needs the owner's approval and a new register version. Earlier versions of this file are kept in the Git history and in the revision history (section 6).
6. **Wording source.** Change texts and acceptance criteria are taken from D4 scope v0.7 §4, unchanged in meaning. Where the approved text contains a statement with no acceptance criterion in scope v0.7, this register does not invent one. Section 5 lists those statements for the owner.

---

## 2. Approval records

| # | Date | Approver | What was approved | Source |
|---|---|---|---|---|
| A-1 | 2026-12-13 | Owner | **Underlying decisions:** MD-2 (archived accounts, corrected in scope v0.4); R-2 (CR-1 extended to FR-ACC-05); Q-3 (raise a change request for the same-currency restriction; archived history may be deleted) | Scope v0.7 §1, §2.4, §6 |
| A-2 | 2026-12-13 | Owner | **Underlying decisions:** MD-5 (registration currency); Q-1 (fallback, initially EGP); Q-2 (suggestion endpoint: yes); Q-4 (raise a change request for MD-5); R-1 (every mapping entry validated, startup refused); R-3 (missing, malformed or unmapped country gives the fallback; an unsupported explicit currency gives 422) | Scope v0.7 §1, §2.7, §6 |
| A-3 | 2026-12-13 | Owner | **D4 scope v0.7 formally approved after independent review**, including the CR-1 and CR-2 texts and acceptance criteria in §4 | Scope v0.7; project record of the approval |
| A-4 | 2026-12-13 | Owner | **G-3, option (b), with clarification:** SRS v0.3 remains unchanged; a separate, versioned register records CR-1 and CR-2 with their approval, exact scope, source decisions and traceability; D5 treats it as an approved requirements source alongside SRS v0.3 | Governance report v0.4 §3 |
| A-5 | 2026-12-13 | Owner | **AM-5:** register path, entry IDs RC-01 = CR-1 and RC-02 = CR-2, FR-AUTH-12 and FR-CUR-05 reserved and defined here, precedence limited to the SRS items named, new entries need owner approval, "subject to explicit acceptance criteria and traceability" | Governance report v0.4 §10 |
| A-6 | 2026-12-13 | Owner | **AM-6:** currency resolution in `core.currency`; the public suggestion endpoint in the `auth` router, without a database session | Governance report v0.4 §10 |
| A-7 | 2026-12-13 | Owner | Governance report v0.4 approved; instruction to create this register as version 1.0 | Owner instruction for step 2 |

**Approval of this register version.** This version awaits the owner's independent review. Once it is approved, add an A-8 row with the date.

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

The criteria are those of scope v0.7 §4 (CR-1), unchanged in meaning, one ID each.

| ID | Criterion | Change |
|---|---|---|
| RC-01-AC1 | Creating a transaction in an archived account is rejected. | RC-01.1 |
| RC-01-AC2 | Editing a transaction that stays in an archived account is rejected. | RC-01.1 |
| RC-01-AC3 | Moving a transaction from an archived account to an active account of the same currency succeeds. | RC-01.1 |
| RC-01-AC4 | Editing a transfer with an archived account is rejected. | RC-01.1 |
| RC-01-AC5 | Deleting a transaction or transfer in an archived account succeeds, and the balances reflect it. | RC-01.1 |
| RC-01-AC6 | A move to an account in another currency is rejected. | RC-01.2 |
| RC-01-AC7 | A move to an archived account is rejected. | RC-01.2 |

**About AC1.** Scope v0.7 says "Creating in an archived account is rejected", without naming the kind of record. AC1 covers transactions. Transfers into or out of an archived account are already rejected by FR-ACC-05 as written, so that part needs no new criterion.

**Error codes.** Scope v0.7 §4 adds: "Error codes are defined in D5." This is a D5 obligation (section 3.4), not a testable criterion.

### 3.4 Traceability

| Item | D4 v0.2 diagrams (steps) | Planned ADR | D5 placeholders | D8 tests |
|---|---|---|---|---|
| RC-01.1 / AC1 | SD-13 steps 15–18 (account `FOR SHARE`, must be active); SD-17a steps 1–8 (archive commits first, so the waiting write fails) | ADR-0024 (lock part of MD-2) | D5-RC01-1: archived-account error code and status | D8: one test per criterion (IDs assigned in D8). No D4 v0.2 test targets this criterion. |
| RC-01.1 / AC2, AC3 | SD-14 steps 8–9 (resulting account locked) and 14–17 (validation on the locked state) | ADR-0024 | D5-RC01-1 | D8 (as above); concurrency variants: T-EDIT-1 (concurrent move and archive gives 409), T-EDIT-8 (supplied `account_id` wins after its lock and validation) |
| RC-01.1 / AC4 | SD-16 steps 5–7 (both accounts `FOR SHARE`, both active) | ADR-0024 | D5-RC01-1 | D8 (as above); concurrency variant: T-TRF-E3 (transfer edit racing an archive) |
| RC-01.1 / AC5 | SD-14 steps 22–27 (delete always allowed, no account lock); SD-16 steps 18–23 (delete always allowed, legs cascade) | ADR-0024 | — | D8 (as above). No D4 v0.2 test targets this criterion. |
| RC-01.2 / AC6 | SD-14 steps 14–17 (currency-mismatch error) | ADR-0024 | D5-RC01-2: currency-mismatch error code and status | D8 (as above). No D4 v0.2 test targets this criterion. |
| RC-01.2 / AC7 | SD-14 steps 14–17 (resulting account archived) | ADR-0024 | D5-RC01-1 | D8 (as above); concurrency variant: T-EDIT-1 |

ADR-0024 is the approved number for "Global lock order, lock modes and edit concurrency" (governance report v0.4 §9). It has not been created yet. The planned ADR-0029 covers registration currency, so it does not apply to RC-01.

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
- RC-02.1 takes the priority of FR-AUTH-01, Must.
- No approved document states a priority for FR-AUTH-12 or FR-CUR-05 (section 5, item O-4).

### 4.3 Acceptance criteria

The criteria are those of scope v0.7 §4 (CR-2), unchanged in meaning, one ID each.

| ID | Criterion | Change |
|---|---|---|
| RC-02-AC1 | An unsupported explicit currency returns 422. | RC-02.1 |
| RC-02-AC2 | A mapped country gives its currency. | RC-02.1 |
| RC-02-AC3 | A missing, malformed or unmapped country gives the fallback, with no error. | RC-02.1 |
| RC-02-AC4 | The suggestion endpoint returns the same value registration would choose, for every case in RC-02-AC2 and RC-02-AC3. | RC-02.2 |
| RC-02-AC5 | Startup fails when the fallback, or any mapping entry, is not on the allow-list. | RC-02.3 |

**About AC4.** Scope v0.7 says "for every case above", which includes the explicit-currency case of AC1. The suggestion endpoint takes only a country (scope v0.7 §2.7: it "calls the same resolution function as registration (steps 2 and 3)"), so the comparable cases are those of AC2 and AC3. This is a reading of the approved text, not a change. Section 5, item O-5 asks the owner to confirm it.

### 4.4 Traceability

| Item | D4 v0.2 diagrams (steps) | Planned ADR | D5 placeholders | D8 tests |
|---|---|---|---|---|
| RC-02.1 / AC1 | SD-03 steps 6–11 (one resolution function; explicit currency, 422 if unsupported, never falls back) | ADR-0029 | D5-RC02-1: registration request fields `country` and `default_currency`; D5-RC02-2: 422 error code for an unsupported explicit currency | D8: one test per criterion (IDs assigned in D8) |
| RC-02.1 / AC2, AC3 | SD-03 steps 1–3 (country never rejected by the schema) and 6–11 (mapped, or fallback) | ADR-0029 | D5-RC02-1 | D8 (as above) |
| RC-02.1 (country not stored) | SD-03 step 21 | ADR-0029 | — | No criterion in scope v0.7 (section 5, O-1) |
| RC-02.2 / AC4 | SD-03 steps 23–27 (suggestion endpoint, same function, no Session) | ADR-0029; module placement per AM-6 (`core.currency`, `auth` router) | D5-RC02-3: suggestion endpoint path, request and response schema, error behaviour | D8 (as above) |
| RC-02.3 / AC5 | SD-02 step 8 (fallback and every mapping entry validated) | ADR-0029 | — (configuration, D6) | D8 (as above) |

ADR-0029 is the approved number for "Registration currency resolution and startup validation" (governance report v0.4 §9). It has not been created yet.

---

## 5. Observations for the owner (no requirement changed)

These are gaps in the approved texts. This register does not fill them.

| # | Observation | Affects |
|---|---|---|
| O-1 | RC-02.1 says "The country is not stored", but scope v0.7 gives no acceptance criterion for it. D4 SD-03 step 21 shows it. | RC-02.1 |
| O-2 | RC-02.1 implies that a supported explicit currency is used. No criterion states that positive case; AC1 covers only the rejection. | RC-02.1 |
| O-3 | RC-01.2 requires the destination account to belong to the user. No CR-1 criterion covers this, though SRS AC-03 (data isolation) applies to other users' resources generally. | RC-01.2 |
| O-4 | No approved document assigns a MoSCoW priority to FR-AUTH-12 or FR-CUR-05 (SRS §1.5 requires one). | RC-02.2, RC-02.3 |
| O-5 | RC-02-AC4 reads "every case above" as the country cases (AC2, AC3). | RC-02-AC4 |
| O-6 | RC-02.3 says the fallback is "configurable" and "initially EGP". No criterion tests the configurability or the initial value. | RC-02.3 |

Adding criteria for O-1 to O-3 or O-6, assigning the priorities in O-4, or confirming O-5 would be a register version 1.1 with your approval.

---

## 6. Revision history

| Version | Date | Change |
|---|---|---|
| 1.0 | 2026-12-13 | First version: RC-01 (CR-1) and RC-02 (CR-2) recorded from D4 scope v0.7 §4 with approval records, numbered changes, numbered acceptance criteria and traceability. FR-AUTH-12 and FR-CUR-05 reserved and defined. SRS v0.3 unchanged. |
