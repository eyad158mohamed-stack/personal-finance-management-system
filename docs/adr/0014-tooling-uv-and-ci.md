# ADR-0014: Tooling: uv, GitHub Actions pipeline and Ruff security rules

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-12-13 |
| Source AD | AD-14 |

## Context

Dependencies must be pinned and scanned (SEC-DEV-01), and static security analysis must run in CI (SEC-DEV-02). Code is linted and formatted with Ruff and type-checked with mypy, with zero errors on main (NFR-MNT-02). Tests run in CI on every push and pull request (NFR-TST-04). The repository is hosted on GitHub.

## Decision

- **Dependency management:** uv, with `pyproject.toml` and a committed lock file.
- **CI:** one GitHub Actions workflow on every push and pull request, with these stages in order:
  1. Ruff lint and format check.
  2. mypy.
  3. Pytest with an 85% coverage gate, against a PostgreSQL service container.
  4. pip-audit.
  5. Ruff security rules (`S`, the Bandit rule set).
  6. Docker image build.
- **Static security:** Ruff's `S` rules instead of running Bandit as a separate tool.

## Alternatives Considered

| Alternative | Why not chosen |
|---|---|
| Poetry | Mature, but slower and with its own conventions. |
| pip-tools | Two files and manual steps. |
| GitLab CI or other CI services | No reason to leave GitHub. |
| Bandit as a separate tool | Same checks as Ruff `S`, plus one more tool to maintain. |

## Consequences

- Fast, reproducible installs from one lock file.
- Every change is checked for style, types, tests, coverage, vulnerable dependencies, security issues and a buildable image.
- Ruff `S` covers most Bandit checks, but not all; this is accepted.
- The CI configuration is created in the implementation phase.

## Related Requirements

SEC-DEV-01, SEC-DEV-02, NFR-MNT-02, NFR-MNT-05, NFR-TST-03, NFR-TST-04, SRS 9.2 item 3.
