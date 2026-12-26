# Security policy

## Supported deployment

The current `main` branch is the supported line. Report vulnerabilities through GitHub's private vulnerability reporting feature when it is enabled for this repository. Do not include live incident data, API keys, or sensitive operational details in a public issue.

## Security controls

- All `/api/v1` data endpoints accept a shared `X-API-Key`; when configured, comparison uses a constant-time function.
- Production mode rejects API data access until `PULSE_API_KEY` is configured; production keys must be at least 32 characters.
- Unknown request fields are rejected; incident records do not define person-identifying attributes.
- The authenticated CSV export escapes text values beginning with common spreadsheet formula prefixes. Exported incident records remain operational data and must be handled accordingly.
- SQLite statements use bound parameters; lifecycle updates and their event-history inserts execute atomically.
- Event history records creation and status transitions. SQLite triggers reject ordinary update/delete statements, but a database-file owner can remove triggers or modify the file; this is not tamper-proof storage.
- Event history does not record an authenticated human or service identity, and must not be treated as a user-attributed audit log.
- The same-origin browser console and its assets use a restrictive Content Security Policy, load only first-party static assets, render incident-provided strings with DOM `textContent`, and store the API key only in tab-scoped `sessionStorage`. The framework-generated Swagger and ReDoc pages are not given the console's self-only CSP because they load documentation assets from a CDN; disable or separately protect API documentation in deployments where it is not required.
- Incident list responses expose `X-Total-Count` and `X-Has-More` pagination metadata; search uses bound SQL parameters.
- The SQLite backup utility uses the online backup API, verifies the destination with `PRAGMA integrity_check`, writes atomically, and applies mode `0600` on POSIX. It does not encrypt or upload backups; administrators must protect and export backup files.
- Docker build context excludes local database and backup files.
- Every response carries a server-generated `X-Request-ID`. Request logs contain method, route path, status, duration, and request ID only; bodies, query strings, and authentication headers are excluded.
- CORS accepts only explicit HTTP/HTTPS origins and rejects wildcard hosts, URL paths, user information, query strings, and fragments.
- The Compose deployment runs non-root with a read-only root filesystem, dropped Linux capabilities, and a loopback-only host binding.

## Deployment requirements

The bundled console is an operator interface, not an identity provider. Its shared API key does not provide user-level roles, actor attribution, key rotation or individual accountability. Before connecting real operational systems, add organization-managed authentication and role-based authorization, TLS termination, actor attribution, centralized off-host tamper-resistant log retention, key rotation, tested off-host backups, monitoring, retention controls, and a reviewed data-protection impact assessment. The shared API key is not a user identity system.

Do not send personal data, protected health information, or confidential operational details to an evaluation deployment. Use synthetic or de-identified records.
