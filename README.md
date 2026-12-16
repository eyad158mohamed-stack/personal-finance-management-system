# Personal Finance Management System (PFMS)

An API and web app for tracking personal money: accounts, income and expenses, transfers
between accounts, monthly budgets and reports. The backend is built with Python 3.12, FastAPI,
PostgreSQL 16, SQLAlchemy 2, Pydantic 2, Alembic, Pytest and Docker, as a modular monolith
(ADR-0001). The browser client in [`frontend/`](frontend) uses React, TypeScript, Vite and
Tailwind CSS.

**Status:** v1 feature-complete. All build tasks are merged and CI is green. The production
release steps that need a paid platform are listed in the
[release checklist](docs/implementation/release-checklist.md).

**Live demo** (Render free tier, dummy data only; the first request after idling takes about a
minute):

- Website: https://pfms-web-xoze.onrender.com
- API docs: https://pfms-api-2kev.onrender.com/docs

See [docs/deployment/render.md](docs/deployment/render.md).

## Features

- Registration, sign-in with short-lived JWT access tokens and rotating refresh tokens (reuse
  detection), sign-out, password change and reset, account deletion, rate limits.
- Accounts in several currencies with exact decimal balances kept in a ledger.
- System and personal categories; income and expense transactions; transfers.
- Monthly budgets with progress, and copying budgets to a new month.
- Reports: summary, spending by category, monthly trend, balances and a dashboard.
- Every user sees only their own data.
- Web app: sign-in and registration, an overview dashboard, accounts, transactions, transfers,
  budgets, reports with charts, settings, and light and dark themes. It is responsive down to
  phone width and scores 100 on Lighthouse accessibility.

## Run it locally

Requires Docker.

```powershell
docker compose up --build
```

This starts PostgreSQL, runs the migrations once, then serves the API on
http://127.0.0.1:8000 (docs at `/docs`) and a mail catcher for reset emails on
http://127.0.0.1:8025. Settings are `PFMS_*` environment variables; see
[.env.example](.env.example).

To run the web app against it (Node 20.19+):

```powershell
cd frontend; npm ci; npm run dev
```

Then open http://127.0.0.1:5173. See [docs/frontend/](docs/frontend/README.md).

## Tests

Requires [uv](https://docs.astral.sh/uv/) and the Compose database.

```powershell
docker compose up -d db
uv sync
$env:PFMS_TEST_DATABASE_URL = "postgresql+psycopg://pfms:pfms_dev_only@127.0.0.1:5432/pfms"
uv run pytest
```

```powershell
uv run ruff check .
```

```powershell
uv run mypy app alembic
```

Backend: 945 tests with 98% branch coverage (the CI gate is 85%). Frontend: 57 unit and
integration tests and a Playwright end-to-end journey.

CI runs lint, type checks, the full suite on PostgreSQL 16 with a coverage gate, a dependency
audit and an image build on every pull request. A separate Frontend workflow runs the web
app's typecheck, lint, unit tests, build, `npm audit` and a Playwright journey against the
Compose stack; see [docs/frontend/](docs/frontend/README.md#testing).

## Backups

The free demo database has no Render backups and expires on 2027-01-14.
[`scripts/backup-db.ps1`](scripts/backup-db.ps1) takes and restores `pg_dump` backups through
Docker. See [Backups (free)](docs/deployment/render.md#backups-free).

## Documentation

| | |
|---|---|
| Requirements | [docs/requirements.md](docs/requirements.md) |
| Architecture (D1–D9) | [docs/architecture/](docs/architecture/01-overview.md) |
| API design | [docs/architecture/05-api-design.md](docs/architecture/05-api-design.md) |
| Decisions (ADRs) | [docs/adr/](docs/adr/) |
| Build tasks and progress | [docs/implementation/](docs/implementation/PROGRESS.md) |
| Release checklist | [docs/implementation/release-checklist.md](docs/implementation/release-checklist.md) |
| Demo deployment | [docs/deployment/render.md](docs/deployment/render.md) |
| Frontend (setup, API integration, security, audits) | [docs/frontend/](docs/frontend/README.md) |

## Licence

See [LICENSE](LICENSE). Third-party data: [docs/third-party-notices.md](docs/third-party-notices.md).
