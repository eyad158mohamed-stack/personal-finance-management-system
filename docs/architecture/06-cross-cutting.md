# D6: Cross-Cutting Concerns

| Field | Value |
|---|---|
| Document | Cross-cutting concerns: configuration, security, persistence rules, errors, logging, HTTP, time, currency, email, health |
| Phase | 2: System Architecture, deliverable D6 |
| Version | 0.1 r3 |
| Status | **Approved** by the owner on 2026-12-14 (decision register DR-45). Choices that need the owner are in the architecture decision register (DR-nn). |
| Date | 2026-12-13 |
| Baseline | SRS v0.3; register v1.1; D1 v0.2; D2 v0.7 r2; D3 v0.8 r1 (Proposed); D4 v0.2; D5 v0.1 r1 (Proposed); ADR-0000 to ADR-0032; ADR-0033 r2 (Proposed) |
| Author | Eyad Mohamed Hosni (owner), drafted with Claude |

---

## 1. Purpose and scope

D6 fixes how the `core` components of D2 §6 and the shared rules of the ADRs are implemented, so that every module does them the same way. It answers every item that D2, D3, D4 and the ADRs assign to D6:

| Item assigned to D6 | Source | Section |
|---|---|---|
| Startup checks: mapping, fallback, blocklist; no database at startup | R-D2-04, ADR-0029 item 7, OD-9 | 2.3 |
| `normalize_email` function and test cases | ADR-0023 item 1, D2 assumption 6 | 3.3 |
| Client IP behind the proxy, IPv6 grouping, textual form, limit values | D3 F-08, ADR-0023 items 4 and 13 | 3.6 |
| Persistence rules and review checklist for changed-columns updates | ADR-0027 item 7, OD-8 | 4.3, 12 |
| `updated_at` value source and mechanism | ADR-0033 item 7 | 4.3 |
| Deadlock retry policy | ADR-0024 item 13, Q-3 | 4.6 |
| Aggregate-range error | D3 F-04, D2 §4.3 | 5 |
| Liveness and readiness | OD-9, D2 §7.2 | 10 |
| Blocklist loading module | ADR-0029 item 7 | 3.2 |
| Country-mapping edge cases, ISO list, mapping keys | D3 F-02 (resolved), ADR-0029 Q-6 follow-ups | 8 |
| Budget-copy persistence design | ADR-0024 Consequences, D3 F-10 | 4.5 |

Nothing here changes an accepted ADR. Where a value is a recommendation, it cites its DR entry.

---

## 2. Configuration (`core.config`)

### 2.1 Rules

- One Pydantic Settings object, read from environment variables with prefix `PFMS_`, validated once at startup (NFR-MNT-03, ADR-0011). Modules receive it through a dependency; nothing reads `os.environ` elsewhere.
- Secrets are `SecretStr` (never printed by `repr`, never logged). A failed validation names the variable, never its value (ADR-0029 item 7).
- `.env` is git-ignored; only `.env.example` with placeholders is committed (ADR-0005 rule 27, SEC-DATA-02).
- Requirement-fixed values are constants, not settings: access-token lifetime 15 minutes (SEC-AUTH-02), refresh 7 days (SEC-AUTH-03), reset token 30 minutes (SEC-AUTH-06), password lengths 15 and 128 (PWD-01, 02), page sizes 20 and 100 (FR-TXN-05).

### 2.2 Settings

| Variable | Type and default | Validation | Source |
|---|---|---|---|
| `PFMS_ENVIRONMENT` | `development` \| `test` \| `production`; no default | required | ADR-0012 |
| `PFMS_DATABASE_URL` | secret; `postgresql+psycopg://…` | required | ADR-0002 |
| `PFMS_DB_POOL_SIZE`, `PFMS_DB_MAX_OVERFLOW` | 5, 5 | ≥ 1, ≥ 0 | D7 §4 |
| `PFMS_JWT_CURRENT_KID`, `PFMS_JWT_CURRENT_KEY` | string; secret | key ≥ 32 bytes; in production not a known development default | ADR-0005 rules 27–29 |
| `PFMS_JWT_PREVIOUS_KEYS` | JSON object `{kid: key}`, default `{}` | each key ≥ 32 bytes; kids unique and different from the current | ADR-0005 rules 29–31 |
| `PFMS_JWT_ISSUER`, `PFMS_JWT_AUDIENCE` | strings; defaults `pfms`, `pfms-api` | non-empty | ADR-0005 rule 4 |
| `PFMS_JWT_LEEWAY_SECONDS` | 30 | 0 to 60 | ADR-0005 rule 5 |
| `PFMS_RL_KEY_CURRENT_VERSION`, `PFMS_RL_KEY_CURRENT` | integer > 0; secret | key ≥ 32 bytes; **different from every JWT key** | ADR-0023 item 3 |
| `PFMS_RL_KEY_PREVIOUS_VERSION`, `PFMS_RL_KEY_PREVIOUS` | optional; **at most one** previous key | both or neither; version ≠ current | ADR-0023 item 7 |
| `PFMS_RL_SIGN_IN_LIMIT`, `…_WINDOW_SECONDS` | 5, 900 | > 0 | SEC-AUTH-04 example |
| `PFMS_RL_RESET_REQUEST_LIMIT`, `…_WINDOW_SECONDS` | 3, 3600 | > 0 | SEC-AUTH-04 example |
| `PFMS_RL_RESET_COMPLETE_LIMIT`, `…_WINDOW_SECONDS` | 5, 900 | > 0 | **DR-07** |
| `PFMS_RL_RESET_COMPLETE_IP_LIMIT`, `…_WINDOW_SECONDS` | 20, 900 | > 0 | **DR-07** |
| `PFMS_RL_GRACE_SECONDS`, `PFMS_RL_SWEEP_BATCH` | 60, 100 | > 0 | ADR-0023 item 9 |
| `PFMS_CURRENCIES` | `EGP,USD,EUR,GBP,SAR,AED` | each an ISO 4217 code with ≤ 2 minor units (section 8.1) | FR-CUR-01, 02 |
| `PFMS_COUNTRY_CURRENCY_MAP` | JSON object; default `{"EG":"EGP","US":"USD","GB":"GBP","SA":"SAR","AE":"AED"}` | every key an assigned ISO 3166-1 alpha-2 code; every value on the allow-list | ADR-0029 items 6–7; **DR-20**, **DR-23** |
| `PFMS_FALLBACK_CURRENCY` | `EGP` | on the allow-list | ADR-0029 item 6, RC-02-AC8 |
| `PFMS_EMAIL_BACKEND` | `smtp` \| `memory` | `memory` refused in production | FR-AUTH-11 |
| `PFMS_SMTP_HOST`, `_PORT`, `_USERNAME`, `_PASSWORD`, `_STARTTLS`, `PFMS_EMAIL_FROM` | strings; secret password; `STARTTLS` default true | host required for `smtp`; in production the host is not in `PFMS_DEV_MAILCATCHER_HOSTS` | FR-AUTH-11 |
| `PFMS_DEV_MAILCATCHER_HOSTS` | `mailpit,localhost,127.0.0.1` | — | FR-AUTH-11 |
| `PFMS_PASSWORD_RESET_URL` | optional HTTPS URL | `https` in production | **DR-32** |
| `PFMS_BLOCKLIST_PATH` | bundled file path | file valid (section 3.2) | PWD-05, PWD-08 |
| `PFMS_ARGON2_MEMORY_KIB`, `_TIME_COST`, `_PARALLELISM` | 19456, 2, 1 | at least these values in production | SEC-AUTH-01; **DR-35** |
| `PFMS_CORS_ORIGINS` | comma list, default empty | each an absolute origin; no `*` in production | SEC-DATA-05 |
| `PFMS_MAX_BODY_BYTES` | 65536 | ≥ 4096 | section 6; DR-40 |
| `PFMS_LOG_LEVEL` | `INFO` | standard level | NFR-OBS-01 |
| `PFMS_TRUSTED_PROXIES` | comma list of IP addresses or networks; default `127.0.0.1` | each a valid address or network; not `*` in production | ADR-0012, D2 §6 `core.http` |

Uvicorn's own proxy-header handling is switched off (D7 §2); `core.http` applies it with this list.

### 2.3 Startup sequence (D4 SD-02)

`app.main.create_app()` runs, before serving any request:

1. Load and validate Settings. Any failure stops the process with a non-zero exit and a log line naming the variable.
2. Build the `CurrencyRegistry`; validate the fallback and **every** mapping entry (RC-02-AC5); validate mapping keys (DR-20).
3. Load and validate the breached-password blocklist (section 3.2).
4. Build the JWT key ring and the rate-limit key ring.
5. Create the engine **without connecting** (lazy pool). No database connection is needed to start (ADR-0029 item 7).
6. Register middleware, exception handlers, routers and the ADR-0018 reassigners.

**Production-only refusals:** in-memory email backend; SMTP host in the mail-catcher list; JWT key equal to a development default (a fixed list in code, including the `.env.example` placeholders); `*` in CORS origins; Argon2 parameters below the defaults.

---

## 3. Security

### 3.1 Access tokens (`core.security`, ADR-0005)

- Library: PyJWT. `jwt.decode` is called with `algorithms=["HS256"]`, `issuer`, `audience`, `leeway`, and `options={"require": ["exp", "iat", "sub", "jti"]}`; the `kid` header is read with `get_unverified_header` and looked up in the key ring before verification; a missing or unknown `kid` is rejected; `typ` must equal `access` (ADR-0005 rules 4, 9).
- Claims issued: `sub` (user UUID), `iss`, `aud`, `iat`, `exp` (+900 s), `jti` (UUID4), `typ`; header `kid` (rule 7).
- Every failure raises `AuthenticationFailed`, giving one 401 body (D5 §4.1).

### 3.2 Passwords (`core.security`, `auth`)

| Rule | Implementation | Source |
|---|---|---|
| Normalisation | `unicodedata.normalize("NFKC", pw)`; never trimmed | PWD-03 |
| Length | `len()` of the NFKC string (code points): 15 to 128 | PWD-01, 02 |
| Breached list | NFKC then `casefold()`, membership in a `frozenset` loaded at startup | PWD-05 |
| Equals email | `casefold(nfkc(pw)) == casefold(normalize_email(email))` | PWD-06 |
| Failure | All failed rules reported together (D5 rule codes) | PWD-07 |
| Hashing | `argon2-cffi` `PasswordHasher(type=ID, memory_cost=19456, time_cost=2, parallelism=1)`; the PHC string stores the parameters, so raising them later needs no migration (`check_needs_rehash` on successful sign-in is not used in v1.0, because sign-in writes no user row) | SEC-AUTH-01; OWASP Password Storage Cheat Sheet minimum (m=19 MiB, t=2, p=1); DR-35 |
| Unknown email at sign-in | Verify against a dummy hash made at startup with the same parameters | ADR-0005, ADR-0020 rule 9 (e) |

**Blocklist file (PWD-08).** `app/auth/data/breached-passwords.txt`, UTF-8, one entry per line, header lines starting with `#` that must include `source:`, `version:` and `licence:`. Entries already filtered to 15–128 code points after NFKC. Loaded by `auth.password_policy.load_blocklist()`, called from `create_app()` (ADR-0029 item 7: the file must be present, carry version metadata and not be empty, otherwise startup fails). The third-party notice is `docs/third-party-notices.md`. The SecLists candidate is confirmed when the file is added (DR-18).

**Memory bound.** Argon2 runs in FastAPI's thread pool (sync endpoints, ADR-0002). At 19 MiB per hash and the default 40 threads, the worst case is about 760 MiB, inside the 2 GB of NFR-PERF-01.

### 3.3 Email normalisation (`core.identity.normalize_email`, ADR-0023 item 1)

```python
def normalize_email(raw: str) -> str:
    return raw.strip().lower()
```

- `str.strip()` removes Unicode whitespace; `str.lower()` is Unicode-aware. `casefold()` is **not** used, because ADR-0023 says lower-casing (`"ß"` stays `"ß"`).
- Syntax is checked separately on the raw value with `email-validator` (`check_deliverability=False`). Only `normalize_email(raw)` is stored and looked up; the library's own normalised form is not used.
- Length ≤ 254 on the normalised value (D3 C-25).

| Test input | Expected |
|---|---|
| `"  Eyad@Example.COM "` | `"eyad@example.com"` |
| `"a.b+tag@Example.com"` | `"a.b+tag@example.com"` (dots and tags kept) |
| `"ÄLI@x.eg"` | `"äli@x.eg"` |
| `"STRASSE@x.de"` and `"straße@x.de"` | different values |
| `" x@y.com\t"` | `"x@y.com"` |

### 3.4 Authorization (ADR-0006, ADR-0016, ADR-0024 item 4)

- Every repository method takes `user_id` and filters by it; categories read with `user_id = :me OR user_id IS NULL`, change with `user_id = :me`.
- `auth.dependencies.current_user` (A-R) and `current_user_for_write` (A-W) share one function that differs only in the lock mode: `select(User).where(User.id == sub).with_for_update(read=True, key_share=True)` for writes, which SQLAlchemy renders as `FOR KEY SHARE`.

### 3.5 Opaque tokens

Refresh and reset tokens: `secrets.token_bytes(32)`, sent as base64url without padding; stored as `hashlib.sha256(raw_bytes).digest()` (32 bytes, D3 §4.3, §4.4). A submitted token that does not decode to 32 bytes is hashed anyway and simply matches no row (no special error, no timing branch).

### 3.6 Rate limiting (`core.rate_limit`, ADR-0007, ADR-0023)

**Subject.** `hmac.new(key, b"pfms-rate-limit|" + scope.encode() + b"|" + subject_input.encode("utf-8"), sha256).digest()` (ADR-0023 item 2).

**Client address (D3 F-08; DR-06).**

1. `core.http` installs Uvicorn's `ProxyHeadersMiddleware` with `trusted_hosts = PFMS_TRUSTED_PROXIES` (D2 §6: trusted proxy headers belong to `core.http`; ADR-0012). Only a connection from a trusted proxy may set the client address from `X-Forwarded-For`. The service reads `request.client.host`; no module parses `X-Forwarded-For` itself.
2. Parse with `ipaddress.ip_address`. An IPv4-mapped IPv6 address becomes its IPv4 address.
3. Textual form: IPv4 as dotted decimal (`203.0.113.7`); IPv6 as its **/64 network** in compressed form (`2001:db8:1:2::/64`), because one subscriber normally holds a whole /64.
4. If the host is missing or not an IP address (for example the test client), the subject input is the constant `unknown`, and a warning event is logged once per request.

**Check and increment.** Exactly ADR-0023 items 5, 6 and 12 and ADR-0028 item 1. The upsert:

```sql
INSERT INTO rate_limit_counters (scope, key_version, subject, window_start, window_end, count)
VALUES (:scope, :v, :subject, :ws, :we, 1)
ON CONFLICT (scope, key_version, subject, window_start) DO UPDATE SET count = rate_limit_counters.count + 1
RETURNING count;
```

followed by the sweep `DELETE … WHERE ctid IN (SELECT ctid FROM rate_limit_counters WHERE window_end < :now - :grace LIMIT :batch)`.

**`Retry-After`.** Seconds from `now` to the `window_end` of the latest limiting window, rounded up, at least 1 (D5 §4.1).

### 3.7 Password-reset email (ADR-0011, ADR-0028; DR-32)

- Plain text, subject `Reset your PFMS password`, sent to the user's stored email.
- Body: the token, the expiry (30 minutes) and, when `PFMS_PASSWORD_RESET_URL` is set, a link `{url}#token={token}`. The token is in the URL **fragment**, which browsers do not send to servers, so proxies and access logs never see it.
- The message, the token, its hash, the link and the address are never logged (SEC-AUTH-07, NFR-OBS-02).

---

## 4. Persistence rules (`core.db`)

### 4.1 Engine and sessions (ADR-0002, ADR-0020)

- SQLAlchemy 2 synchronous engine, psycopg 3, `pool_pre_ping=True`, isolation `READ COMMITTED` (default).
- `get_session` yields `Session(engine, expire_on_commit=False)`; closes with rollback; never commits.
- `transaction(session)` context manager: the ADR-0020 rule 4 helper (nesting guard, one commit, rollback and re-raise).
- `end_read_transaction(session)` and `assert_no_transaction(session)`: ADR-0020 rule 9 (c), (d); used by sign-in and the three ADR-0025 flows.
- `persist_security_state_then_raise(session, action, error)`: ADR-0021 item 2.
- `background_session()`: a fresh Session for background tasks (ADR-0020 rule 11).

### 4.2 Lock statements (ADR-0024)

| Mode | SQLAlchemy | Used for |
|---|---|---|
| `FOR KEY SHARE` | `.with_for_update(read=True, key_share=True)` | user on write routes; category references; reset-token issuance |
| `FOR SHARE` | `.with_for_update(read=True)` | user at sign-in success; accounts for entry and transfer writes |
| `FOR UPDATE` | `.with_for_update()` | user in credential flows; families; reset-token row; entry, transfer header and budget rows; deleted category; account deletion |

- One locking statement per row, issued in ascending `id` order by the service (ADR-0024 item 1). Repositories expose `lock_x(id, user_id)` methods only; there is no "lock many" method.
- Locked reads that refresh an already loaded object use `.execution_options(populate_existing=True)` (ADR-0027 item 3).

### 4.3 Partial updates (ADR-0027, ADR-0033 r2)

1. Request schemas are PATCH models; the service takes `changes = body.model_dump(exclude_unset=True)`.
2. If `changes` is empty: no lock beyond the route's user lock, no `UPDATE`; return the current row.
3. Otherwise apply the resource's locks and checks, then write with **one Core statement per table**:

   ```python
   stmt = (update(Entry)
           .where(Entry.id == entry_id, Entry.user_id == user_id)
           .values(**column_changes, updated_at=func.now()))
   result = session.execute(stmt)
   if result.rowcount != 1: raise InvariantBreach  # ADR-0024 item 9 for transfers
   ```

   `column_changes` maps API field names to columns (`type` → `kind`, `date` → `entry_date` or `transfer_date`).
4. **`updated_at` value source: PostgreSQL `now()`** (transaction start time), the same source as the `created_at` default (DR-11). It is **not** guaranteed to be monotonic across committed transactions of one row: `now()` is fixed when the writing transaction starts, not when it commits or when it obtains the row lock. If transaction B starts before transaction A but waits for A's row lock, B commits after A with an earlier `updated_at`; in the same way, under READ COMMITTED an update can record a time earlier than the row's `created_at`. All statements in one transaction get the same value, and a database server clock change also shows up. `updated_at` therefore records approximately when the writing transaction began; it is informational only and must not be used to order changes or to detect concurrent modification (that would need a separate mechanism, such as a version column, which is not part of v1.0). Request transactions are short (ADR-0020), so the gap is small in practice. It needs no clock injection because no rule depends on "today" for it (NFR-TST-06 concerns dates). The injected clock stays the source of every business time check.
5. After the write, the service re-reads the row (or uses `RETURNING`) to build the response.
6. Plain ORM attribute assignment for updates is not used; `session.merge` is forbidden (ADR-0027 item 4).

### 4.4 Constraint names and error mapping

`MetaData(naming_convention=…)` with `pk_%(table_name)s`, `uq_%(table_name)s_%(column_0_N_name)s`, `ck_%(table_name)s_%(constraint_name)s`, `fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s`, `ix_%(table_name)s_%(column_0_N_name)s`. Partial and expression unique indexes get explicit names. The exception handler maps by `exc.orig.diag.constraint_name`:

| Constraint (D3) | SQLSTATE | Code (D5) |
|---|---|---|
| users email unique (I-01) | 23505 | `email_already_registered` |
| accounts `(user_id, name)` (I-09) | 23505 | `account_name_taken` |
| categories name indexes (I-11) | 23505 | `category_name_taken` |
| budgets `(user_id, category_id, currency, month)` (I-12) | 23505 | `budget_already_exists`; inside category deletion the `budgets` reassigner converts it to `budget_reassignment_conflict` |
| FKs from `ledger_entries`, `transfers` to `accounts` on account delete | 23503 | `account_in_use` |
| composite FKs on an account currency update | 23503 | `account_currency_locked` |
| anything else (including `CHECK` violations) | any | 500 `internal_error`, logged as an invariant breach |

The mapping table lives in the module that owns the constraint, registered with `core.errors` (core knows no feature).

### 4.5 Budget copy (FR-BUD-06; ADR-0024 Consequences; DR-08, Proposed)

Write route (user `FOR KEY SHARE` first). Inside one helper transaction:

1. Read the user's source-month budgets (plain read).
2. For each **distinct category** among them, in ascending `id` order, one statement each: `SELECT … FROM categories WHERE id = :id AND (user_id = :me OR user_id IS NULL) FOR KEY SHARE`. A 0-row result marks that category's budgets as skipped.
3. For each remaining source budget: `INSERT … (user_id, category_id, currency, month = :target, amount) ON CONFLICT (user_id, category_id, currency, month) DO NOTHING RETURNING id`. No row returned means skipped.
4. Commit; return the counts.

This follows the global order (user, categories ascending, then rows), takes only `FOR KEY SHARE` on categories (compatible with other writers), and never locks an existing budget. A concurrent category deletion either finishes first (the category is skipped) or waits for the copy (its reassignment then sees the new budgets and may return 409, as FR-CAT-05 requires). Tests: T-BUD-COPY-1 to 3 (D8).

### 4.6 Deadlocks and serialisation failures (ADR-0024 item 13; DR-03)

- SQLSTATE 40P01 and 40001 map to 409 `concurrent_modification` (D5). The helper's rollback has already run.
- **No automatic server retry in v1.0**, consistent with OD-3 and Q-3: retrying needs a second transaction per request, which ADR-0020 allows only where an ADR requires it.
- Logged as event `db.conflict` at WARNING with the SQLSTATE and route, so a recurring deadlock is visible.

### 4.7 Migrations (ADR-0012, NFR-REL-04)

- Alembic, one linear history, autogenerate only as a draft; every migration reviewed.
- The first migration creates the D3 schema; the seed of the ten system categories is a separate data migration with fixed literal UUIDs (D3 F-03; DR-24).
- `downgrade()` is written for every migration but is not run in production; production rollback is a new forward migration (D7 §5).

---

## 5. Error handling (`core.errors`, ADR-0009)

| Exception | Handler result |
|---|---|
| `RequestValidationError` (FastAPI) | 422 `validation_error`, `errors` built from Pydantic's `loc`, `type`, `msg` |
| Domain errors `NotFound`, `Conflict`, `BusinessRuleViolation`, `AuthenticationFailed`, `RateLimited` | Status and `code` carried by the error instance (D5 §4) |
| `AggregateOutOfRange` (a `BusinessRuleViolation`) | 422 `aggregate_out_of_range` (DR-04) |
| `IntegrityError` | section 4.4 |
| `OperationalError` with 40P01 / 40001 | 409 `concurrent_modification` |
| Anything else | 500 `internal_error`; stack trace logged with the request ID (NFR-OBS-03) |

**Aggregate check.** `core.money.check_aggregate(value: Decimal) -> Decimal` raises `AggregateOutOfRange` when `abs(value) > Decimal("999999999999999999.99")`. `reports.service`, `accounts.service` and `budgets.service` call it on every aggregate before building the response (D3 §5.3).

---

## 6. HTTP (`core.http`)

| Concern | Rule | Source |
|---|---|---|
| Request ID | Accept an incoming `X-Request-ID` matching `^[A-Za-z0-9._-]{1,64}$`; otherwise generate a UUID4. Echo it on every response and bind it to the log context. | NFR-OBS-01 |
| Security headers (all responses) | `X-Content-Type-Options: nosniff`; `Referrer-Policy: no-referrer`; `X-Frame-Options: DENY` | SEC-DATA-06 |
| JSON API responses | also `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` (not on `/docs` and `/redoc`, which load their own assets) | SEC-DATA-06 |
| Production | also `Strict-Transport-Security: max-age=31536000` | SEC-DATA-01 |
| Caching | `Cache-Control: no-store` on every `auth` endpoint and every authenticated response | SEC-AUTH-07 |
| CORS | `CORSMiddleware` with the configured origins only; methods `GET, POST, PATCH, DELETE`; headers `Authorization, Content-Type, X-Request-ID`; exposed `Location, Retry-After, X-Request-ID`; `allow_credentials=False` (tokens are not cookies) | SEC-DATA-05 |
| Body size | Requests above `PFMS_MAX_BODY_BYTES` get 413 before parsing | DR-40 |
| Unknown query parameters | A shared dependency compares `request.query_params` with the route's declared parameters and raises 422 | D5 G-9 |

---

## 7. Logging (`core.logging`)

- JSON lines to stdout (one object per event): `timestamp` (UTC, RFC 3339), `level`, `event`, `logger`, `request_id`, and the event's fields.
- **Access event** `http.request` per request: `method`, `route` (the route template, for example `/api/v1/transactions/{transaction_id}`), `status`, `duration_ms`, `user_id` when authenticated. The query string, headers and bodies are never logged. Uvicorn's own access log is disabled, because it logs the raw URL.
- **Redaction filter** as a last line of defence: any field whose name contains `password`, `token`, `secret`, `authorization`, `cookie`, `hash`, `email` or `key` is replaced by `"[REDACTED]"`.
- **Never logged:** passwords, access, refresh and reset tokens, their hashes, URLs with tokens, email addresses, email bodies, full financial records (NFR-OBS-02, SEC-AUTH-07). Amounts, descriptions and notes are financial data and are not logged.
- **Events** (WARNING unless noted): `auth.sign_in_failed` (INFO; user ID only if known, never the email), `auth.rate_limited` (scope only), `auth.refresh_reuse` (family ID), `email.delivery_failed` (request ID, user UUID, error type; ADR-0011 rule 1), `reset.user_gone` (request ID only; ADR-0028), `db.conflict`, `invariant.breach` (ERROR), `unhandled_exception` (ERROR, stack trace).

---

## 8. Time, currency and country data

### 8.1 Currency registry (`core.currency`, FR-CUR-01 to 04)

- ISO 4217 codes and minor units come from a vendored data file `app/core/data/iso4217.json` (code → minor units), generated from the ISO 4217 maintenance agency list, with its source date in the file header. A configured code that is unknown, or whose minor units are more than 2, stops startup (FR-CUR-02, AC-15). (DR-19)
- The schema type accepts any case, upper-cases, and checks allow-list membership; failure is 422 `unsupported_currency`.

### 8.2 Country resolution (`core.currency.resolve_registration_currency`, ADR-0029)

- The assigned ISO 3166-1 alpha-2 codes come from a vendored file `app/core/data/iso3166-alpha2.txt` (249 officially assigned codes, source date in the header) (ADR-0029 item 1, Q-6; DR-19).
- Exceptionally or transitionally reserved and user-assigned codes (for example `UK`, `EU`, `XK`) are **not** assigned codes, so they get the fallback (DR-19).
- A mapping key that is not an assigned code (after upper-casing) stops startup (DR-20).
- Input comparison is case-insensitive; surrounding whitespace is removed before comparison.

### 8.3 Clock (`core.clock`, ADR-0011)

- `Clock.now() -> datetime` (UTC, aware); `SystemClock` and `FixedClock`.
- `user_today(clock, tz) = clock.now().astimezone(ZoneInfo(tz)).date()`; used by every "not later than today" check (FR-TXN-08, FR-TRF-07) and by the current month of reports (FR-REP-06).
- `now` is read once per request in the `auth` flows (ADR-0005 rule 14) and passed down.
- Time-zone names are validated with `zoneinfo.available_timezones()`; the `tzdata` package is a dependency so the image does not depend on the OS database.

---

## 9. Email delivery (`core.email`, ADR-0011, FR-AUTH-11)

- `EmailSender` protocol with `send(to, subject, body)`.
- `SmtpEmailSender`: `smtplib.SMTP` with STARTTLS when configured, a 10-second timeout, login when credentials are set. Used in development against Mailpit (`mailpit:1025`) and in production against the operator's provider.
- `InMemoryEmailSender`: keeps sent messages in a list for tests; refused in production.
- Background delivery: ADR-0028 item 2 (lock user `FOR KEY SHARE`, commit the token, then send).

---

## 10. Health (OD-9; DR-13)

| Endpoint | Mechanism | Result |
|---|---|---|
| `/health/live` | No I/O. | 200 while the process serves requests. Used by the container healthcheck and by orchestrators to restart a hung process. |
| `/health/ready` | `engine.connect()` with a 2-second connect timeout, `SELECT 1`, close. No Session, no helper, no feature service. | 200 when the query succeeds; 503 otherwise. Used by the load balancer to route traffic. |

Neither endpoint logs at INFO on success (to keep logs quiet); failures log `health.db_unavailable`.

---

## 11. Money (`core.money`, D2 §4.3)

- `Money`: `Annotated[Decimal, BeforeValidator(require_json_string), …]` with the D2 regex, conversion by `Decimal(str)`, range check, and a `PlainSerializer` producing `f"{value:.2f}"`.
- `AggregateMoney`: output only; serializer as above; `check_aggregate` (section 5) before serialisation.
- `float` is never used for money; a Ruff rule bans `float(` in money modules, and the review checklist covers it.

---

## 12. Review checklist (part of every pull request)

1. Business rules are in services, not routers (NFR-MNT-01).
2. Every repository query filters by the owner (ADR-0006); categories use the read/write predicates of section 3.4.
3. Write routes use `current_user_for_write`; read routes and `auth` flows use `current_user` (ADR-0024 item 4).
4. Locks follow ADR-0024: order, mode, one row per statement, no lock on deletes of entries or transfers.
5. Updates: `exclude_unset`, Core `update().values(...)` with supplied columns plus `updated_at=func.now()`, no `merge`, no ORM assignment for updates (ADR-0027, ADR-0033).
6. No Argon2 while a transaction is open; credential flows use the ADR-0025 pattern.
7. Money is `Money` or `AggregateMoney`; no `float`; aggregates pass `check_aggregate`.
8. No token, password, email address or financial record is logged.
9. New error conditions use an existing D5 code or add one to D5.
10. A non-obvious decision is recorded as an ADR (NFR-MNT-04).

---

## 13. Tests (inputs to D8)

| ID | Test |
|---|---|
| T-CFG-1 | Each startup refusal of section 2.3 (production backends, short keys, dev JWT key, unknown or 3-decimal currency, mapping value or key invalid, fallback invalid, blocklist missing, empty or without version, two previous rate-limit keys). |
| T-CFG-2 | Startup succeeds with no database reachable; `/health/live` 200, `/health/ready` 503. |
| T-SEC-1 | JWT: wrong `alg`, `none`, missing or unknown `kid`, wrong `iss`, `aud`, `typ`, expired beyond leeway, missing `iat` all give the same 401. |
| T-SEC-2 | `normalize_email` table of section 3.3. |
| T-SEC-3 | Password policy: PWD-01 to PWD-07 cases including NFKC (`"ﬁ"` counts as two characters after NFKC), spaces kept, breached entry in any case, exact-email match in any case. |
| T-IP-1 | Client-address form: IPv4, IPv4-mapped IPv6, two IPv6 addresses in one /64 share a subject, different /64s do not, `unknown` fallback; `X-Forwarded-For` from an untrusted peer is ignored. |
| T-LOG-1 | Capture all log output during registration, sign-in, refresh, reset request and completion, and a failed email send: no password, token, hash, email address or reset link appears (AC-13). |
| T-HDR-1 | Security headers, `Cache-Control`, CORS allowed and refused origins, 413 on a large body. |
| T-ERR-1 | Each constraint of section 4.4 produces its code; an unmapped constraint produces 500 and an `invariant.breach` log. |
| T-ERR-2 | A forced deadlock between two connections yields 409 `concurrent_modification` for the aborted request and no retry. |
| T-UPD-1 | ADR-0033 r2 item 5 cases (a) to (d) for every update use case. |
| T-BUD-COPY-1 to 3 | Section 4.5: copy skips existing targets; copy racing a category deletion in both orders gives no deadlock and no raw error; statement log shows category locks in ascending `id` before inserts. |

---

## 14. Revision history

| Version | Date | Change |
|---|---|---|
| 0.1 | 2026-12-13 | First draft. Proposed. |
| 0.1 r1 | 2026-12-13 | Correction pass: §4.3 item 4 no longer claims `now()` is monotonic per row; states the transaction-start limitation. Mechanism unchanged. Proposed. |
| 0.1 r2 | 2026-12-13 | References to ADR-0033 updated from r1 to r2 (baseline, §4.3 heading, T-UPD-1). No semantic change. Proposed. |
| 0.1 r3 | 2026-12-13 | Baseline: D5 reference updated from v0.1 to v0.1 r1. No other change. Proposed. |
