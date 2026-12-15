# PFMS frontend

A browser client for the PFMS API, in [`frontend/`](../../frontend). It is a single-page app
built with React 19, strict TypeScript, Vite, Tailwind CSS 4, Radix UI primitives (shadcn/ui
style, owned in `src/components/ui`), Lucide icons, Recharts, React Router, TanStack Query,
React Hook Form and Zod.

| Document | What it covers |
|---|---|
| [integration-spec.md](integration-spec.md) | Every endpoint the client calls, errors, states and business rules |
| [security.md](security.md) | Token storage, session handling, CSP and what the client never does |
| [deployment.md](deployment.md) | Render static site, CORS, environment variables |
| [audit.md](audit.md) | Visual, accessibility, performance and security audits; defect list |

## Run it locally

Requires Node 20.19+ (22 recommended) and the Compose stack.

```powershell
docker compose up -d --build --wait api mailpit
```

```powershell
cd frontend; npm ci; npm run dev
```

Open http://127.0.0.1:5173. The dev server proxies `/api` and `/health` to the API on
http://127.0.0.1:8000, so no CORS setup is needed. Reset emails arrive in Mailpit at
http://127.0.0.1:8025 with a link back to the dev server.

## Environment variables

Read at build time (`import.meta.env`); they end up in the public bundle, so never put secrets
in them. See [`frontend/.env.example`](../../frontend/.env.example).

| Variable | Default | Meaning |
|---|---|---|
| `VITE_API_BASE_URL` | empty (same origin) | API origin for a deployed build, e.g. `https://pfms-api-2kev.onrender.com` |
| `VITE_SUPPORTED_CURRENCIES` | `EGP,USD,EUR,GBP,SAR,AED` | Currencies offered in selects; must match the API's `PFMS_CURRENCIES` (the API has no endpoint that lists them) |
| `VITE_RESET_EMAIL_DISABLED` | unset | `true` shows a notice that the server sends no reset email (the Render demo) |
| `PFMS_DEV_BACKEND` | `http://127.0.0.1:8000` | Dev and preview proxy target (not bundled) |

## Commands

Run inside `frontend/`.

| Command | Does |
|---|---|
| `npm run dev` | Dev server on port 5173 |
| `npm run build` | Typecheck and production build to `dist/` |
| `npm run preview` | Serve `dist/` on port 4173 with the same proxy |
| `npm run typecheck` / `lint` / `format:check` | Static checks |
| `npm test` / `npm run test:coverage` | Vitest unit, component and integration tests |
| `npm run e2e` | Playwright journey (needs the Compose stack; set `PW_CHANNEL=msedge` to use an installed Edge) |

## Architecture

```
src/
  app/          router, providers, app shell (sidebar, top bar, mobile bottom nav), route guards
  components/   shared UI: ui/ primitives, states, money, charts, dialogs
  features/     one folder per API module: api.ts (query hooks) + pages and forms
  lib/
    api/        fetch client, RFC 9457 error mapping, contract types
    auth/       token store and AuthProvider
    format/     money and dates (no floating point for amounts)
    query/      QueryClient, query keys, ledger invalidation
```

- **Server state** lives in TanStack Query only. Each feature's `api.ts` owns its keys and
  hooks. Any write that moves money invalidates accounts, transactions, transfers, budgets,
  reports and the dashboard together (`invalidateLedger`), so no screen shows stale balances.
- **The API is the source of truth for figures.** Balances, totals, budget spending and report
  shares are displayed as the API returns them, never recomputed in the browser. Amounts stay
  decimal strings end to end and are formatted with `Intl.NumberFormat` from the string.
- **Dates** use the user's time zone from the profile: "today", the default month and the
  future-date check all follow it, as the API does.
- **Forms** use React Hook Form with Zod schemas that mirror the API's rules (money pattern,
  future dates, password length). API field errors (`errors[].field`) are mapped back onto the
  matching inputs. Edits send only changed fields (ADR-0027).
- **Routing**: pages are lazy-loaded; Recharts loads only with the dashboard and reports.
- **Design**: dark-first charcoal surfaces with an emerald accent, and a light theme saved per
  device. Tokens are CSS variables in `src/index.css`.

## Testing

- `src/**/*.test.ts(x)`: Vitest with jsdom, React Testing Library and MSW. Covers money and date
  formatting, error mapping, the API client (refresh on 401, single-flight refresh, expired
  sessions, network errors), auth pages, route guards, the transaction, account and budget
  forms, dashboard states and query invalidation. Fixtures in `src/test/fixtures.ts` are dummy
  data used only by tests.
- `e2e/journey.spec.ts`: Playwright against the local Compose stack. It registers a disposable
  user, creates two accounts, an income, an expense, a transfer and a budget, checks the
  dashboard and reports, edits a transaction, signs out, checks that protected pages redirect,
  resets the password through Mailpit, signs in again and deletes the account.
- CI: [`.github/workflows/frontend.yml`](../../.github/workflows/frontend.yml) runs all of the
  above plus a build and `npm audit`.

## Limitations

- No currency list endpoint: the client's list must be kept in step with `PFMS_CURRENCIES`.
- The API reports no rate-limit headers before a 429, so the client can only react to one.
- The Render demo sends no email, so password reset cannot be completed there.
- Sessions are per browser tab (see [security.md](security.md)).
- The entry bundle is about 215 kB gzipped; see [audit.md](audit.md).
