# D9: ADR Register and Governance

| Field | Value |
|---|---|
| Document | Index of all Architecture Decision Records and the rules for changing them |
| Phase | 2: System Architecture, deliverable D9 (the ADR files themselves are the decisions; this file indexes them) |
| Version | 0.1 r2 |
| Status | **Approved** by the owner on 2026-12-14 (decision register DR-45). This index changes no ADR. |
| Date | 2026-12-13 |
| Location | `docs/adr/README.md`, next to the ADRs (architecture proposal §2, D9 row) |

---

## 1. Governance rules

These rules come from ADR-0000 and the owner decisions recorded in the D4 follow-up governance report v0.4 (approved 2026-12-13). This section restates them; it adds none.

| # | Rule | Source |
|---|---|---|
| R-1 | One decision per file `NNNN-short-title.md`; sections Status, Date, Context, Decision, Alternatives Considered, Consequences, Related Requirements, Source AD. | ADR-0000 |
| R-2 | Status values: `Proposed`, `Accepted`, `Superseded by ADR-NNNN`, `Deprecated`. | ADR-0000 |
| R-3 | An accepted ADR is never edited, except its status line, and only when the owner asks. | ADR-0000; owner rule |
| R-4 | If an accepted decision stays valid but is incomplete, a new **complementary** ADR is written; if it becomes incorrect, a new ADR **supersedes** it and the old status points to it. | G-1 (a) |
| R-5 | An ADR becomes Accepted only on the owner's explicit approval; drafts stay Proposed. | Owner rule |
| R-6 | Numbers are never reused. ADR-0001 to 0014 match AD-01 to AD-14; 0023 to 0032 follow the approved numbering of governance report v0.4 §9. | ADR-0000; AM-5/§9 |
| R-7 | An ADR that records D3 storage decisions (DP-nn, DQ-nn) records each one in exactly one ADR, in its binding (possibly revised) form, citing the approving decision. | Governance report v0.4 §9.2 |
| R-8 | Not every choice needs an ADR: one is written for a non-obvious decision (NFR-MNT-04) or when the owner asks. Routine choices live in D5 to D8. | Owner instruction |
| R-9 | While a deliverable (D2, D3) has not yet absorbed a later accepted ADR, the ADR binds. | Q-4 |

**When to write a new ADR in Phase 3.** When an implementation needs a decision that contradicts or extends an accepted ADR, or that a reviewer could not infer from D1 to D8. The PR that needs it carries the Proposed ADR; the owner accepts it before merge.

---

## 2. Register

| ADR | Title | Status | Relation | Records (D3) | Source |
|---|---|---|---|---|---|
| 0000 | Record architecture decisions | Accepted | — | — | Process |
| 0001 | Modular monolith organised by feature, with four layers per feature | Accepted | — | — | AD-01 |
| 0002 | Synchronous request handling and data access | Accepted | — | — | AD-02 |
| 0003 | Account balances computed on read, with measured performance validation | Accepted | — | — | AD-03 |
| 0004 | Transfers modelled as a record owning two ledger entries | Accepted | — | — | AD-04 |
| 0005 | Authentication tokens: validation, separation, atomic rotation and key management | Accepted | Complemented by 0024 (rules 15, 22), 0025 (rules 24, 25) | — | AD-05 |
| 0006 | Central current-user dependency and user-scoped repositories | Accepted | Complemented by 0024, 0027 | — | AD-06 |
| 0007 | Rate limiting with PostgreSQL-backed counters | Accepted | Detailed by 0023 | — | AD-07 |
| 0008 | Session per request with service-owned transaction boundaries | Accepted | Detailed by 0020 | — | AD-08 |
| 0009 | Domain errors mapped to RFC 9457 Problem Details | Accepted | Codes in D5 | — | AD-09 |
| 0010 | Reports computed on request in one read-only module | Accepted | — | — | AD-10 |
| 0011 | Injectable clock, currency registry, email backend and validated configuration; background delivery of reset emails | Accepted | Complemented by 0028, 0029 | — | AD-11 |
| 0012 | Container runtime, separate migration step and TLS at the platform | Accepted | Complemented by 0029 | — | AD-12 |
| 0013 | Test architecture: real PostgreSQL, rolled-back transactions, unit tests for pure rules | Accepted | Detailed by D8 | — | AD-13 |
| 0014 | Tooling: uv, GitHub Actions pipeline and Ruff security rules | Accepted | Detailed by D7 | — | AD-14 |
| 0015 | Internal ledger module | Accepted | Complemented by 0030 | — | D2 P-01 |
| 0016 | `current_user` in the auth module, and an immutable `UserContext` | Accepted | Complemented by 0024 (AM-1), 0028 | — | D2 P-02 |
| 0017 | User deletion through ownership cascades | Accepted | — | — | D2 P-03 |
| 0018 | Category reassignment interface | Accepted | Complemented by 0024, 0026 | — | D2 P-04 |
| 0019 | Module dependency rules | Accepted | — | — | D2 P-05 |
| 0020 | Session lifecycle and transaction completion | Accepted | Complemented by 0024 (rule 3), 0025 (rules 9, 10), 0027 | — | D2 v0.2 |
| 0021 | Security state that must survive a failed request | Accepted | Complemented by 0023 item 14 (S2) | — | D2 v0.2 |
| 0022 | Privacy-preserving rate-limit keys with HMAC | **Superseded by ADR-0023** | — | — | D2 v0.2 |
| 0023 | HMAC rate-limit keys, scopes and subjects | Accepted | Supersedes 0022; complements 0021 | DQ-09 | D3 DQ-09; governance report v0.4 NA-4, G-5 |
| 0024 | Global lock order, lock modes and edit concurrency | Accepted | Complements 0005, 0006, 0016, 0018, 0020 | DP-09, DP-15A, DP-15B, DP-16 | D4 C-1 to C-3, OD-1 to OD-7 |
| 0025 | Credential work outside transactions | Accepted | Complements 0005, 0020 | — | MD-1 |
| 0026 | Category deletion with replacement: concurrency | Accepted | Complements 0018, 0024 | — | C-3 |
| 0027 | Changed-columns-only updates | Accepted | Complements 0006, 0020; complemented by 0033 | — | OD-8 |
| 0028 | Password-reset request and delivery refinements | Accepted | Complements 0011, 0016 | — | MD-4, N-3, N-10 |
| 0029 | Registration currency resolution and startup validation | Accepted | Complements 0011, 0012 | DQ-03 | MD-5, register RC-02 |
| 0030 | Ledger data model and database-enforced integrity | Accepted | Complements 0004, 0015 | DP-01, DP-02, DP-03, DP-14 | D3 |
| 0031 | Authentication and rate-limit storage | Accepted | Complements 0005, 0023 | DP-07, DP-08, DP-11, DP-12; DQ-04, DQ-06, DQ-07 | D3 |
| 0032 | Storage conventions | Accepted | Complements 0003, 0011 | DP-04, DP-05, DP-06, DP-10, DP-13; DQ-08 | D3 |
| 0033 | Server-maintained `updated_at` in changed-columns-only updates (r2) | Accepted | Complements 0027 | — | B-5; owner instruction 2026-12-13; accepted 2026-12-14 (DR-01) |
| 0034 | `role` and `status` discarded at registration and profile update | Accepted | Complements 0006 | — | DR-50, AF-01; accepted 2026-12-14 |
| 0035 | Budget copy concurrency | Accepted | Complements 0024 | — | DR-08; D6 §4.5; accepted 2026-12-15 |

**Counts.** 36 ADRs: 35 Accepted, 1 Superseded (0022), 0 Proposed. None Deprecated. No ADR is deferred; deferred *topics* are in the decision register (DR-nn).

**D3 decisions not recorded in an ADR** (by owner decision AM-8): DQ-01, DQ-02, DQ-05 stay in D3 §14.1.

---

## 3. Decisions in Phase 2 documents that are not ADRs

Routine design choices made in D5 to D8 are not ADRs (R-8). The ones the owner must approve are listed in `docs/architecture/architecture-decision-register.md`. Should the owner want any of them recorded as an ADR, the candidates are:

| Candidate | Why it could merit an ADR | Register |
|---|---|---|
| Budget-copy lock sequence | Lock-order decision that ADR-0024 explicitly left to the owner | DR-08 |
| Deadlock mapping, no server retry | Completes ADR-0024 item 13 | DR-03 |
| Client-address form for `reset_complete_ip` | Completes ADR-0023 item 13 | DR-06 |
| `role` and `status` dropped at registration and profile update | Narrow exception to ADR-0006 needed for SRS AC-01 | DR-50 |

The recommendation is to record **DR-08** and **DR-50** as new ADRs if approved: DR-08 because ADR-0024 says the owner decides it, DR-50 because it complements an accepted ADR (G-1). DR-03 and DR-06 fit in D5 and D6.

---

## 4. Revision history

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-13 | First version: governance rules, register of ADR-0000 to ADR-0033, ADR candidates. Proposed. |
| 0.1 r1 | 2026-12-13 | ADR-0033 row now cites r2. No status changed. Proposed. |
| 0.1 r2 | 2026-12-14 | Owner decisions of 2026-12-14: ADR-0033 Accepted (DR-01); ADR-0034 added, Accepted (DR-50); counts updated; this index Approved (DR-45). |
| 0.1 r3 | 2026-12-15 | Owner decision of 2026-12-15 on DR-08: ADR-0035 added, Accepted; counts updated. |
