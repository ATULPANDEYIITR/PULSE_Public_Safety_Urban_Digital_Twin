# Changelog

All notable project changes are documented here.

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
