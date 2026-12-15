# Release checklist for v1.0

D7 §9.4 defines the checklist for every release. This page applies it to the first release, v1.0, and adds the one-time items that D7 §§5 to 8, D8 §2 and the SRS require before v1.0. Status as of 2026-12-15.

"Owner" marks a step that needs the production platform, which is not chosen yet (D7 §7 is provider-neutral). Nothing here deploys anything.

## 1. Before the release (one time, for v1.0)

| # | Item | Source | Status |
|---|---|---|---|
| 1 | All PRs for Tasks 2 to 16 merged into `main` | Phase 2 handoff | PRs #2 to #14 merged. #15 (breached-password list), #16 (Task 15) and #17 (Task 16) open, awaiting the owner. |
| 2 | Bundled breached-password list in the image; the app refuses to start without it | ADR-0029 item 7 | In PR #15. Checked locally: the image from `main` alone exits with `PFMS_BLOCKLIST_PATH: the breached-password file cannot be read`, so #15 must be merged before any release. |
| 3 | Concurrency suite green | D8 §6, ADR-0024 item 14 | Done, PR #17 (929 tests pass locally). |
| 4 | T-PERF-1 p95 targets met on 50,000 transactions | NFR-PERF-01, 02; D8 §2 | Pass on 2026-12-15 (slowest read p95 68 ms). See [task-16](task-16-concurrency-and-performance.md) §2. Run again on the production platform before go-live (owner). |
| 5 | T-IDX-1 query plans recorded | ADR-0003, D3 §9.2 | Done, [task-16-query-plans.md](task-16-query-plans.md). No index change needed. |
| 6 | Dependency audit clean | SEC-DEV-02 | CI job `audit` (pip-audit), green on every PR. |
| 7 | Image runs as non-root and refuses development settings in production | D7 §2, SEC-DEV-03 | CI job `image`, green. |
| 8 | Compose stack starts, migrates, and the API and Mailpit answer | D7 §4 | CI job `image`, step "Compose starts the stack" (PR #15). |
| 9 | Production secrets created in the platform secret store: JWT keys, rate-limit HMAC keys, database URL, SMTP credentials | D7 §8 | Owner. Never in the repository, the image, logs or CI. |
| 10 | Production settings: `PFMS_ENVIRONMENT=production`, `PFMS_TRUSTED_PROXIES` = the proxy's addresses only, CORS origins, SMTP host | D6 §13, D7 §7 | Owner. |
| 11 | Connection budget: containers × (pool size + max overflow) + 1 below `max_connections` | D7 §7 | Owner, once the container count is known. |
| 12 | TLS terminated at the proxy | SEC-DATA-01, D7 §7 | Owner. |
| 13 | Database backups configured on the platform | D7 §7 (DR-43, deferred) | Owner. The SRS sets no RPO or RTO. |

## 2. Every release (D7 §9.4)

| # | Step | How | v1.0 status |
|---|---|---|---|
| 1 | CI green on the commit | Every CI job on the release commit of `main` (lint, type check, tests, dependency audit, image build) | Check after #15 to #17 are merged. |
| 2 | Migration reviewed for the compatibility rule | D7 §5: expand first; drops and renames split over two releases | v1.0 has only `0001_initial_schema` and `0002_seed_system_categories` on an empty database, so no previous version needs to stay compatible. |
| 3 | Migration job succeeded | `alembic upgrade head` with the new image, as a one-off task, before the rollout | Owner, at release. |
| 4 | Rollout healthy | `/health/ready` returns 200 on every new container | Owner, at release. |
| 5 | Smoke test | Sign in with a test account and make one read (for example `GET /api/v1/accounts`) | Owner, at release. |

## 3. Rollback

From D7 §5: redeploy the previous image. A schema rollback in production is a new forward migration; `alembic downgrade` is for development only. For v1.0 there is no previous image, so a failed first release is rolled back by stopping the containers and fixing forward.
