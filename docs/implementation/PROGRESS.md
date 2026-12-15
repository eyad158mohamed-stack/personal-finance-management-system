# Phase 3 implementation progress

The single place to see where Phase 3 stands and how to continue it in a new session. Each task
has its own record in this folder (`task-NN-*.md`) with design sources, tests and audit findings.

## Status

| Task | Scope | Branch | PR | State |
|---|---|---|---|---|
| 2 | Project skeleton | `feat/task-02-skeleton` | #1 | Merged |
| 3 | Core infrastructure | `feat/task-03-core-infrastructure` | #2 | Merged (13a0563) |
| 4 | Core utilities: currency, clock, money, ISO data | `feat/task-04-core-utilities` | #3 (into `main`) | Merged 2026-12-15 |
| 5 | Database schema and seed (Alembic) | `feat/task-05-schema` | into `feat/task-04-core-utilities` | Merged 2026-12-15 |
| 6 | Accounts, with token verification and `current_user` | `feat/task-06-accounts` | into `feat/task-05-schema` | Merged 2026-12-15 |
| 7 | Registration and profile, password policy, Argon2id | `feat/task-07-registration` | into `feat/task-06-accounts` | Merged 2026-12-15 |
| 8 | Sign-in, refresh, sign-out, password change | `feat/task-08-sign-in` | into `feat/task-07-registration` | Merged 2026-12-15 |
| 9 | Rate limits, password reset, account deletion | `feat/task-09-rate-limits-reset` | into `feat/task-08-sign-in` | Merged 2026-12-15 |
| 10 | Categories, reassignment on delete | `feat/task-10-categories` | into `feat/task-09-rate-limits-reset` | Merged 2026-12-15 |
| 11 | Transactions | `feat/task-11-transactions` | into `feat/task-10-categories` | Merged 2026-12-15 |
| 12 | Transfers | `feat/task-12-transfers` | into `feat/task-11-transactions` | Merged 2026-12-15 |
| 13 | Budgets, budget copy (ADR-0035) | `feat/task-13-budgets` | into `feat/task-12-transfers` | Merged 2026-12-15 |
| 14 | Reports and dashboard | `feat/task-14-reports` | into `feat/task-13-budgets` | Merged 2026-12-15 |
| Audit | Acceptance audit: CI jobs 4 and 6, acceptance tests, traceability, final report | `chore/acceptance-audit` | into `feat/task-14-reports` | Merged 2026-12-15 |
| List | Breached-password list, Compose smoke test in CI | `feat/breached-password-list` | #15 | Merged 2026-12-15 |
| 15 | Should items: currency suggestion E-02 (budget copy done in 13) | `feat/task-15-currency-suggestion` | #16 | Merged 2026-12-15 |
| 16 | Concurrency suite, performance check, release checklist | `feat/task-16-concurrency` | #17 | Merged 2026-12-15 |
| Demo | Render free-tier demo: blueprint, platform database URLs, deployment guide | `claude/project-thread-j9bqni` | #18 | Merged 2026-12-15 (3d6347f) |

All Phase 3 tasks are merged, and the Render free demo is live from `main` ([deployment guide](../deployment/render.md)). The final audit is in `final-delivery-report.md` (with its Tasks 15 and 16 addendum) and `traceability.md`. What is left before v1.0 is the owner's part of [`release-checklist.md`](release-checklist.md).

## Branch strategy

Each task branches from the previous task's branch, and its PR targets that branch, so every
PR shows only its own diff. When the owner merges a PR into `main`, the next PR is retargeted
to `main`. No PR is merged without the owner's explicit approval.

## Owner decisions

| Date | Decision | Source |
|---|---|---|
| 2026-12-14 | All register recommendations accepted for DR-02, DR-04, DR-05, DR-06, DR-07, DR-09, DR-10, DR-11, DR-12, DR-32 and DR-35 ("accept all recommendations"). | Project chat reply |
| 2026-12-15 | "do all left": download the SecLists breached-password list, merge PRs #3 to #14 in order, then Tasks 15 and 16. | Project chat reply |
| 2026-12-15 | "check everything and merge everything left if all is complete": PRs #15, #16 and #17 merged in order after CI. | Project chat reply |
| 2026-12-15 | Deploy a demo to Render's free tier with dummy data only; PR #18 merged with the owner's approval. | Project chat reply |
| 2026-12-15 | DR-08 budget copy: "do what you see better". Built in Task 13 and recorded as ADR-0035. | Project chat reply |

## Open owner notes


- Task 5 finding F-5: D3 §7.2's claim that `RESTRICT` keys break user deletion does not hold on PostgreSQL 16.16 for the T-DEL-1 data. The schema follows D3 (`NO ACTION`); only D3's wording is affected. D3 was not edited.

## How to run the checks locally

```
export UV_PYTHON=3.12
export PFMS_TEST_DATABASE_URL=postgresql+psycopg://pfms:pfms_dev_only@127.0.0.1:5432/pfms
docker compose up -d db
uv run ruff check . && uv run ruff format --check . && uv run mypy app tests
uv run pytest --cov=app --cov-branch --cov-fail-under=85
```

The test session migrates the test database itself (`alembic upgrade head`).
