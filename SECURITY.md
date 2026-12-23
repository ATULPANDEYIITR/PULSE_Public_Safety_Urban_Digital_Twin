# Security policy

## Supported deployment

The current `main` branch is the supported line. Report vulnerabilities through GitHub's private vulnerability reporting feature when it is enabled for this repository. Do not include live incident data, API keys, or sensitive operational details in a public issue.

## Security controls

- All `/api/v1` data endpoints accept a shared `X-API-Key`; when configured, comparison uses a constant-time function.
- Production mode rejects API data access until `PULSE_API_KEY` is configured; production keys must be at least 32 characters.
- Unknown request fields are rejected; incident records do not define person-identifying attributes.
- SQLite statements use bound parameters; lifecycle updates and their event-history inserts execute atomically.
- Event history records creation and status transitions. It does not record an authenticated human or service identity, and must not be treated as a user-attributed audit log.
- CORS accepts only explicit HTTP/HTTPS origins and rejects wildcard hosts, URL paths, user information, query strings, and fragments.
- The Compose deployment runs non-root with a read-only root filesystem, dropped Linux capabilities, and a loopback-only host binding.

## Deployment requirements

Before connecting real operational systems, add organization-managed authentication and role-based authorization, TLS termination, audit attribution, key rotation, tested backups, monitoring, retention controls, and a reviewed data-protection impact assessment. The shared API key is not a user identity system.

Do not send personal data, protected health information, or confidential operational details to an evaluation deployment. Use synthetic or de-identified records.
