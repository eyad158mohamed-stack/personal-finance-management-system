# Frontend deployment (Render static site)

The frontend is a static build (`frontend/dist`) served by a Render **static site**, which is
free and served over HTTPS. It is defined as `pfms-web` in [`render.yaml`](../../render.yaml).

## What the blueprint sets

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

## Steps for the owner

Creating the static site is free, but it is a new Render resource, so it is left to you.

1. Merge the PR into `main`.
2. In the Render dashboard, open the Blueprint and sync it (or **New → Static Site** with the
   settings above). Confirm the plan shows as free; no payment is needed for static sites.
3. If Render gives the site a different URL than `https://pfms-web.onrender.com`, update
   `PFMS_CORS_ORIGINS` on `pfms-api` to that exact origin (scheme and host, no trailing slash).
4. Open the site, register a throwaway user with dummy data, and check the overview loads.

The existing API service and database are not recreated; the blueprint only adds one variable
to the API and one new static site.
