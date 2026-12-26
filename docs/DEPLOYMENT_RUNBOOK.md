# PULSE deployment and recovery runbook

This runbook describes a single-node Docker Compose deployment of the PULSE reference application. It does not provide high availability, organization-managed identity, TLS certificates, an external database, or tamper-resistant audit retention.

## Deployment prerequisites

- A supported Docker Engine and Docker Compose v2 installation.
- A host with restricted administrator access and sufficient disk capacity for the SQLite database and backups.
- An organization-managed TLS reverse proxy or gateway for any access beyond the host.
- A unique production API key stored in an approved secret manager or protected .env file.

Use synthetic or appropriately de-identified records until the organization's security, privacy, retention and operational reviews are complete.

## 1. Configure production access

From the repository root, run in PowerShell:

    Copy-Item .env.example .env
    $env:PULSE_API_KEY = (python -c "import secrets; print(secrets.token_urlsafe(48))")
    Write-Output $env:PULSE_API_KEY

Copy the generated value into .env as PULSE_API_KEY=... . Ensure the file is not committed. Use a different key for each environment and rotate it through the organization's secret-management process.

Set these values in .env:

    PULSE_ENVIRONMENT=production
    PULSE_DATABASE_PATH=/data/pulse.db
    PULSE_API_KEY=<unique-secret-of-at-least-32-characters>
    PULSE_CORS_ORIGINS=
    PULSE_PORT=8000

The bundled console is same-origin, so a separate CORS origin is not needed for the console. Do not put credentials in URLs, query strings, JavaScript source, or source control.

## 2. Validate and start the service

    docker compose config --quiet
    docker compose up --build -d
    docker compose ps
    docker compose logs --tail 100 pulse-api

Verify liveness and readiness from the host:

    Invoke-RestMethod http://127.0.0.1:8000/health/live
    Invoke-RestMethod http://127.0.0.1:8000/health/ready

Open the operator console at http://127.0.0.1:8000/console. Enter the production API key in the connection panel. The console keeps it in the current browser tab's sessionStorage and clears it when disconnected.

## 3. Network and proxy requirements

Compose binds the published port to 127.0.0.1. Keep that restriction when placing a reverse proxy on the same host. Configure the proxy to:

- Terminate TLS with a currently supported TLS configuration and valid certificate.
- Forward requests only to the loopback-bound application port.
- Preserve the original host and request scheme correctly.
- Add HSTS after confirming the HTTPS deployment and domain configuration.
- Apply request-size limits, connection/time limits and rate limits appropriate to the environment.
- Restrict network access to approved users and systems.

Do not publish port 8000 directly to an untrusted network. Do not expose the service to public internet access using only the shared API key.

## 4. Operational checks

Useful commands:

    docker compose ps
    docker compose logs --since 30m pulse-api
    Invoke-RestMethod http://127.0.0.1:8000/health/ready

Every HTTP response includes X-Request-ID. Record that identifier when reporting an application error. Logs avoid recording request bodies, query strings and API-key headers.

The liveness endpoint reports process availability. Readiness checks the SQLite tables, indexes and event-history protection triggers. Neither endpoint replaces monitoring of disk capacity, backup completion, proxy availability or host health.

## 5. Create a consistent database backup

The backup tool uses SQLite's online backup API, so it can create a consistent snapshot while the service is running. The backup is integrity-checked and written atomically.

PowerShell:

    $backupPath = (docker compose exec -T pulse-api python /app/scripts/backup_sqlite.py --database /data/pulse.db --output-dir /data/backups).Trim()
    $containerId = (docker compose ps -q pulse-api).Trim()
    New-Item -ItemType Directory -Force .\backups | Out-Null
    docker cp ($containerId + ":" + $backupPath) .\backups\

Linux:

    BACKUP_PATH=$(docker compose exec -T pulse-api python /app/scripts/backup_sqlite.py --database /data/pulse.db --output-dir /data/backups)
    CONTAINER_ID=$(docker compose ps -q pulse-api)
    mkdir -p ./backups
    docker cp "$CONTAINER_ID:$BACKUP_PATH" ./backups/

Copy the resulting file to approved off-host storage, encrypt it at rest and in transit, restrict access, and apply documented retention. The utility does not encrypt backups or upload them to a remote service. Local backups in the Docker volume alone are not disaster recovery.

## 6. Restore a verified backup

Test restore procedures in a non-production environment first. Stop the application before restoring so no process can write to the database or its WAL files.

PowerShell example, where BACKUP_FILENAME is the actual file name in the local backups folder:

    docker compose stop pulse-api
    $backupDirectory = (Resolve-Path .\backups).Path
    docker compose run --rm --no-deps --volume ($backupDirectory + ":/restore:ro") --entrypoint python pulse-api /app/scripts/backup_sqlite.py --database /data/pulse.db --restore-from /restore/BACKUP_FILENAME
    docker compose up -d pulse-api
    Invoke-RestMethod http://127.0.0.1:8000/health/ready

The restore utility verifies the backup before atomically replacing the target file. Keep a separate pre-restore copy of the current database before any production restore. Verify key records and API workflows after recovery.

## 7. Upgrade and rollback

After changes are approved and merged to the release branch:

    git fetch origin
    git switch main
    git pull --ff-only
    docker compose up --build -d
    docker compose ps
    Invoke-RestMethod http://127.0.0.1:8000/health/ready

Before an application upgrade, create and export a database backup. Retain the previous known-good image and source revision. For rollback, stop the service, deploy the previous image/revision, and restore a compatible database backup only when the schema or data changes require it.

## 8. Production limitations

Before operational reliance, complete organization-managed authentication and role-based authorization, actor-attributed audit events, off-host immutable audit retention, key rotation, restore drills, encrypted off-site backups, monitoring and alerting, rate limiting at the gateway, retention controls, and a documented security/privacy assessment.

PULSE remains a decision-support reference product. It is not a certified emergency dispatch, critical-infrastructure control, or law-enforcement decision system.
