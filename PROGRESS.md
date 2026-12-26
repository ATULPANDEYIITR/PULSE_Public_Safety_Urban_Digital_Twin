# PULSE progress

## Current state

The original project contained a print-only `main.py`, an empty dependency file, and one placeholder test. The default branch was `main` at baseline commit `76c7231a327b7782ca074d2dbbf24997455ac62d`.

A backup branch named `backup-before-agent` was created at that original commit. The requested Git tag could not be created because the available GitHub connector exposes branch creation and branch ref updates but no tag-creation operation. Local `git clone` was also blocked because the execution environment could not resolve `github.com`.

## Completed in the working implementation

- Built a FastAPI API with incident create/list/detail/status routes.
- Added SQLite persistence, severity/status/zone summary queries, GeoJSON map snapshots, and transactional incident event history.
- Added validation, safe parameterized queries, atomic lifecycle updates, and API-key protection for all data routes.
- Added API-key protection for all data routes, a production API-access gate, readiness/liveness schema checks, security headers, validated HTTP/HTTPS CORS origins, and server-generated request IDs with privacy-conscious request logging.
- Added SQLite triggers that reject ordinary event-history updates and deletes.
- Added nineteen API tests covering validation, access control for reads and writes, status transitions, append-only event history, request IDs, readiness schema objects, filters, SQL-safe query values, persistence, CORS, and GeoJSON.
- Added requirements, Python project configuration, Dockerfile, Compose configuration, CI workflow, and operational documentation.

## Verification so far

- Baseline runtime: passed (`python main.py`).
- Baseline placeholder tests: 1 passed.
- API test suite before event-history refinement: 12 passed with warnings treated as errors on Python 3.13.5 using installed FastAPI 0.128.2, Pydantic 2.13.5, HTTPX 0.28.1, and pytest 9.0.2.
- Event-history, strict CORS, in-memory SQLite, readiness, request-ID, append-only, and full readiness-object refinements expanded the suite to 19 tests. Hosted matrix checks for the 18-test code change passed on Python 3.11, 3.12, and 3.13; its Docker job was superseded by a later push. The 19-test change has a separate hosted run pending.
- Python compilation: passed. Final live Uvicorn smoke test: readiness returned HTTP 200, incident creation returned HTTP 201, and the overview total updated to 1.
- Local diff whitespace and secret-pattern scans: passed; no real `.env` file or matching credential pattern was found.
- Hosted GitHub Actions run `51229143678` passed on commit `25d8c1900b8194d9a90e8f4b41af8f1da9a266c3`: Ruff, 17 tests, and compilation passed on Python 3.11, 3.12, and 3.13; Compose validation and Docker image build passed.
- Latest readiness-object commit: `91e86c7fb0bff8a64d61942595b74ac6993ae5d2`. Hosted verification is pending for the 19-test commit.

## Pending

- Fresh-clone verification remains blocked because the execution environment cannot resolve `github.com` for `git clone`.
- The connected GitHub interface cannot create Git tags. The `backup-before-agent` branch preserves the original commit, but the requested backup tag and any release tag remain uncreated.
- No cloud deployment credentials or target environment were configured; deployment files are ready, but no live deployment was made.

## Decisions

- SQLite is the default persistence layer to keep the starter deployable without paid services.
- The service is a reference/decision-support API, not an emergency dispatch or automated enforcement system.
- The browser operator console is included; zone summaries derive from incident zone identifiers. Actual zone polygons, basemap tiles and live sensor adapters remain outside the current scope.


## 1.2.0 implementation (2026-12-26)

- Added an authenticated CSV export endpoint for incident records with the existing status, severity, and zone filters.
- Export pages are bounded to 10,000 rows and support limit/offset pagination.
- Text cells beginning with common spreadsheet formula prefixes are escaped before serialization.
- Added regression tests for API-key enforcement, filtering, pagination, download headers, and formula escaping.
- Hosted GitHub Actions run `51908739568` on 2026-12-26: 20 tests passed, Ruff passed, and Python compilation passed on Python 3.11, 3.12, and 3.13. Each matrix job reported one upstream Starlette/HTTPX test-client deprecation warning. The Docker validation job was queued at the last status check.


## 1.3.0 operator console and API usability (2026-12-26)

- Added a same-origin responsive operator console at `/console`, served from first-party static assets bundled under `src/pulse/static/`.
- Added incident create, filter, search, paginated list, lifecycle actions, per-incident event history, CSV download, zone summary and GeoJSON coordinate plotting.
- API keys are held in tab-scoped `sessionStorage` and transmitted only in the `X-API-Key` header; disconnect clears the stored key.
- Added Content Security Policy, DOM text rendering for incident-supplied strings, server-side parameterized text search, and pagination metadata headers.
- Added regression tests for the console route/assets, CSP, search, CSV search parity and pagination metadata.
- CI validation for this milestone is pending; no result is claimed until GitHub Actions completes.


## 1.4.0 deployment operations (2026-12-26)

- Added a standard-library SQLite online-backup utility with integrity verification and atomic output/restore.
- Added a Docker deployment runbook with production-key setup, service checks, off-host backup export and restore commands.
- Included the backup tool in the container image; the existing SQLite ignore rules exclude backup files.
- Added JavaScript syntax validation to CI and included operational scripts in Python compilation checks.
- Final-head GitHub Actions run `51912828742` passed on commit `930fedb49e0f833ed274d9f75bc671d7ab0c1829`: 25 tests passed on Python 3.11, 3.12 and 3.13; Ruff, JavaScript syntax validation, Python compilation, Compose validation and Docker image build all passed. One upstream Starlette/HTTPX deprecation warning appeared in each Python job.
