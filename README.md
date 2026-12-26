# PULSE | Public Safety Urban Digital Twin

PULSE is an API-first reference service for recording public-safety incidents and exposing an operational view of incident activity across urban zones. It provides a small, persistent data layer and a GeoJSON feed that a GIS or map client can consume.

> **Operational boundary:** PULSE is a decision-support and data-integration prototype. It does not dispatch responders, control infrastructure, ingest live sensor feeds, identify people, track individuals, or make automated enforcement decisions. Use synthetic or appropriately de-identified records during evaluation.

## Features

- Responsive, same-origin operator console at `/console` with incident intake, filtering, lifecycle actions, CSV export, zone summaries, and a coordinate plot.
- Validated incident intake with category, severity, zone, optional coordinates, and timestamps.
- Controlled incident lifecycle: `open → acknowledged → dispatched → resolved`, with a `false_alarm` terminal state.
- Filtered and paginated incident queries, with bounded CSV export for GIS and reporting workflows.
- Overview counts by status, severity, and zone.
- GeoJSON `FeatureCollection` snapshot for incidents with coordinates.
- SQLite persistence with parameterized SQL, WAL mode, and indexes for common queries.
- Durable event history for incident creation and successful status changes, with SQLite append-only triggers.
- Per-request correlation IDs and privacy-conscious request logs.
- `X-API-Key` protection for all data endpoints. Production mode disables API data access until a key is configured.
- Liveness and readiness checks, security response headers, and explicit-origin CORS configuration.
- Docker image and a hardened local Compose deployment.

## Technology

- Python 3.11+
- FastAPI and Pydantic v2
- SQLite
- Uvicorn
- pytest and HTTPX for tests; Ruff for static checks

## Quick start

### 1. Create an environment

```powershell
py -3.13 -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

Python 3.11 or later is supported. The commands above use Python 3.13 on Windows.

### 2. Configure and run

Copy `.env.example` to `.env` and adjust the values for your environment. The application reads environment variables directly; the `.env` file is a template for local configuration and is not loaded automatically by Python.

```powershell
$env:PULSE_ENVIRONMENT = "development"
$env:PULSE_DATABASE_PATH = ".\\data\\pulse.db"
$env:PULSE_API_KEY = "local-development-key"
$env:PYTHONPATH = ".\\src"
uvicorn pulse.app:app --reload
```

The API is available at `http://127.0.0.1:8000`. The operator console is at `http://127.0.0.1:8000/console`; interactive API documentation is at `/docs`, and the OpenAPI document is at `/openapi.json`.

You can also run `python main.py` to start Uvicorn on `127.0.0.1:8000` without hot reload.

### 3. Verify

```powershell
$env:PYTHONPATH = ".\\src"
pytest -q
ruff check .
```

## API usage

When `PULSE_API_KEY` is configured, send it as `X-API-Key` for every `/api/v1` endpoint. Only the root and health checks are public. In development, the data API is open only when no key is configured. In production, all `/api/v1` routes return HTTP `503` until a key is configured.

Create a fictional incident:

```powershell
curl.exe -X POST "http://127.0.0.1:8000/api/v1/incidents" `
  -H "Content-Type: application/json" `
  -H "X-API-Key: local-development-key" `
  -d '{"title":"Road obstruction at junction","category":"traffic","severity":3,"description":"A fallen branch is blocking one lane.","zone_id":"CENTRAL-01","latitude":26.8467,"longitude":80.9462}'
```

Open `/console` in the browser and connect with the configured `PULSE_API_KEY`. The console stores the key in the current tab's `sessionStorage`, sends it only in the `X-API-Key` header, and clears it when disconnected. In a development instance where no key is configured, an empty key is accepted by the API.

The console supports incident creation, status transitions, per-incident event history, search, filters, paginated listing, CSV download, zone summaries and a coordinate plot of GeoJSON points. The plot is a coordinate view, not a street basemap, zone boundary layer or navigation aid.

List incidents and filter by zone, status or text query (the total-count headers support reliable pagination):

```powershell
curl.exe "http://127.0.0.1:8000/api/v1/incidents?zone_id=CENTRAL-01&status=open&q=obstruction&limit=25&offset=0" `
  -H "X-API-Key: local-development-key"
```

Export a filtered page for spreadsheet or GIS workflows (maximum 10,000 records per request):

```powershell
curl.exe -o incidents.csv "http://127.0.0.1:8000/api/v1/incidents/export.csv?zone_id=CENTRAL-01&status=open&limit=1000&offset=0" `
  -H "X-API-Key: local-development-key"
```

CSV text cells beginning with common spreadsheet formula prefixes are escaped before export. Exported incident data may still contain sensitive operational details; store and share it under your organization's data-handling rules.

Advance an incident through its workflow (replace the example ID with the returned incident ID):

```powershell
curl.exe -X PATCH "http://127.0.0.1:8000/api/v1/incidents/INCIDENT_ID/status" `
  -H "Content-Type: application/json" `
  -H "X-API-Key: local-development-key" `
  -d '{"status":"acknowledged"}'
```

Retrieve the city-level summaries, map feed, and event history:

```powershell
curl.exe "http://127.0.0.1:8000/api/v1/overview" -H "X-API-Key: local-development-key"
curl.exe "http://127.0.0.1:8000/api/v1/zones" -H "X-API-Key: local-development-key"
curl.exe "http://127.0.0.1:8000/api/v1/twin/snapshot" -H "X-API-Key: local-development-key"
curl.exe "http://127.0.0.1:8000/api/v1/incidents/INCIDENT_ID/events?limit=50&offset=0" -H "X-API-Key: local-development-key"
```

### Endpoint reference

| Method | Path | Purpose | Access |
|---|---|---|---|
| `GET` | `/` | Service metadata | Public |
| `GET` | `/health/live` | Process liveness | Public |
| `GET` | `/health/ready` | Database readiness, required indexes, and event-history triggers | Public |
| `GET` | `/api/v1/incidents` | List, search, filter, and paginate incidents; includes `X-Total-Count` and `X-Has-More` headers | API key for configured/production deployments |
| `GET` | `/console` | Same-origin browser operator console | Static application shell; API key required for protected data operations |
| `GET` | `/api/v1/incidents/export.csv` | Export a filtered page of up to 10,000 incidents as CSV | API key for configured/production deployments |
| `POST` | `/api/v1/incidents` | Create an incident | API key for configured/production deployments |
| `GET` | `/api/v1/incidents/{incident_id}` | Retrieve an incident | API key for configured/production deployments |
| `GET` | `/api/v1/incidents/{incident_id}/events` | Retrieve chronological event history | API key for configured/production deployments |
| `PATCH` | `/api/v1/incidents/{incident_id}/status` | Advance incident status | API key for configured/production deployments |
| `GET` | `/api/v1/overview` | Incident totals and breakdowns | API key for configured/production deployments |
| `GET` | `/api/v1/zones` | Incident counts grouped by zone | API key for configured/production deployments |
| `GET` | `/api/v1/twin/snapshot` | GeoJSON point features | API key for configured/production deployments |

### Incident validation and lifecycle

- `title`: 3–120 characters.
- `category`: `fire`, `medical`, `traffic`, `infrastructure`, `environmental`, `public_hazard`, or `other`.
- `severity`: integer from 1 (lowest) to 5 (highest).
- `description`: up to 1,000 characters.
- `zone_id`: optional identifier containing letters, numbers, dots, underscores, or hyphens.
- `latitude` and `longitude`: optional, but must be submitted together and stay within geographic bounds.
- Unknown request fields are rejected. There are no person-name, face, device-identifier, or individual-tracking fields in the incident schema.

Allowed status changes:

| Current status | Allowed next status |
|---|---|
| `open` | `acknowledged`, `false_alarm` |
| `acknowledged` | `dispatched`, `resolved`, `false_alarm` |
| `dispatched` | `resolved`, `false_alarm` |
| `resolved` | Terminal |
| `false_alarm` | Terminal |

A repeated request to set the current status is idempotent. An invalid transition returns HTTP `409`; a missing incident returns HTTP `404`.

Each incident has a chronological event history. Creation writes a `created` event, and each successful status change writes a `status_changed` event in the same database transaction as the incident update. A repeated status does not create another event. Use `GET /api/v1/incidents/{incident_id}/events` with `limit` (1–100, default 50) and `offset` pagination. Incidents that existed before this feature was installed do not receive invented historical events; their history begins with the first event recorded after upgrade.

The event history records the operation, prior status, resulting status, and timestamp. SQLite triggers reject ordinary `UPDATE` and `DELETE` statements against event rows. This is an application-level guard, not tamper-proof or cryptographic storage: a person with database-file owner access can alter the database or remove its triggers. It does not identify an individual operator: the shared API key is not a user identity. Add organization-managed authentication, actor attribution, and off-host immutable log retention before relying on this history for compliance or personnel investigations.

GeoJSON follows the standard coordinate order `[longitude, latitude]`. Incidents without coordinates remain available through the incident and overview APIs but are omitted from the map snapshot.

## Configuration

| Variable | Default | Description |
|---|---|---|
| `PULSE_ENVIRONMENT` | `development` | `development`, `test`, or `production` |
| `PULSE_DATABASE_PATH` | `./data/pulse.db` | SQLite database file path |
| `PULSE_API_KEY` | unset | Shared key required for all data endpoints when configured; mandatory for enabling the data API in production |
| `PULSE_CORS_ORIGINS` | empty | Comma-separated exact browser origins; wildcard `*` is rejected |
| `PULSE_PORT` | `8000` | Host port used by Docker Compose |

In development, `/api/v1` endpoints are open only when no API key is configured. When a key is configured, every data endpoint checks it using a constant-time comparison. In production, `/api/v1` endpoints return HTTP `503` until `PULSE_API_KEY` is configured; configured production keys must be at least 32 characters. The shared key is a simple deployment guard, not a replacement for enterprise identity, user roles, or audit attribution.

## Architecture

```text
HTTP client / GIS client
        |
        v
FastAPI routes and Pydantic validation
        |
        +---- incident lifecycle and access checks
        |
        v
SQLite repository
        |
        +---- incidents and incident_events tables
        +---- operational aggregate queries
        +---- GeoJSON feature generation
```

- `src/pulse/app.py`: app factory, same-origin static console, middleware, CSP/security headers, request IDs and API routes.
- `src/pulse/static/`: responsive browser console (HTML, CSS and JavaScript), with no third-party runtime assets.
- `src/pulse/config.py`: environment-backed settings.
- `src/pulse/schemas.py`: request and response validation.
- `src/pulse/repository.py`: SQLite schema, persistence, transactional event history, lifecycle constraints, summaries, and GeoJSON.
- `tests/`: API, validation, authorization, workflow, persistence, and output tests.

The browser operator console is included. Zone summaries are derived from `zone_id` values present on incidents. Actual zone polygons, basemap tiles, live sensor adapters and responder navigation are not included in the current scope.

## Docker deployment

The Compose configuration binds the service to `127.0.0.1` by default, uses a persistent named volume, runs as a non-root user, drops Linux capabilities, enables a read-only root filesystem, and provides a readiness health check.

1. Copy `.env.example` to `.env`.
2. Set a unique high-entropy `PULSE_API_KEY` in `.env` before starting the production-mode container. Keep `.env` out of source control.
3. Start the service:

```powershell
docker compose up --build -d
docker compose ps
docker compose logs -f pulse-api
```

The service listens on the configured host port, bound to loopback. Put it behind an organization-managed TLS reverse proxy or gateway with network restrictions before exposing it to other systems. The Compose file does not provision a cloud account, DNS, TLS certificates, or external monitoring.

Stop the service with `docker compose down`. The named `pulse-data` volume is retained. Do not use `docker compose down -v` unless you intentionally want to delete the local database volume.

For consistent SQLite backups and verified restores, follow [the deployment runbook](docs/DEPLOYMENT_RUNBOOK.md). The standard-library utility is included in the container at `/app/scripts/backup_sqlite.py`; copy backups off-host and encrypt them according to your retention policy.

## Testing and quality checks

```powershell
pip install -r requirements-dev.txt
$env:PYTHONPATH = ".\\src"
pytest -q
ruff check .
python -m compileall -q src tests main.py
```

GitHub Actions runs Ruff, pytest, and Python compilation on Python 3.11, 3.12, and 3.13 for pushes and pull requests targeting `main`.

## Operations and troubleshooting

Every response includes an `X-Request-ID` value. Include that value when reporting a failed request. Server logs record the request ID, HTTP method, route path, response status, and duration. They do not record request bodies, query strings, or API-key headers.

- **HTTP 401 on data routes:** send the configured `X-API-Key` value.
- **HTTP 503 on production API routes:** set a unique `PULSE_API_KEY` of at least 32 characters and restart the service.
- **HTTP 422:** check the category, severity range, zone identifier, extra fields, and paired coordinate requirement.
- **HTTP 409:** the requested status change is not allowed by the incident lifecycle.
- **Database is not ready:** verify the database path is writable by the `pulse` user and that the persistent volume is mounted. Readiness also checks that the required indexes and event-history protection triggers exist; restart the service to recreate missing schema objects.
- **Browser CORS error:** the bundled console is same-origin and does not need CORS. For a separate browser client, add its exact origin (scheme, hostname, and optional port only) to `PULSE_CORS_ORIGINS`, then restart. Paths, query strings, wildcard hosts, and non-HTTP schemes are rejected.
- **Console returns 404 or assets fail:** confirm the deployed image includes the current `src/pulse/static/` directory and that the service was rebuilt from the intended branch.
- **Port already in use:** change `PULSE_PORT` in `.env`.

Back up the SQLite database using a consistent SQLite backup procedure while the application is running. For a production installation, add tested off-host backups, retention rules, monitoring, key rotation, an enterprise identity provider, and a database migration process before operational reliance.

## Security and responsible use

See [SECURITY.md](SECURITY.md). Do not submit personal data, protected health information, detailed victim/witness identities, or sensitive operational details. Restrict access and retention according to your organization's policies. The service is not certified for emergency dispatch, critical infrastructure control, or law-enforcement decision-making.
