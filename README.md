# Personal Finance Management System (PFMS)

An API and web app for tracking personal money: accounts, income and expenses, transfers
between accounts, monthly budgets and reports. The backend is built with Python 3.12, FastAPI,
PostgreSQL 16, SQLAlchemy 2, Pydantic 2, Alembic, Pytest and Docker, as a modular monolith
(ADR-0001). The browser client in [`frontend/`](frontend) uses React, TypeScript, Vite and
Tailwind CSS.

**Live demo:** https://pfms-api-2kev.onrender.com/docs (Render free tier, dummy data only; the
first request after idling takes about a minute). See
[docs/deployment/render.md](docs/deployment/render.md).

## Features

- Registration, sign-in with short-lived JWT access tokens and rotating refresh tokens (reuse
  detection), sign-out, password change and reset, account deletion, rate limits.
- Accounts in several currencies with exact decimal balances kept in a ledger.
- System and personal categories; income and expense transactions; transfers.
- Monthly budgets with progress, and copying budgets to a new month.
- Reports: summary, spending by category, monthly trend, balances and a dashboard.
- Every user sees only their own data.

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

CI runs lint, type checks, the full suite on PostgreSQL 16 with a coverage gate, a dependency
audit and an image build on every pull request. A separate Frontend workflow runs the web
app's typecheck, lint, unit tests, build, `npm audit` and a Playwright journey against the
Compose stack; see [docs/frontend/](docs/frontend/README.md#testing).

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
