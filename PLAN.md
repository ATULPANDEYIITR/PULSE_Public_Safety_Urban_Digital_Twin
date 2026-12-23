# PULSE implementation plan

## Project purpose

Build an API-first public-safety urban digital-twin reference service. The initial scope is incident intake and lifecycle tracking, zone-level aggregation, and a GeoJSON snapshot for external mapping clients. The project must not become an individual-surveillance, predictive-policing, dispatch-control, or infrastructure-control system.

## Definition of done

- [x] Preserve the baseline repository state with a named backup branch.
- [x] Replace the print-only entry point with a runnable FastAPI service.
- [x] Validate incident payloads and reject unknown fields and invalid coordinates.
- [x] Persist incidents in SQLite and expose filtered, paginated reads.
- [x] Enforce explicit incident status transitions and useful HTTP error codes.
- [x] Record incident creation and successful status changes in a transactional, paginated event history.
- [x] Reject ordinary SQL updates/deletes against event-history rows.
- [x] Include server-generated request IDs and avoid sensitive request content in logs.
- [x] Provide overview, zone summary, and GeoJSON snapshot endpoints.
- [x] Protect all data routes with the configured API key; disable production API access until a strong key is configured.
- [x] Add health checks that verify required SQLite tables, indexes, and event-history triggers; add security headers and strict HTTP/HTTPS CORS origin validation.
- [x] Add tests for API behavior, validation, auth, workflow, persistence, and map output.
- [x] Add CI, Docker, and Compose deployment configuration.
- [x] Document setup, endpoints, configuration, architecture, deployment, security, and limits.
- [x] Confirm hosted CI passes on Python 3.11, 3.12, and 3.13; validate Compose and build the Docker image.
- [ ] Run fresh-clone verification (local GitHub DNS resolution is unavailable).
- [ ] Create the requested `backup-before-agent` tag (the connected GitHub interface has no tag-creation action); the restore branch exists.
- [ ] Deploy to a live host (no deployment credentials or target environment are configured); tag a release after these remaining delivery steps.

## Prioritized milestones

1. **Core service:** FastAPI app, schema validation, SQLite persistence, incident workflow, map snapshot.
2. **Safety and reliability:** API-key guard, production write gate, parameterized SQL, error handling, health checks, security headers.
3. **Verification:** API tests, persistence test, static checks, Python matrix CI.
4. **Delivery:** README, environment template, changelog, Docker image, hardened Compose configuration.
5. **External operations:** fresh clone, backup/release tagging, and live deployment when access and infrastructure exist.
