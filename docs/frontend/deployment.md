# Frontend deployment (Render static site)

The frontend is a static build (`frontend/dist`) served by a Render **static site**, which is
free and served over HTTPS. It is defined as `pfms-web` in [`render.yaml`](../../render.yaml).

## Settings (mirrored in render.yaml)

| Setting | Value |
|---|---|
| Root directory | `frontend` |
| Build | `npm ci && npm run build` |
| Publish path | `./dist` |
| Build filter | Only changes under `frontend/**` rebuild it |
| SPA routing | Rewrite `/*` to `/index.html` |
| `VITE_API_BASE_URL` | `https://pfms-api-2kev.onrender.com` |
| `VITE_RESET_EMAIL_DISABLED` | `true` (the demo API sends no email) |
| Headers | CSP (`connect-src` allows the API origin), nosniff, no-referrer, Permissions-Policy, HSTS, long cache for hashed `/assets/*` |

The API service gains `PFMS_CORS_ORIGINS=https://pfms-web.onrender.com`. The CSP was checked
against the production build with the header applied: no violations on sign-in, overview,
reports, transactions, budgets and dialogs.

## How to create it (by hand, not by Blueprint sync)

The live `pfms-api` and `pfms-db` were created in the dashboard, not from a Blueprint, so
`render.yaml` is a description of them, not something Render manages. **Do not sync a
Blueprint from `render.yaml`**: Render would treat its resources as new, and its `databases`
entry could try to create a second `pfms-db`. Create the static site by hand instead; this
never touches `pfms-db`.

1. Merge the PR into `main`.
2. **New → Static Site**, repository `personal-finance-management-system`, branch `main`.
   Root directory `frontend`, build command `npm ci && npm run build`, publish directory
   `dist`, name `pfms-web`. Static sites are free; confirm no paid plan is selected.
3. Environment: `VITE_API_BASE_URL=https://pfms-api-2kev.onrender.com`,
   `VITE_RESET_EMAIL_DISABLED=true`, `NODE_VERSION=22`.
4. **Redirects/Rewrites**: rewrite `/*` to `/index.html`.
5. **Headers**: add the headers listed in `render.yaml` under `pfms-web` (CSP and the rest).
6. On `pfms-api`, add the environment variable `PFMS_CORS_ORIGINS` set to the static site's
   exact URL (for example `https://pfms-web.onrender.com`, no trailing slash). Saving it
   redeploys the API; the database is not affected.
7. Open the site, register a throwaway user with dummy data, run through the main pages, and
   delete the user from Settings.
