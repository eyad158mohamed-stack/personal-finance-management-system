# Frontend security

## Token storage

The API issues a bearer access token (15 minutes) and a rotating refresh token (7 days) in
the response body. It has no cookie-based flow, so the client does not invent one.

Both tokens are kept in `sessionStorage` (key `pfms.session`):

- **Not `localStorage`.** Two tabs sharing one refresh token would refresh it concurrently; the
  API treats the second use as token reuse and revokes the whole session family. Per-tab
  storage avoids that, and closing the tab ends the session.
- **Not memory only.** A reload would lose the rotated refresh token mid-refresh and sign the
  user out. Keeping the access token too lets a reload reuse it while it is fresh instead of
  refreshing.
- **Refresh is single-flight**: concurrent 401s wait for one refresh.
- **The trade-off**: any script running in the page can read `sessionStorage`. The defence is
  to allow no injected script: a strict Content-Security-Policy (`script-src 'self'`, no inline
  scripts), no `dangerouslySetInnerHTML` (blocked by lint), React's escaping of all API text,
  and no third-party scripts. An httpOnly-cookie refresh flow would be stronger and needs an
  API change (a cookie-setting refresh endpoint with CSRF protection).

## Session handling

- On load the client restores the session from storage and loads `/users/me`; failures end the
  session cleanly. A network failure shows an offline state and keeps the tokens.
- Sign-out calls `/auth/sign-out`, then clears tokens and every cached query, so no previous
  user's data stays in memory. Sign-in also clears the cache first.
- Changing the password signs out locally, because the API revokes all sessions.
- Protected routes redirect to sign-in; guest pages redirect signed-in users home.

## Other measures

- Reset tokens are read from the URL fragment (never sent to a server by the browser) and
  removed from the address bar immediately. `Referrer-Policy: no-referrer` everywhere.
- The client never logs tokens or financial data and has no analytics.
- Sign-in shows one message for every credential failure, matching the API's design.
- Requests use `credentials: "omit"` and `cache: "no-store"`.
- Production headers (see [deployment.md](deployment.md)): CSP, `X-Content-Type-Options`,
  `Referrer-Policy`, `Permissions-Policy`, HSTS, and `frame-ancestors 'none'` against
  clickjacking. `robots.txt` disallows indexing.
- Build-time variables are public by nature; none hold secrets.
- Test data lives only in `src/test/` and Playwright's disposable users on the local stack.
