# Changelog

All notable project changes are documented here.

## 1.4.0 - 2026-12-26

### Added

- Consistent SQLite online-backup and integrity-verified restore utility using the Python standard library.
- Docker deployment runbook for key setup, health verification, backup export and restore.
- CI JavaScript syntax validation and compilation coverage for operational scripts.
- Container image now includes the database backup/restore utility.


## 1.3.0 - 2026-12-26

### Added

- Same-origin responsive operator console for incident intake, search, filtering, pagination, lifecycle actions, per-incident event history, CSV export, zone summaries and coordinate plotting.
- Server-side incident text search and total/has-more pagination headers.
- Restrictive Content Security Policy for the first-party console and exposed pagination headers for configured CORS clients.
- Browser console regression tests for asset delivery, CSP, search and pagination metadata.


## 1.2.0 - 2026-12-26

### Added

- Authenticated, filterable, paginated CSV export of incident records, capped at 10,000 rows per request.
- Spreadsheet formula-prefix escaping for exported text fields.
- API regression coverage for export authorization, filtering, pagination, response headers, and formula escaping.


## 1.1.2 - 2026-12-23

### Improved

- Readiness now verifies required SQLite tables, indexes, and event-history protection triggers.
- Added a regression test for missing audit-protection schema objects.

## 1.1.1 - 2026-12-23

### Added

- SQLite triggers that reject ordinary updates and deletes against incident event history.
- Server-generated `X-Request-ID` response headers and privacy-conscious request diagnostics.
- Readiness schema checks, shared in-memory SQLite support, and regression tests.

### Improved

- Documented the limits of SQLite append-only controls and the need for off-host immutable audit retention.
- Aligned application and package metadata at version 1.1.1.

## 1.1.0 - 2026-12-23

### Added

- Transactional incident event history and a paginated event-history endpoint.
- Strict CORS origin validation, including HTTP/HTTPS scheme and host checks.

### Improved

- Clarified the production API access gate and corrected authenticated read examples.
- Expanded tests for event history, pagination, idempotency, and invalid CORS origins.

## 1.0.0 - 2026-12-23

### Added

- FastAPI incident intake, query, detail, and lifecycle endpoints.
- SQLite persistence with indexes, zone/status aggregation, and GeoJSON snapshots.
- Request validation, controlled status transitions, production write protection, and health checks.
- API tests, Ruff configuration, GitHub Actions CI, and Docker/Compose deployment files.
- Setup, API, configuration, deployment, troubleshooting, and responsible-use documentation.

### Scope notes

- Live sensor ingestion, geospatial boundaries, browser dashboard, dispatch integration, enterprise identity, schema migrations, and cloud deployment are not included.
