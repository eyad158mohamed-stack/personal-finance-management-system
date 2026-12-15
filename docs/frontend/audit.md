# Frontend audit report

All audits ran against the local Compose stack with disposable `@example.com` users and dummy
data. Nothing ran against the live demo database.

## Visual audit

Screenshots of every page (and the sign-in, register and new-account dialog screens) at
1440, 1280, 1024, 768, 390 and 375 px, dark and light themes, with horizontal-overflow and
console-error checks.

| Round | Found | Result |
|---|---|---|
| 1 (1440, 390) | Mobile overview headline cut off the net figure; sidebar background stopped at the fold; tall filter panel on mobile; a reload during a token refresh signed the user out; a `Slot` crash on link buttons | All fixed |
| 2 (1280, 1024, 768, 375; light theme; dialogs) | Type filter label clipped at 1024 px | Fixed. No overflow and no console errors at any width |

## Accessibility

Lighthouse (snapshot of the built app, signed in) before → after fixes:

| Page | Accessibility | Best practices | SEO |
|---|---|---|---|
| Sign in (mobile) | 100 | 100 | 91 → 100 |
| Overview | 93 → 100 | 100 | 80 → 100 |
| Transactions | 100 | 100 | 100 |
| Reports | 100 | 100 | 100 |

Fixed: unnamed budget progress bars, subtle text below 4.5:1 contrast in both themes, labels
that did not match visible text, missing `robots.txt`. Built in throughout: skip link,
landmarks, visible focus rings, labelled inputs with `aria-describedby` errors, alerts for form
errors, `role="status"` skeletons, keyboard-operable Radix menus and dialogs, charts with text
labels and a "Show as table" alternative, and `prefers-reduced-motion` support.

## Performance

Production build: entry chunk 687 kB (215 kB gzipped), Recharts chunk 419 kB (119 kB gzipped,
loaded only by the overview and reports), each page 1–14 kB, CSS 42 kB (9 kB gzipped). Fonts
are self-hosted woff2. Pages are code-split and lists page on the server. Queries are cached
for 30 s and only re-fetched when a write invalidates them.

## Security

- `npm audit`: 0 vulnerabilities.
- Strict CSP verified against the build with no violations.
- See [security.md](security.md) for the token storage decision and session handling.

## Defect list

| # | Severity | Defect | Status |
|---|---|---|---|
| 1 | High | A reload during a token refresh lost the rotated refresh token; the next refresh counted as reuse and the API revoked the session | Fixed: access token kept per tab and reused while fresh |
| 2 | High | Link-styled buttons crashed (`Slot` received two children) | Fixed; router error boundary added |
| 3 | Medium | A transaction or transfer form opened before accounts loaded had no account selected and failed validation | Fixed: forms wait for lookups (test added) |
| 4 | Medium | Mobile overview headline overflowed | Fixed |
| 5 | Medium | Accessibility findings (progress bar names, contrast, label mismatch) | Fixed |
| 6 | Medium | Local reset emails had a token but no link | Fixed: `PFMS_PASSWORD_RESET_URL` in `compose.yaml` |
| 7 | Medium | Delete-account confirm button was enabled before the confirmation was typed | Fixed: disabled until email and password are entered |
| 8 | Low | Clipped filter label at 1024 px | Fixed |
| 9 | Medium | Entry bundle 215 kB gzipped (React, router, Query, Zod, Radix) | Open: acceptable for an authenticated SPA; next step is lazy-loading the auth pages or Zod Mini |
| 10 | Medium | Tokens in `sessionStorage` are readable by any injected script | Accepted with CSP mitigation; full fix needs an httpOnly-cookie refresh flow in the API |
| 11 | Low | Unit coverage 42 % of lines (pages are covered by the E2E journey) | Open: CI enforces a 40 % floor |
| 12 | Low | Currency list duplicated in client config | Open: needs a small API endpoint |

No Critical or High defects are open.
