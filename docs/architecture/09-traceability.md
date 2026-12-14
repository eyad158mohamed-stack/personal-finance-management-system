# D10: Requirements-to-Architecture Traceability

| Field | Value |
|---|---|
| Document | Requirement ID → module, decision, runtime scenario, endpoint and verification |
| Phase | 2: System Architecture, deliverable D10 |
| Version | 0.1 r4 |
| Status | **Approved** by the owner on 2026-12-14 (decision register DR-45). |
| Date | 2026-12-13 |
| Baseline | SRS v0.3 (129 IDs); requirements-change register v1.1 (FR-AUTH-12, FR-CUR-05 and the RC-01, RC-02 changes); D2 v0.7 r2; D3 v0.8 r1; D4 v0.2; D5 v0.1 r1; D6 v0.1 r3; D7 v0.1 r1; D8 v0.1 r4; ADR-0000 to ADR-0033 |
| Author | Eyad Mohamed Hosni (owner), drafted with Claude |

---

## 1. Purpose and method

D10 continues SRS §10. For every requirement ID it names where the requirement is realised and how it is verified. It is generated from one source table (section 3) and checked by script against the SRS and the register: **131 IDs, none missing, none extra** (2026-12-13).

Column meaning:
- **Module / component**: D2 module or `core` component (or the deployment artefact) that owns the behaviour.
- **Decisions**: ADRs (`ADR-nnnn`, with item `i` or rule `r`), D3 decisions (DP, DQ), register changes (RC) and Proposed register items (DR).
- **Runtime (D4)**: D4 v0.2 sequence diagrams.
- **API (D5)**: endpoint IDs E-nn or D5 sections.
- **Verification (D8)**: test IDs of the D8 catalogue, CI gates or reviews.

The acceptance-criterion level of the register (RC-01-AC1 to AC8, RC-02-AC1 to AC9) is traced in register §3.4 and §4.4 and is not repeated; its D8 tests are T-RC01-ACk and T-RC02-ACk.

---

## 2. Coverage summary

| Class | IDs | With a module, decision and verification | Notes |
|---|---|---|---|
| Must functional (SRS and register) | 55 | 55 | every Must FR has at least one automated test ID |
| Non-functional and security | 66 | 66 | some are verified by CI gates or review (for example NFR-MNT-04, SEC-DATA-01) rather than a test, as the SRS allows |
| Should | 3 | 3 | FR-AUTH-12, FR-BUD-06, FR-REP-06; delivery in v1.0 is a Phase 3 scope choice (DR-44) |
| Could and Won't | 7 | not applicable | kept for traceability; no architecture element |

**Critical requirements** (money, isolation, integrity, authentication) are each mapped to a component, a decision and at least one automated test: FR-TXN-03, NFR-REL-03 (T-MON); SEC-AUTHZ-01, 02 (AC-03, T-API-7); FR-ACC-04, 08, NFR-REL-07 (AC-04, T-BAL-1); FR-TRF-02, 05 (AC-06, T-TRF-E); FR-CAT-05 (T-CAT); FR-AUTH-03, 04, 07, 09 and SEC-AUTH-03 to 07 (AC-02, AC-13, T-S1 to T-S3, T-CRED, T-RST); SEC-DATA-07 (T-DEL-1, two-user test).

---

## 3. Traceability table

| ID | Priority | Module / component | Decisions | Runtime (D4) | API (D5) | Verification (D8) |
|---|---|---|---|---|---|---|
| FR-AUTH-01 | Must | auth; core.identity; core.currency | ADR-0006, 0023 i1, 0025 i5, 0029; DP-11; RC-02.1; DR-50 (Proposed: `role`/`status` in the request, AC-01) | SD-03 | E-01 | AC-01, AC-14, T-RC02-AC1–3, 6, 7 |
| FR-AUTH-02 | Must | auth.password_policy; core.security | ADR-0025; D6 §3.2 | SD-03, 09, 11 | E-01, E-07, E-10 | AC-01, T-SEC-3 |
| FR-AUTH-03 | Must | auth; core.security; core.rate_limit | ADR-0005 r25, 0020 r9, 0021 S1, 0023 | SD-04, 05 | E-03 | AC-02, T-S1-1–3, T-SIGNIN-N2 |
| FR-AUTH-04 | Must | auth | ADR-0005 r10–22, 0021 S3, 0024 i12 | SD-06, 07 | E-04 | AC-02, T-S3-C1–C6 |
| FR-AUTH-05 | Must | auth | ADR-0005 r23; DR-02 | SD-08 | E-05 | AC-02 |
| FR-AUTH-06 | Must | auth; core.clock; core.currency | ADR-0016, 0024 i2, 0027, 0033 | — | E-08, E-09 | AC-14, AC-12, T-UPD-1 |
| FR-AUTH-07 | Must | auth | ADR-0005 r24, 0025 | SD-09 | E-10 | T-CRED-1, T-LOCK-6, AC-02 |
| FR-AUTH-08 | Must | auth; core.rate_limit | ADR-0017, 0023 i10, 0024 i11 (DP-15A), 0025 | SD-12 | E-11 | T-DEL-1, two-user test, T-LOCK-1–4, 7, T-CRED-1 |
| FR-AUTH-09 | Must | auth; core.email; core.rate_limit | ADR-0011, 0023 i12, 0025, 0028, 0031 (DP-08) | SD-10, 11 | E-06, E-07 | AC-13, T-S2-1–2, T-RST-REQ-1–2, T-RST-TASK-1–2, T-CRED-3 |
| FR-AUTH-10 | Won't | — | Deferred (D-02) | — | — | — |
| FR-AUTH-11 | Must | core.email; core.config | ADR-0011; D6 §9 | SD-02 | — | AC-13, T-CFG-1 |
| FR-AUTH-12 | Should (RC-02.2) | auth router; core.currency | ADR-0029 i4 | SD-03 | E-02 | T-RC02-AC4, AC8, AC9 |
| FR-ACC-01 | Must | accounts; core.currency; core.money | D3 §4.6 | — | E-12 | AC-15, T-MON-1, 5 |
| FR-ACC-02 | Must | accounts | D3 I-09 (DQ-01) | — | E-12, E-15 | T-API-3 (`account_name_taken`) |
| FR-ACC-03 | Must | accounts | ADR-0024 i3, i10; 0027 | SD-17 | E-13–E-17 | AC-03, T-UPD-1 |
| FR-ACC-04 | Must | ledger; accounts; reports.queries | ADR-0003, 0015, 0030 | SD-19 | E-14, E-43 | AC-04, T-BAL-1 |
| FR-ACC-05 | Must (+RC-01.1) | accounts; transactions; transfers | ADR-0024 i3, i6, i8 (DP-09); RC-01 | SD-13, 14, 16, 17 | E-16, E-17, E-19, E-22, E-24, E-27 | AC-06, T-RC01-AC1–5, T-EDIT-1, T-TRF-E3 |
| FR-ACC-06 | Must | accounts; ledger | ADR-0024 i7 (DP-16); D3 §7.2 | SD-17b | E-18 | T-ACC-DEL-1, T-DEL-3 |
| FR-ACC-07 | Must | accounts; ledger | DP-02 composite FKs (ADR-0030) | — | E-15 | T-ERR-1 (`account_currency_locked`) |
| FR-ACC-08 | Must (+RC-01.2) | transactions; transfers; ledger | ADR-0008, 0020, 0024 i8; RC-01 | SD-14, 16 | E-22, E-27 | AC-04, T-RC01-AC3, 6–8, T-BAL-1 |
| FR-TXN-01 | Must | transactions; ledger | ADR-0030 (DP-01, DP-03) | SD-13 | E-19 | AC-05, AC-07 |
| FR-TXN-02 | Must | transactions; categories | DP-03 (ADR-0030); ADR-0024 i5 | SD-13, 14 | E-19, E-22 | AC-07 |
| FR-TXN-03 | Must | core.money | D2 §4.3; D3 §1.4 | — | G-7 | AC-05, T-MON-1–5 |
| FR-TXN-04 | Must | transactions; ledger | ADR-0024 i8, 0027, 0033 | SD-14 | E-21–E-23 | AC-04, T-EDIT-1–9, T-UPD-1, 2 |
| FR-TXN-05 | Must | transactions; core.http | D3 I-19 | — | E-20, §5 | AC-10, T-API-5 |
| FR-TXN-06 | Must | transactions | D3 §9.2 (DP-13) | — | E-20 | AC-10 |
| FR-TXN-07 | Must | transactions | D3 I-19 | — | E-20 | AC-10, T-API-5 |
| FR-TXN-08 | Must | transactions; core.clock | ADR-0011 | SD-13 | E-19, E-22 | AC-12 |
| FR-TXN-09 | Must | ledger; core.db | D3 §1.3; ADR-0033 (Proposed) | — | E-21 | T-UPD-1 (b), (c) |
| FR-TRF-01 | Must | transfers; ledger | ADR-0004, 0030 | SD-15 | E-24 | AC-06 |
| FR-TRF-02 | Must | transfers | ADR-0008, 0020 | SD-15 | E-24 | AC-06 (fault injection) |
| FR-TRF-03 | Must | transfers; accounts | DP-02 (ADR-0030); ADR-0024 i6 | SD-15 | E-24 | AC-06, T-TRF-L1 |
| FR-TRF-04 | Must | reports.queries | ADR-0010; D3 §5.2 | SD-19 | E-40–E-44 | AC-08, AC-09 |
| FR-TRF-05 | Must | transfers | ADR-0024 i9, 0033 i4 | SD-16 | E-27, E-28 | AC-06, T-TRF-E1–4 |
| FR-TRF-06 | Must | transfers | DR-09, DR-17 | — | E-25, E-26 | T-API-1 |
| FR-TRF-07 | Must | transfers; core.clock; core.money | ADR-0011 | SD-15, 16 | E-24, E-27 | AC-12, T-MON-1 |
| FR-CAT-01 | Must | categories (seed migration) | D3 §4.7 (DQ-05); DR-24 | — | E-29 | T-API (seed listed) |
| FR-CAT-02 | Must | categories | ADR-0017 i3, 0024 i5; DR-10 | SD-18 | E-30, E-32, E-33 | AC-07, T-CAT-13 |
| FR-CAT-03 | Must | categories | D3 §4.7; ADR-0027 | — | E-31, E-32 | T-UPD-1 |
| FR-CAT-04 | Must | categories | D3 §4.7 indexes | — | E-31, E-32 | T-API-3 (`category_name_taken`) |
| FR-CAT-05 | Must | categories; ledger; budgets | ADR-0018, 0024 i5 (DP-15B), 0026 | SD-18 | E-33 | AC-07, T-CAT-1–13, T-LOCK-2 |
| FR-CAT-06 | Could | — | Not in v1.0 | — | — | — |
| FR-BUD-01 | Must | budgets; categories; core.currency | DP-03; ADR-0024 i5, i10 | — | E-34 | AC-08 |
| FR-BUD-02 | Must | budgets | D3 I-12 | — | E-34, E-37 | AC-08 |
| FR-BUD-03 | Must | budgets | ADR-0024 i10 (Q-1), 0027, 0033 | — | E-35–E-38 | T-BUD-E1–3, T-UPD-1, T-CAT-4–6 |
| FR-BUD-04 | Must | budgets; reports.queries | ADR-0010; D3 §5.2, §5.3 | SD-19 | E-35, E-36, E-44 | AC-08, T-AGG-1–2 |
| FR-BUD-05 | Must | budgets (pure function) | D5 §6.6 | SD-19 | E-35, E-36 | AC-08, unit |
| FR-BUD-06 | Should | budgets | DR-08 (Proposed) | — | E-39 | T-BUD-COPY-1–3 |
| FR-REP-00 | Must | reports.queries | ADR-0010; D3 §5.2 | SD-19 | E-40–E-44 (`kind`) | AC-09, T-API-10 |
| FR-REP-01 | Must | reports | ADR-0010 | — | E-40 | AC-05, AC-09 |
| FR-REP-02 | Must | reports | ADR-0010; DR-12 | — | E-41 | AC-09 |
| FR-REP-03 | Must | reports; core.clock | ADR-0010 | — | E-42 | AC-09 |
| FR-REP-04 | Must | reports; ledger | ADR-0003; DR-12 | SD-19 | E-43 | AC-09 |
| FR-REP-05 | Must | reports | D3 §5.2 | SD-19 | E-40–E-44 | AC-09 |
| FR-REP-06 | Should | reports; budgets | ADR-0010; D2 assumption 8; DR-12 | SD-19 | E-44 | AC-09 |
| FR-CUR-01 | Must | core.currency; core.config | ADR-0011; D6 §8.1 | SD-02 | G-8 | AC-15 |
| FR-CUR-02 | Must | core.config | ADR-0011; DR-19 | SD-02 | — | AC-15, T-CFG-1 |
| FR-CUR-03 | Must | core.currency | ADR-0011 | — | G-8 | AC-15 |
| FR-CUR-04 | Must | core.currency | ADR-0011 | — | G-8 | AC-15 |
| FR-CUR-05 | Must (RC-02.3) | core.config; core.currency | ADR-0029 i6, i7; DR-20, DR-23 | SD-02 | — | T-RC02-AC5, 8, 9 |
| FR-ADM-01 | Won't | — | Deferred (D-02) | — | — | — |
| FR-ADM-02 | Won't | — | Deferred (D-02) | — | — | — |
| FR-ADM-03 | Won't | — | Deferred (D-02) | — | — | — |
| FR-REC-01 | Could | — | Not in v1.0 | — | — | — |
| FR-EXP-01 | Could | — | Not in v1.0 (D2 §10.3) | — | — | — |
| NFR-PERF-01 | NFR | reports; ledger; indexes | ADR-0003; D3 §9 | SD-19 | — | T-PERF-1, T-IDX-1 |
| NFR-PERF-02 | NFR | all write services | ADR-0002 | — | — | T-PERF-1 |
| NFR-PERF-03 | NFR | core.http | DR-12 | — | §5 | T-API-5 |
| NFR-PERF-04 | NFR | core.rate_limit; auth | ADR-0005, 0007, 0012 | — | — | Design review; T-S1 |
| NFR-PERF-05 | NFR | migrations | D3 §9 | — | — | T-IDX-1 |
| NFR-REL-01 | NFR | core.db | ADR-0008, 0020 | all | — | AC-06, T-CAT-11 |
| NFR-REL-02 | NFR | migrations | ADR-0030 (DP-02, DP-03); D3 §8 | — | — | T-DEL-1–4, schema guard, T-MON-4 |
| NFR-REL-03 | NFR | core.money | D2 §4.3 | — | G-7 | AC-05, T-MON-3 |
| NFR-REL-04 | NFR | alembic | ADR-0012; D7 §5 | — | — | T-DEP-4 |
| NFR-REL-05 | NFR | core.clock; models | D3 §1.3 | — | G-6 | AC-12 |
| NFR-REL-06 | NFR | app.main (health) | D6 §10; DR-13 | SD-02 | E-45, E-46 | T-CFG-2 |
| NFR-REL-07 | NFR | ledger | ADR-0003 | — | — | T-BAL-1 |
| NFR-MNT-01 | NFR | all modules | ADR-0001, 0019 | — | — | Review checklist (D6 §12) |
| NFR-MNT-02 | NFR | CI | ADR-0014; D7 §6 | — | — | CI jobs 1–2 |
| NFR-MNT-03 | NFR | core.config | ADR-0011; D6 §2 | SD-02 | — | T-CFG-1 |
| NFR-MNT-04 | NFR | docs/adr | ADR-0000; D9 | — | — | Review |
| NFR-MNT-05 | NFR | process | D7 §6 | — | — | Branch protection |
| NFR-MNT-06 | NFR | auth; users table | ADR-0006, 0016 i8; D3 §4.1 | — | G-9 | AC-14 |
| NFR-TST-01 | NFR | tests/unit | ADR-0013; D8 | — | — | CI job 3 |
| NFR-TST-02 | NFR | tests/api | ADR-0013; D8 | — | — | CI job 3 |
| NFR-TST-03 | NFR | CI | ADR-0014; D8 §7 | — | — | Coverage gate |
| NFR-TST-04 | NFR | CI | ADR-0014; D7 §6 | — | — | CI |
| NFR-TST-05 | NFR | tests | D8 §3 | — | — | Fixture design |
| NFR-TST-06 | NFR | core.clock | ADR-0011 | — | — | AC-12 |
| NFR-API-01 | NFR | routers | D5 §2 | — | §2 | T-API-1 |
| NFR-API-02 | NFR | app.main | D5 G-1 | — | all | T-API-1 |
| NFR-API-03 | NFR | app.main | D5 §7 | — | E-47 | T-API-1 |
| NFR-API-04 | NFR | core.errors | ADR-0009; D5 §3–4 | SD-01 | §3 | T-API-2, 3 |
| NFR-API-05 | NFR | schemas; core.money | D2 §4.3; D5 G-4–G-8 | — | §2 | T-API-1, T-MON-5 |
| NFR-OBS-01 | NFR | core.logging; core.http | D6 §6, §7 | SD-01 | G-14 | T-LOG-1 |
| NFR-OBS-02 | NFR | core.logging | ADR-0011 r1; D6 §7 | SD-10, 11 | — | T-LOG-1, AC-13 |
| NFR-OBS-03 | NFR | core.errors | ADR-0009 | SD-01 | `internal_error` | T-ERR-1 |
| NFR-DEP-01 | NFR | Dockerfile | ADR-0012; D7 §2 | — | — | T-DEP-2 |
| NFR-DEP-02 | NFR | compose.yaml | D7 §4 | — | — | T-DEP-1 |
| NFR-DEP-03 | NFR | image | ADR-0012 | — | — | T-DEP-3 |
| NFR-DEP-04 | NFR | migration job | ADR-0012; D7 §5 | — | — | T-DEP-4 |
| SEC-AUTH-01 | Sec | core.security | ADR-0025; D6 §3.2; DR-35 | SD-04, 09 | — | T-SEC-3, T-CRED-4 |
| SEC-AUTH-02 | Sec | core.security | ADR-0005 | SD-01 | E-03 | T-SEC-1 |
| SEC-AUTH-03 | Sec | auth | ADR-0005, 0031 (DP-07) | SD-06, 07 | E-04 | AC-02, T-S3 |
| SEC-AUTH-04 | Sec | core.rate_limit | ADR-0007, 0023, 0028; DR-06, DR-07 | SD-04, 10, 11 | `rate_limited` | T-S1, T-S2, T-RST-REQ-1, T-IP-1 |
| SEC-AUTH-05 | Sec | auth | ADR-0005 r6, 0023 i11 | SD-04 | E-03 | AC-02 |
| SEC-AUTH-06 | Sec | auth | ADR-0011, 0028, 0031 (DP-08) | SD-10, 11 | E-06, E-07 | AC-13 |
| SEC-AUTH-07 | Sec | auth; core.email; core.logging | ADR-0011, 0028; DR-32 | SD-10 | — | AC-13, T-LOG-1 |
| PWD-01 | Sec | auth.password_policy | D6 §3.2 | — | — | AC-01, T-SEC-3 |
| PWD-02 | Sec | auth.password_policy | D6 §3.2 | — | — | AC-01 |
| PWD-03 | Sec | auth.password_policy | D6 §3.2 | — | G-13 | T-SEC-3 |
| PWD-04 | Sec | auth.password_policy | — | — | — | AC-01 |
| PWD-05 | Sec | auth.password_policy | ADR-0029 i7; DR-18 | SD-02 | — | AC-01, T-CFG-1 |
| PWD-06 | Sec | auth.password_policy | ADR-0025 i3 | — | — | AC-01 |
| PWD-07 | Sec | auth; core.errors | D5 §4.2 | — | `password_policy_violation` | AC-01 |
| PWD-08 | Sec | repository data file | D6 §3.2; DR-18 | — | — | T-CFG-1; notice review |
| SEC-AUTHZ-01 | Sec | repositories | ADR-0006, 0024 i5 (requester predicates) | SD-01 | G-12 | AC-03, T-API-7 |
| SEC-AUTHZ-02 | Sec | repositories; core.errors | ADR-0006 | SD-01 | G-12 | AC-03, T-API-7, T-RC01-AC8 |
| SEC-AUTHZ-03 | Sec | auth.dependencies | ADR-0006, 0016 | — | §2.1 | AC-14 |
| SEC-AUTHZ-04 | Sec | schemas | ADR-0006, 0033 i1 | — | G-9 | AC-14, T-API-4 |
| SEC-AUTHZ-05 | Sec | models | DP-10 (ADR-0032) | — | G-5 | T-API-1 |
| SEC-DATA-01 | Sec | proxy | ADR-0012; D7 §7 | — | — | Deployment review |
| SEC-DATA-02 | Sec | core.config; deployment | ADR-0005 r27; D7 §8 | — | — | CI secret scanning; T-CFG-1 |
| SEC-DATA-03 | Sec | schemas | D2 §4.2 | — | §3 | T-API-4 |
| SEC-DATA-04 | Sec | repositories | ADR-0002; D6 §4 | — | — | Ruff `S608`; review |
| SEC-DATA-05 | Sec | core.http | D6 §6 | — | — | T-HDR-1 |
| SEC-DATA-06 | Sec | core.http | D6 §6 | — | — | T-HDR-1 |
| SEC-DATA-07 | Sec | auth | ADR-0017, 0023 i10, 0025 | SD-12 | E-11 | T-DEL-1, two-user test |
| SEC-DEV-01 | Sec | CI | ADR-0014; D7 §6 | — | — | CI job 4 |
| SEC-DEV-02 | Sec | CI | ADR-0014 | — | — | CI job 1 |
| SEC-DEV-03 | Sec | Dockerfile | ADR-0012; D7 §2 | — | — | T-DEP-2 |

---

## 4. Decisions without a requirement

Every ADR lists its requirements in its "Related Requirements" section. Decisions that serve engineering objectives rather than a single requirement: ADR-0001, 0019 (OBJ-06, NFR-MNT-01), ADR-0013, 0014 (OBJ-08), ADR-0002 (OBJ-06). None is orphaned.

## 5. Maintenance

- A new requirement ID (only through the register, A-5) gets a row here and a test in D8 in the same change.
- In Phase 3, test docstrings carry the IDs; `scripts/trace.py` (D8 §8) produces the requirement → test half of this table from the code and fails on a Must ID with no test.

## 6. Revision history

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-13 | First version, 131 IDs. Proposed. |
| 0.1 r1 | 2026-12-13 | Correction pass: FR-AUTH-01 row references DR-50. Proposed. |
| 0.1 r2 | 2026-12-13 | Baseline: D5 to D8 references updated to their current versions (D5 v0.1 r1, D6 v0.1 r3, D7 v0.1, D8 v0.1 r3). No mapping changed. Proposed. |
| 0.1 r3 | 2026-12-14 | Baseline: D7 reference updated from v0.1 to v0.1 r1. No other change. Proposed. |
| 0.1 r4 | 2026-12-14 | Baseline: D8 reference updated from v0.1 r3 to v0.1 r4. No other change. Proposed. |
