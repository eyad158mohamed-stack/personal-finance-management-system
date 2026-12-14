# Phase 2 Architecture Completion: Handoff

| Field | Value |
|---|---|
| Date | 2026-12-13 |
| Status | **Proposed** (nothing in this stage is accepted until the owner approves it) |
| Location | Project mirror `/mnt/project-files/` only. Laptop repository untouched; no git operations. |
| Companion files | Decision register `docs/architecture/architecture-decision-register.md`; audit `docs/architecture/phase2-final-audit.md` |

## A. Document inventory

"Header" shows what the file's own status line says. "Actual" is the owner's decision as recorded in the project. Stale headers are listed as DR-26 (non-blocking) and are not edited here.

| Doc | File | Version | Actual status | Header |
|---|---|---|---|---|
| SRS | `docs/requirements.md` | v0.3 | Approved baseline | stale ("Awaiting owner final approval") |
| Requirements change register | `docs/requirements-change-register.md` | v1.1 | Approved | current |
| Architecture proposal | `docs/architecture/architecture-proposal.md` | **v0.3** (not v0.2) | Decision history, kept | n/a |
| D1 Overview | `01-overview.md` | v0.2 | Approved | stale |
| D2 Components | `02-component-architecture.md` | v0.6 | Approved (kept) | stale |
| D2 Components | `02-component-architecture-v0.7.md` | v0.7 r2 | Accepted | current |
| D3 Data | `03-data-architecture.md` | v0.7 | Approved | stale |
| D3 Data | `03-data-architecture-v0.8.md` | v0.8 r1 | **Proposed** (this stage) | current |
| D4 Scope | `04-runtime-scenarios-scope-v0.7.md` (+ v0.1–v0.6) | v0.7 | Approved | stale (AM-10: unchanged) |
| D4 Diagrams | `04-runtime-scenarios.md` | v0.1 | Baseline, kept | "Draft" |
| D4 Runtime | `04-runtime-scenarios-v0.2.md` | v0.2 | Approved | "Draft" |
| D4 Decision report | `04-runtime-scenarios-v0.2-decision-report.md` | (internal 0.1) | Approved OD-1..OD-9 | unchanged |
| D5 API | `05-api-design.md` | v0.1 | **Proposed** (new) | current |
| D6 Cross-cutting | `06-cross-cutting.md` | v0.1 | **Proposed** (new) | current |
| D7 Deployment | `07-deployment.md` | v0.1 | **Proposed** (new) | current |
| D8 Testing | `08-testing.md` | v0.1 | **Proposed** (new) | current |
| D9 ADR register and governance | `docs/adr/README.md` | v0.1 | **Proposed** (new) | current |
| D10 Traceability | `09-traceability.md` | v0.1 | **Proposed** (new) | current |
| Decision register | `architecture-decision-register.md` | v0.1 | **Proposed** (new) | current |
| Final audit | `phase2-final-audit.md` | v0.1 | **Proposed** (new) | current |
| Governance report | `work/d4-follow-up/d4-follow-up-impact-report-v0.4.md` | v0.4 | Approved | unchanged |

## B. ADR inventory

| Range | Status | Notes |
|---|---|---|
| ADR-0000 to ADR-0021 | Accepted (22) | |
| ADR-0022 | Superseded by ADR-0023 | status line only changed, text kept |
| ADR-0023 to ADR-0032 | Accepted (10) | |
| ADR-0033 | **Proposed** (r1) | `updated_at` in partial updates; acceptance is DR-01 |

Totals: 32 Accepted, 1 Superseded, 1 Proposed, 0 Deferred. Candidates for new ADRs (none created): DR-50 and DR-08 recommended; DR-03 and DR-06 optional (D9 §4).

**ADR-0027 vs ADR-0033, resolved in ADR-0033 r1 without editing ADR-0027:**

| Request | Behaviour |
|---|---|
| Empty PATCH (no fields) | No UPDATE; `updated_at` unchanged (response code: DR-05) |
| Supplied fields with changed values | SET = supplied columns + `updated_at` |
| Supplied fields with the same values | Treated as supplied (ADR-0027 semantics): SET = supplied columns + `updated_at`, and the supplied-field locks and checks still run (e.g. same `category_id` still takes the category lock). Not treated as an empty PATCH. |

## C. Decision register (summary)

Full detail, recommendations, trade-offs, affected documents and tests, and exact wording are in `architecture-decision-register.md`. Every open item is **Proposed**.

| Class | Count | IDs |
|---|---|---|
| MUST RESOLVE BEFORE IMPLEMENTATION | 22 | DR-01–14, 19, 20, 32, 35, 45, 46, 47, 50 |
| CAN BE DEFINED DURING IMPLEMENTATION | 19 | DR-18, 21–31, 33, 34, 36–38, 40, 44 |
| DEFERRED BEYOND V1.0 | 9 | DR-15–17, 39, 41–43, 48, 49 |
| ALREADY RESOLVED | 14 groups | §5 of the register |

Each MUST item is due only before the Phase 3 task that uses it (the "Before" column). Only DR-45 (approvals) and DR-46 (git baseline) are due before task 1. Most MUST items are a single "approve the recommendation" decision.

## D. Audit

From `phase2-final-audit.md`. Scripted checks all passed (references, 131/131 coverage, 47/47 endpoints, schema identical, baselines unchanged).

**Blocking (owner decision needed before the affected task, not before the skeleton):**
- **AF-01**: SRS AC-01 expects registration that sends `role`/`status` to succeed with role `user`; ADR-0006 and D2 reject unknown fields with 422. Proposed fix: DR-50, a complementary ADR that ignores exactly those two fields. Needed before task 7.
- **AF-02**: ADR-0027 T-UPD-1 vs `updated_at`. Proposed fix: DR-01, accept ADR-0033 r1. Needed before task 6.

**Fixed during the audit (in Proposed drafts):** AF-03 filter-ID 404 wording, AF-04 dashboard per-account rows for AC-09, AF-05 trusted proxies in `core.http`, AF-06 CI stage 5 restored.

**Non-blocking:** AF-07 stale headers, AF-08 D2 v0.7 pre-ADR wording, AF-09 D4 T-UPD-1 wording, AF-10 D3 v0.7 DP wording, AF-11 proposal is v0.3, AF-12 laptop vs mirror drift, AF-13 bounded lists, AF-14 fault-injection hooks.

## E. Traceability summary

`09-traceability.md` maps 131 requirement IDs to module, endpoint, ADR, and test: 55 Must functional, 66 NFR and security, 3 Should, 7 Could or Won't. Script-verified: 0 missing, 0 extra. Change register RC-01 and RC-02 ACs map to T-RC01-AC1..8 and T-RC02-AC1..9. Every test ID cited exists in D8. Phase 3 keeps it current with `scripts/trace.py` (D8).

## F. Readiness assessment

Definition of Architecture Complete (this stage):

| # | Criterion | State |
|---|---|---|
| 1 | D1 to D10 exist, each with a source for every binding rule | Met (D5–D10 Proposed) |
| 2 | Every ADR decided or explicitly Proposed with an owner decision listed | Met (ADR-0033 → DR-01) |
| 3 | Every requirement traced to a module, endpoint or check, and test | Met (131/131) |
| 4 | No unresolved contradiction without a Proposed resolution | Met (AF-01 → DR-50, AF-02 → DR-01) |
| 5 | Every MUST item has a recommendation and a "before task" gate | Met (22/22) |
| 6 | Owner approval of D3 v0.8, ADR-0033, D5–D10, the register | **Not met: DR-45** |
| 7 | Documents baselined in git | **Not met: DR-46 (owner-run)** |

**Assessment:** the architecture is complete in content and consistent, and is ready for owner review. It becomes "Architecture Complete" once DR-45 and DR-46 are done. Implementation can then start with tasks 2 to 4, which need only DR-13, DR-19, DR-20, DR-03 and DR-14, all with recommendations ready in D5/D6.

## G. Phase 3 sequence

| Task | Work | MUST items needed first |
|---|---|---|
| 1 | Owner approvals; git baseline of mirror files to laptop repo | DR-45, DR-46, DR-47 (confirmation) |
| 2 | Project skeleton: uv, FastAPI app factory, Ruff, mypy, pytest, CI jobs 1–6, Dockerfile, compose, `/health/live`, `/health/ready` | DR-13 |
| 3 | `core.config`, `core.currency`, `core.clock`, `core.money`, identifiers; vendored ISO data | DR-19, DR-20 |
| 4 | `core.errors` (RFC 9457 catalogue), `core.logging` with redaction, `core.http`, `core.db` session helper | DR-14, DR-03 |
| 5 | Alembic baseline schema from D3, constraint names, system category seed | (none) |
| 6 | Accounts (first partial update, first balance aggregate) | DR-01, DR-04, DR-05, DR-11 |
| 7 | Registration and profile, password policy, Argon2id | DR-35, DR-50 |
| 8 | Sign-in, refresh, sign-out (token families) | DR-02 |
| 9 | Rate limits, password reset, user deletion | DR-06, DR-07, DR-32 |
| 10 | Categories (create, rename, delete with replacement) | DR-10 |
| 11 | Transactions | (none new) |
| 12 | Transfers | DR-09 |
| 13 | Budgets | (DR-08 at task 15) |
| 14 | Reports and dashboard | DR-12 |
| 15 | Should items: budget copy, currency suggestion | DR-08, DR-44 |
| 16 | Concurrency suite (T-LOCK, T-EDIT, T-CAT), performance check, release checklist | (none) |

**First coding tasks:** 2, 3, 4, in that order, each as its own small reviewed step. Task 2's first increment: `pyproject.toml`, `app/main.py` with `create_app()`, `/health/live`, one passing test, and CI job 1.

## H. Files created or modified in this stage (mirror only)

Created:
- `docs/architecture/05-api-design.md`
- `docs/architecture/06-cross-cutting.md`
- `docs/architecture/07-deployment.md`
- `docs/architecture/08-testing.md`
- `docs/architecture/09-traceability.md`
- `docs/adr/README.md`
- `docs/architecture/architecture-decision-register.md`
- `docs/architecture/phase2-final-audit.md`
- `docs/architecture/phase2-handoff.md` (this file)
- `work/adr-0033/adr-0033-r0-pre-same-value-revision.md`, `work/adr-0033/adr-0033-r0-to-r1.diff`
- `work/d3-v0.8/03-data-architecture-v0.8-r0.md`, `work/d3-v0.8/03-data-architecture-v0.8-r0-to-r1.diff`
- `work/d3-v0.8/d3-v0.8-final-change-report.md`
- `work/phase2-completion/PROGRESS.md` (scratch notes)

Modified (Proposed documents only):
- `docs/adr/0033-server-maintained-updated-at-in-partial-updates.md` (r0 → r1)
- `docs/architecture/03-data-architecture-v0.8.md` (0.8 → 0.8 r1)
- `docs/architecture/diffs/03-data-architecture-v0.7-to-v0.8.diff` (regenerated)

## I. Confirmation

- SRS v0.3 unchanged (md5 `5e4b9ef1a8801af4d1f1cf4936ccf2d3`); requirements change register v1.1 unchanged (md5 `1d7d88fb29e7e70463fb5b90d49cda9a`).
- No approved or accepted file was modified: D1, D2 v0.6, D2 v0.7, D3 v0.7, D4 (all versions), governance report v0.4, ADR-0000 to ADR-0032 (including ADR-0027). Checked by modification time: only the files in §H changed after 22:40.
- No laptop file was touched. No git command, commit, push, merge, or pull request.
- No application code was written. No document was marked accepted.
