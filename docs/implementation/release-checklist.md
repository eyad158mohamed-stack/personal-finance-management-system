# Release checklist for v1.0

D7 §9.4 defines the checklist for every release. This page applies it to the first release, v1.0, and adds the one-time items that D7 §§5 to 8, D8 §2 and the SRS require before v1.0. Status as of 2026-12-15, after the post-merge audit of `main` at 3d6347f (PR #18).

"Owner" marks a step that needs the production platform, which is not chosen yet (D7 §7 is provider-neutral). Render's free tier was chosen for a **demo only** (section 4); it is not the production platform and does not complete any production item below.

## 1. Before the release (one time, for v1.0)

| # | Item | Source | Status |
|---|---|---|---|
| 1 | All PRs for Tasks 2 to 16 merged into `main` | Phase 2 handoff | Done. PRs #2 to #17 merged, and #18 (Render demo, outside the task plan) merged as 3d6347f. No open PRs. Checked on GitHub on 2026-12-15. |
| 2 | Bundled breached-password list in the image; the app refuses to start without it | ADR-0029 item 7 | Done, merged in PR #15 (SecLists, 10,908 lines). The image starts with it: CI job `image` and the Render demo both run it. |
| 3 | Concurrency suite green | D8 §6, ADR-0024 item 14 | Done, merged in PR #17. On 3d6347f CI ran 945 tests, all passed, branch coverage 98.46%. |
| 4 | T-PERF-1 p95 targets met on 50,000 transactions | NFR-PERF-01, 02; D8 §2 | Pass on 2026-12-15 (slowest read p95 68 ms). See [task-16](task-16-concurrency-and-performance.md) §2. Run again on the production platform before go-live (owner). |
| 5 | T-IDX-1 query plans recorded | ADR-0003, D3 §9.2 | Done, [task-16-query-plans.md](task-16-query-plans.md). No index change needed. |
| 6 | Dependency audit clean | SEC-DEV-02 | CI job `audit` (pip-audit): "No known vulnerabilities found" on 3d6347f. |
| 7 | Image runs as non-root and refuses development settings in production | D7 §2, SEC-DEV-03 | CI job `image`, green on 3d6347f. |
| 8 | Compose stack starts, migrates, and the API and Mailpit answer | D7 §4 | Done. CI job `image`, step "Compose starts the stack and the API is ready", green on 3d6347f. |
| 9 | Production secrets created in the platform secret store: JWT keys, rate-limit HMAC keys, database URL, SMTP credentials | D7 §8 | Owner. Never in the repository, the image, logs or CI. |
| 10 | Production settings: `PFMS_ENVIRONMENT=production`, `PFMS_TRUSTED_PROXIES` = the proxy's addresses only, CORS origins, SMTP host | D6 §13, D7 §7 | Owner. |
| 11 | Connection budget: containers × (pool size + max overflow) + 1 below `max_connections` | D7 §7 | Owner, once the container count is known. |
| 12 | TLS terminated at the proxy | SEC-DATA-01, D7 §7 | Owner. |
| 13 | Database backups configured on the platform | D7 §7 (DR-43, deferred) | Owner. The SRS sets no RPO or RTO. Until then, [`scripts/backup-db.ps1`](../../scripts/backup-db.ps1) takes and restores `pg_dump` backups for free from a developer machine (manual, not scheduled). |

## 2. Every release (D7 §9.4)

| # | Step | How | v1.0 status |
|---|---|---|---|
| 1 | CI green on the commit | Every CI job on the release commit of `main` (lint, type check, tests, dependency audit, image build) | Green on the current `main` (3d6347f, run 49555772908): lint and format, type check (strict mypy), PostgreSQL 16 tests with the 85% coverage gate, dependency audit, image build and Compose. Check again on the actual release commit. |
| 2 | Migration reviewed for the compatibility rule | D7 §5: expand first; drops and renames split over two releases | v1.0 has only `0001_initial_schema` and `0002_seed_system_categories` on an empty database, so no previous version needs to stay compatible. |
| 3 | Migration job succeeded | `alembic upgrade head` with the new image, as a one-off task, before the rollout | Owner, at release. |
| 4 | Rollout healthy | `/health/ready` returns 200 on every new container | Owner, at release. |
| 5 | Smoke test | Sign in with a test account and make one read (for example `GET /api/v1/accounts`) | Owner, at release. |

## 3. Rollback

From D7 §5: redeploy the previous image. A schema rollback in production is a new forward migration; `alembic downgrade` is for development only. For v1.0 there is no previous image, so a failed first release is rolled back by stopping the containers and fixing forward.

## 4. Free demo deployment (not a release)

Render's free tier hosts a demo with dummy data: [docs/deployment/render.md](../deployment/render.md). Checked on 2026-12-15:

- Web service `pfms-api` (Docker, Free, Frankfurt) deploys from `main`; the live deploy is 3d6347f. Health check path `/health/ready`.
- Database `pfms-db` (PostgreSQL 16.16, Free, Frankfurt) is available. It expires on 2027-01-14 and Render keeps no backups; [render.md, Backups (free)](../deployment/render.md#backups-free) covers manual backups and the move to a new free database.
- `/health/live` and `/health/ready` (database ok) return 200; Swagger UI at `/docs` loads.
- A 73-check smoke test with disposable users passed (registration, sign-in, refresh, sign-out, accounts, categories, income, expense, transfer, budget, reports, dashboard, user isolation, account deletion). Both test users were deleted and can no longer sign in.

The demo does not satisfy items 9 to 13 of section 1. It runs with `PFMS_ENVIRONMENT=development`, so the production-only checks are off: no HSTS header, no SMTP (reset emails are not sent), and the development-key and Argon2-floor guards do not run. `PFMS_TRUSTED_PROXIES=10.0.0.0/8` is not verified against Render's proxy addresses. The JWT and rate-limit keys were generated by Render for the demo and must not be reused in production.

## 5. Free follow-ups, 2026-12-16

The owner asked for every remaining item that costs nothing. Done:

- Web frontend live as a free static site, https://pfms-web-xoze.onrender.com (PR #20, PR #21), with
  CSP and security headers, HTTPS (Render's TLS and HSTS), and `PFMS_CORS_ORIGINS` on the API set to
  that one origin. A live journey with a disposable user passed and the user was deleted.
- Secrets on the demo: the JWT and rate-limit keys are random values generated by Render, held only
  in Render's environment settings, and never in the repository, the image, logs or CI. Nothing
  further is free to do here; production keys belong to the production platform (item 9).
- Backups: `scripts/backup-db.ps1` (free, manual) with a tested backup and restore, and the steps
  to move to a new free database before 2027-01-14.

Not done, because each needs money, a new account or the production platform:

| Item | Needs |
|---|---|
| Production platform and its secret store, TLS and proxy addresses (items 9, 10, 12) | Choosing and paying for a production host |
| `PFMS_ENVIRONMENT=production` and real password-reset emails | An SMTP provider account and its credentials (some have free tiers, but the owner has to sign up and enter the credentials) |
| Scheduled, platform-managed backups (item 13) | A paid Render database (or another paid host) |
| A database that does not expire | A paid Render database |
| T-PERF-1 rerun on production (item 4) | The production platform |
| No cold start on the API | A paid Render instance |
