# D7: Deployment and Operations View

| Field | Value |
|---|---|
| Document | Deployment, environments, migrations, health, CI/CD and operator procedures |
| Phase | 2: System Architecture, deliverable D7 |
| Version | 0.1 r1 |
| Status | **Approved** by the owner on 2026-12-14 (decision register DR-45). Owner choices are in the architecture decision register (DR-nn). |
| Date | 2026-12-13 |
| Baseline | SRS v0.3; D1 v0.2; D2 v0.7 r2; D5 v0.1 r1 and D6 v0.1 r3 (Proposed); ADR-0002, 0005, 0011, 0012, 0014, 0023 |
| Author | Eyad Mohamed Hosni (owner), drafted with Claude |

---

## 1. Purpose and scope

D7 makes NFR-DEP-01 to 04, SEC-DEV-01 to 03, NFR-TST-04 and SRS §9.2 items 3, 4 and 6 concrete. It also contains the operator procedures that ADR-0005 rule 32 and ADR-0023 item 7 assign to D7. Choosing a hosting provider and an email provider is out of scope (SRS §8.2); the production view is provider-neutral.

---

## 2. Container image (ADR-0012, NFR-DEP-01, SEC-DEV-03)

`Dockerfile`, multi-stage:

| Stage | Base | Does |
|---|---|---|
| `builder` | `python:3.12-slim` | Installs `uv` (pinned version); `uv sync --frozen --no-dev` into `/opt/venv` from `pyproject.toml` and `uv.lock` (ADR-0014). |
| `runtime` | `python:3.12-slim` | Copies `/opt/venv` and `app/`, `alembic/`, `alembic.ini`; creates user `pfms` (UID 10001, no shell, no home write); `USER pfms`; no compilers, no `uv`, no test files. |

- Base images are pinned by digest in the Dockerfile and updated by pull request (SEC-DEV-01).
- `ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1`.
- `EXPOSE 8000`.
- `HEALTHCHECK CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=2).status == 200 else 1)"` (the slim image has no curl).
- Default command (one process per container, ADR-0012):

  ```
  uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000
          --no-proxy-headers --no-access-log --no-server-header
  ```

  Proxy headers are applied by `core.http` with `PFMS_TRUSTED_PROXIES` (D6 §3.6), so Uvicorn's own handling is off. Uvicorn's access log is off because the application writes its own redacted access event (D6 §7).
- The same image runs in development, test and production; only environment variables differ (NFR-DEP-03).
- `.dockerignore` excludes `.git`, `.env`, tests, caches and docs.

---

## 3. Environments

| Environment | Where | Email | Database | Proxy | Differences |
|---|---|---|---|---|---|
| `development` | Docker Compose on a laptop | SMTP to Mailpit | Compose `db` | none; `PFMS_TRUSTED_PROXIES=127.0.0.1` | Development keys from `compose.yaml` |
| `test` | CI and local `pytest` | `memory` | PostgreSQL 16 service container or Compose `db` | none | Fixed clock in tests (D8) |
| `production` | Any container platform | SMTP to the operator's provider | Managed or self-run PostgreSQL 16 | TLS-terminating proxy or platform load balancer; `PFMS_TRUSTED_PROXIES` = its addresses | Production refusals (D6 §2.3); HSTS |

---

## 4. Docker Compose (NFR-DEP-02, SRS §9.2 item 4)

`compose.yaml` services:

| Service | Image | Purpose | Key settings |
|---|---|---|---|
| `db` | `postgres:16` (pinned digest) | Database | Named volume `pgdata`; healthcheck `pg_isready -U pfms`; port 5432 published to `127.0.0.1` only |
| `migrate` | the application image | One-off `alembic upgrade head` | `depends_on: db: condition: service_healthy`; exits 0 |
| `api` | the application image | API | `depends_on: migrate: condition: service_completed_successfully`; port `127.0.0.1:8000:8000`; `PFMS_ENVIRONMENT=development` |
| `mailpit` | `axllent/mailpit` (pinned) | Development mail catcher (FR-AUTH-11) | SMTP 1025 internal; web UI on `127.0.0.1:8025` |

- `docker compose up` on a clean machine builds the image, starts PostgreSQL, applies migrations to the empty database, then starts the API and Mailpit, with no `.env` file needed. The development keys are written in `compose.yaml` and are in the production refusal list (D6 §2.3).
- A developer may override any value with a local, git-ignored `.env`.
- The `migrate` service exists so that "one command" also applies migrations; it is the same explicit migration command as production (section 5), not migration at application startup (ADR-0012).

---

## 5. Database migrations (ADR-0012, NFR-DEP-04, NFR-REL-04)

**Release order (production):**

1. Build and push the image (tag = git commit SHA).
2. Run the migration job with the **new** image: `alembic upgrade head`, as a one-off task with the production database URL. Stop if it fails.
3. Roll out the new API containers; the platform routes traffic only to containers whose `/health/ready` returns 200.
4. Old containers drain and stop.

**Compatibility rule.** Because old containers still run between steps 2 and 4, a migration must be compatible with the previous application version (expand, then contract in a later release). Destructive changes (drop or rename) are split across two releases.

**Rollback.** Application rollback = redeploy the previous image, which the expand-first rule keeps compatible. Schema rollback in production = a new forward migration. `alembic downgrade` is for development only.

**Checks in CI (section 6):** `alembic upgrade head` on an empty database; `alembic check` (models and migrations agree); the D3 schema guard test.

---

## 6. CI pipeline (ADR-0014, NFR-TST-04, SEC-DEV-01, 02, SRS §9.2 item 3)

One GitHub Actions workflow, `.github/workflows/ci.yml`, on every push and pull request. Jobs run in the ADR-0014 order; a failure stops the pipeline.

| # | Job | Commands | Gate |
|---|---|---|---|
| 1 | Lint and format | `uv run ruff check .`; `uv run ruff format --check .` | zero findings |
| 2 | Type check | `uv run mypy app` (strict mode) | zero errors (NFR-MNT-02) |
| 3 | Tests | PostgreSQL 16 service container; `uv run alembic upgrade head`; `uv run pytest --cov=app --cov-fail-under=85` running every group of D8 | all pass; line coverage ≥ 85 % (NFR-TST-03) |
| 4 | Dependency audit | `uv export --frozen --no-hashes > requirements.txt`; `uv run pip-audit -r requirements.txt` | no known vulnerability of high severity (SRS §9.2 item 6); lower severities reported |
| 5 | Static security | `uv run ruff check --select S .` (the Bandit rule set, ADR-0014 stage 5) | zero findings (SEC-DEV-02) |
| 6 | Image build | `docker build`; run the image with `PFMS_ENVIRONMENT=production` and missing secrets and assert it **refuses to start** (smoke test of D6 §2.3) | build succeeds; refusal observed |

Additional steps inside job 3: export `openapi.json` as a build artifact (D5 §7) and run the contract test T-API-1.

**Quality gates for `main`:** jobs 1 to 6 green; pull requests required (NFR-MNT-05); no direct pushes. Secret scanning is enabled in the repository settings (SRS §9.2 item 6).

**Not in v1.0 CI:** performance tests (run before release, D8 §7), image vulnerability scanning beyond `pip-audit` (DR-41, deferred), deployment automation (provider not chosen).

---

## 7. Production topology (provider-neutral)

```mermaid
flowchart LR
    client["Client"] -- HTTPS --> proxy["TLS proxy / load balancer<br/>(terminates TLS, SEC-DATA-01)"]
    proxy -- "HTTP, X-Forwarded-For/Proto" --> api1["api container 1"]
    proxy --> api2["api container N"]
    api1 --> pg[("PostgreSQL 16")]
    api2 --> pg
    api1 -- SMTP --> smtp["Email provider"]
    job["migration job<br/>(same image)"] --> pg
```

- The API is stateless (NFR-PERF-04); scale by adding containers (ADR-0012).
- `PFMS_TRUSTED_PROXIES` lists only the proxy's addresses, so a client cannot spoof its address for `reset_complete_ip` (ADR-0023 item 13, D6 §3.6).
- Connection budget: containers × (`PFMS_DB_POOL_SIZE` + `PFMS_DB_MAX_OVERFLOW`) + 1 per migration job must stay below the database's `max_connections`.
- Readiness drives routing; liveness drives restarts (D6 §10).
- Logs go to stdout and are collected by the platform (NFR-OBS-01). Metrics, tracing and alerting are not required by the SRS and are deferred (DR-42).
- Database backups and restore are an operator responsibility of the chosen platform; the SRS sets no RPO or RTO (DR-43, deferred).

---

## 8. Secrets (SEC-DATA-02, ADR-0005 rules 27–28, ADR-0023 item 3)

| Secret | Where it lives | Rotation |
|---|---|---|
| JWT signing keys | Platform secret store → `PFMS_JWT_*` | Section 9.1 |
| Rate-limit HMAC keys | Platform secret store → `PFMS_RL_KEY_*` | Section 9.2 |
| Database URL (password) | Platform secret store | Section 9.3 |
| SMTP credentials | Platform secret store | Provider procedure, then redeploy |

Never in the repository, the image, logs or CI output. CI uses only throw-away test values defined in the workflow.

---

## 9. Operator procedures

### 9.1 JWT key rotation (ADR-0005 rules 29–31)

**Planned**

1. Generate a new key (`python -c "import secrets; print(secrets.token_urlsafe(48))"`) and a new `kid`.
2. Set it as `PFMS_JWT_CURRENT_*`; move the old key into `PFMS_JWT_PREVIOUS_KEYS`. Deploy. Record the time.
3. Wait at least 15 minutes plus the leeway (30 s).
4. Remove the old key from `PFMS_JWT_PREVIOUS_KEYS`. Deploy.

**Emergency (key leaked)**

1. Replace the current key; remove the old one; deploy once. All access tokens become invalid; clients refresh.
2. If refresh tokens may also be exposed, revoke all families: `UPDATE token_families SET revoked_at = now() WHERE revoked_at IS NULL;` run as a reviewed one-off SQL task.

### 9.2 Rate-limit HMAC key rotation (ADR-0023 item 7)

**Planned**

1. Precondition: no previous key is configured (startup enforces this).
2. Move the current key and version to `PFMS_RL_KEY_PREVIOUS_*`; set a new current key with a higher version. Deploy. **Record the deployment time T.**
3. Compute the overlap period = longest configured window over the four scopes + grace (defaults: 3600 s + 60 s). Earliest removal time = T + overlap.
4. After that time, remove `PFMS_RL_KEY_PREVIOUS_*` and deploy. Only now may another planned rotation start.

**Emergency.** Replace the current key and drop any previous key in one deploy. Current-window counts restart (accepted, ADR-0023 item 7).

### 9.3 Database password rotation

Create the new password, update the secret, redeploy API and migration job definitions, then revoke the old password.

### 9.4 Release checklist

1. CI green on the commit.
2. Migration reviewed for the compatibility rule (section 5).
3. Migration job succeeded.
4. Rollout healthy (`/health/ready`).
5. Smoke test: sign-in and one read with a test account.

---

## 10. Tests and checks (inputs to D8)

| ID | Check |
|---|---|
| T-DEP-1 | On a clean machine, `docker compose up` brings `api` to healthy, `/health/ready` 200, Mailpit UI reachable, and the migration service exited 0 (SRS §9.2 item 4). Run manually before release and documented in the README. |
| T-DEP-2 | The image runs as a non-root user (`id -u` ≠ 0) and contains no compiler (SEC-DEV-03). |
| T-DEP-3 | CI job 6 refusal smoke test. |
| T-DEP-4 | Migration from empty database, `alembic check`, schema guard (CI job 3). |

---

## 11. Revision history

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-13 | First draft. Proposed. |
| 0.1 r1 | 2026-12-13 | Baseline: D5 reference updated to v0.1 r1 and D6 to v0.1 r3. No other change. Proposed. |
