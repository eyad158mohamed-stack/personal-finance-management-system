# ADR-0012: Container runtime, separate migration step and TLS at the platform

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Source AD | AD-12 |

## Context

The application runs as a multi-stage Docker image as a non-root user (NFR-DEP-01, SEC-DEV-03). Docker Compose starts the API, PostgreSQL and Mailpit locally (NFR-DEP-02). The same image runs in every environment, configured by environment variables (NFR-DEP-03). Migrations run as a separate, explicit step (NFR-DEP-04). Production traffic uses HTTPS (SEC-DATA-01). Hosting must be possible on a low-cost container platform (SRS 8.4).

## Decision

- **Process model:** one Uvicorn process per container; scale by running more containers.
- **Migrations:** a separate one-off command using the same image (`alembic upgrade head`), run before the new version starts. Migrations never run at application startup.
- **TLS:** terminated by the hosting platform or a reverse proxy. The application trusts forwarded headers only from configured proxy addresses.
- **Image:** multi-stage build on `python:3.12-slim`, running as a non-root user, with no build tools in the final stage.
- **Environments:** `development` (Compose with Mailpit), `test` (CI, in-memory email) and `production`. All use the same image and differ only in environment variables.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Gunicorn managing several Uvicorn workers per container | Useful on large VMs; container platforms already scale by replicas, and one process per container keeps logs and health checks simple. |
| Migrations at application startup | Several containers would race, and a failed migration would crash-loop the app. |
| TLS inside Uvicorn | Certificate handling in the app adds nothing behind a platform proxy. |
| Alpine base image | musl often breaks or slows wheels such as `argon2-cffi` and `psycopg`. |
| Separate images per environment | Violates NFR-DEP-03. |

## Consequences

- Deployments are predictable: migrate, then roll out.
- Schema changes must stay compatible with the running version during rollout; this is a rule for Phase 3 and later migrations.
- Proxy addresses must be configured correctly, or client IPs and the scheme are wrong.
- The step-by-step deployment and secret-rotation procedures are written in D7.

## Related Requirements

NFR-DEP-01 to NFR-DEP-04, NFR-REL-04, NFR-REL-06, NFR-PERF-04, SEC-DATA-01, SEC-DEV-03, AC-13 (production email check).
