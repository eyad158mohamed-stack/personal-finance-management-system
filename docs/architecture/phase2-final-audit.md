# Phase 2 Final Architecture Consistency Audit

| Field | Value |
|---|---|
| Date | 2026-12-13 |
| Status | **Proposed** (audit report; changes nothing approved) |
| Scope | SRS v0.3; register v1.1; proposal v0.3; D1 v0.2; D2 v0.7 r2; D3 v0.8 r1; D4 v0.2; D5 to D10 v0.1; ADR-0000 to ADR-0033; decision register v0.1 |
| Method | (1) Scripted reference checks: every SRS, register, ADR, endpoint and test ID cited in D5 to D10 resolves; every requirement ID appears in D10 (131/131); every DR ID cited is defined. (2) Topic-by-topic reading against the sources below. (3) Only real contradictions are reported. |

## 1. Results of the scripted checks

| Check | Result |
|---|---|
| SRS and register IDs cited in D5–D10, register, D9, ADR-0033 | all resolve |
| ADR numbers cited | all resolve (0000–0033) |
| Endpoint IDs in D10 exist in D5 | 47/47 |
| Test IDs in D10 exist in D8 | all |
| DR IDs cited exist in the register | all (DR-01 to DR-50) |
| Requirement coverage in D10 | 131 IDs, 0 missing, 0 extra |
| D3 v0.8 r1 schema versus v0.7 | Mermaid, attributes, FKs, indexes, constraints identical (C-26 text only) |
| Protected files | SRS md5 `5e4b9ef1a8801af4d1f1cf4936ccf2d3`, register md5 `1d7d88fb29e7e70463fb5b90d49cda9a` unchanged |

## 2. Topic audit

Each row: the binding rule's source, where it is implemented, how it is verified, and the finding.

| Topic | Source | Implementation | Verification | Finding |
|---|---|---|---|---|
| Requirements and acceptance criteria | SRS §5–§9, register | D10 table | D8 §6.1–6.2 | **AF-01** (blocking) |
| API contracts and errors | NFR-API-01–05, ADR-0009 | D5 §2–§6 | T-API-1–10 | AF-03, AF-04 fixed |
| Authentication | ADR-0005, 0016, 0020, 0021, 0025 | `auth`, `core.security` (D6 §3.1–3.5) | AC-02, T-SEC-1, T-S1–S3, T-CRED | consistent |
| Authorization and isolation | SEC-AUTHZ-01–05, ADR-0006, 0024 i4–5 | repositories, `auth.dependencies` (D6 §3.4) | AC-03, T-API-7, T-LOCK-8 | consistent |
| Schema | D3 v0.8 r1, ADR-0030–0032 | migrations (D6 §4.7) | schema guard, T-DEL, T-DEP-4 | consistent |
| Money and Decimal | FR-TXN-03, NFR-REL-03, D2 §4.3, DQ-08 | `core.money` (D6 §11) | T-MON-1–5, T-AGG-1–2 | F-04 → DR-04 |
| Ledger and transfers | ADR-0003, 0004, 0015, 0030, 0024 i9 | `ledger`, `transfers` | AC-04, AC-06, T-BAL-1, T-TRF-* | consistent |
| Account concurrency | ADR-0024 i3, i6–8 (DP-09, DP-16) | services, D6 §4.2 | T-EDIT, T-ACC-DEL-1, T-TRF-E3 | consistent |
| Category concurrency | ADR-0024 i5, 0026 | `categories`, reassigners | T-CAT-1–13 | DR-10 code |
| Budgets | FR-BUD-01–06, ADR-0024 i10 | `budgets`, D6 §4.5 | AC-08, T-BUD-E1–3, T-BUD-COPY | F-10 → DR-08 |
| Partial updates | ADR-0027, 0033 r1 | D6 §4.3 | T-UPD-1, 2, T-API-8 | **AF-02** (Proposed fix) |
| Rate limiting | SEC-AUTH-04, ADR-0007, 0023, 0028 | `core.rate_limit` (D6 §3.6) | T-S1, T-S2, T-RST-REQ-1, T-IP-1 | F-08 → DR-06/07; AF-05 fixed |
| Reset and email | FR-AUTH-09, 11, SEC-AUTH-06–07, ADR-0011, 0028 | `auth`, `core.email` (D6 §3.7, §9) | AC-13, T-RST-TASK-1–2, T-LOG-1 | DR-32 |
| Time zones and dates | FR-TXN-08, NFR-REL-05, ADR-0011 | `core.clock` (D6 §8.3) | AC-12 | consistent |
| Logging and sensitive data | NFR-OBS-01–03, ADR-0011 r1 | `core.logging` (D6 §7) | T-LOG-1, AC-13 | consistent |
| Configuration and secrets | NFR-MNT-03, SEC-DATA-02, ADR-0005 r27–28, 0023 i3, 0029 i7 | `core.config` (D6 §2) | T-CFG-1–2, CI job 6 | consistent |
| Migrations | NFR-REL-04, NFR-DEP-04, ADR-0012 | D6 §4.7, D7 §5 | T-DEP-4 | consistent |
| Testing | NFR-TST-01–06, ADR-0013 | D8 | CI job 3 | AF-14 note |
| Deployment | NFR-DEP-01–04, SEC-DEV-03, ADR-0012 | D7 §2–5 | T-DEP-1–3 | consistent |
| CI/CD and quality gates | NFR-MNT-02, NFR-TST-03–04, SEC-DEV-01–02, ADR-0014 | D7 §6 | pipeline | AF-06 fixed |
| Observability | NFR-OBS-01, NFR-REL-06, OD-9 | D6 §7, §10; D7 §7 | T-CFG-2 | DR-13; metrics deferred (DR-42) |

## 3. Findings

### 3.1 Blocking (owner decision needed before the affected task)

| ID | Contradiction | Sources | Resolution proposed |
|---|---|---|---|
| **AF-01** | SRS AC-01 expects registration with `role`/`status` in the body to **create** a user with role `user` and status `active`; ADR-0006 and D2 §4.2 reject unknown fields, so that request returns 422. AC-01 is in the v1.0 Definition of Done. | SRS §9.1 AC-01; ADR-0006; D2 §4.2 | **DR-50**: complementary ADR dropping exactly `role` and `status` on registration and profile update. |
| **AF-02** | ADR-0027 T-UPD-1 ("SET equals the changed columns") cannot hold with D3 §1.3 `updated_at` (FR-TXN-09), and same-value supplied fields make it path-dependent. | ADR-0027 i2, i4, i7; D3 §1.3 | **DR-01**: ADR-0033 r1 (Proposed). |

### 3.2 Found and fixed in the Proposed drafts during this audit

| ID | Issue | Fix |
|---|---|---|
| AF-03 | D5 G-12 said referenced IDs in query strings give 404, while E-20 says filter IDs match nothing. | G-12 limited to bodies and `replacement_category_id`. |
| AF-04 | D5 dashboard balances section had totals only; with same-currency transfers both sides cancel, so AC-09 ("includes … both sides of the transfer") could not be observed. | Section now has per-account rows (≤ 100) and totals; DR-12 updated. |
| AF-05 | D6/D7 used Uvicorn's `FORWARDED_ALLOW_IPS`; D2 §6 places trusted proxy headers in `core.http`. | `core.http` installs `ProxyHeadersMiddleware` with `PFMS_TRUSTED_PROXIES`; Uvicorn `--no-proxy-headers`. |
| AF-06 | D7 merged ADR-0014 stage 5 (Ruff `S`) into stage 1. | Separate job 5 restored. |

### 3.3 Non-blocking (documentation only)

| ID | Observation | Handling |
|---|---|---|
| AF-07 | Status lines of approved SRS v0.3 ("Awaiting owner final approval"), D1 v0.2 ("Awaiting owner review"), D4 v0.1 and v0.2 ("Draft") predate their approvals. | DR-26; handoff §A records the approvals. |
| AF-08 | D2 v0.7 §7.1, §7.3, §7.4 and assumption 2 still show pre-ADR-0024/0025 wording (its own §12.1 says so). | ADRs bind (Q-4); DR-47. |
| AF-09 | D4 v0.2 §6.4 T-UPD-1 says "changed columns". | Read through ADR-0033 r1 item 3; D8 carries the applied wording. |
| AF-10 | Approved D3 v0.7 still shows original DP-08/09/15B wording. | Superseded by D3 v0.8 r1 when approved; ADRs bind meanwhile. |
| AF-11 | The architecture proposal on disk is **v0.3**, not v0.2 as referenced in the completion instruction; ADR-0000 cites "proposal v0.2, section 11" (historical). | Inventory uses v0.3. |
| AF-12 | The laptop repository lacks most Phase 2 completion files; scope v0.5 differs between laptop and mirror (earlier finding). | DR-46, DR-27. |
| AF-13 | NFR-PERF-03 ("no unbounded list") versus FR-REP-04 ("list all accounts"). | Reconciled by pagination plus totals over all rows (DR-12). |
| AF-14 | ADR-0013 allows only two test doubles; D8 uses fault-injection hooks (AC-06 partial failure, ADR-0021 C3). | Hooks are not doubles and ADR-0021 item 8 already prescribes one; no conflict. |

## 4. Conclusion

No contradiction remains that the drafts do not resolve with a Proposed decision. Two items (AF-01, AF-02) need the owner before their Phase 3 tasks; neither blocks the project skeleton.
