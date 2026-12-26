"""FastAPI application factory and HTTP endpoints."""

from __future__ import annotations

import csv
import hmac
import io
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Iterator
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from pulse import __version__
from pulse.config import Settings
from pulse.repository import IncidentNotFound, InvalidStatusTransition, SQLiteRepository
from pulse.schemas import (
    HealthResponse,
    IncidentCreate,
    IncidentEventResponse,
    IncidentResponse,
    IncidentStatus,
    IncidentStatusUpdate,
    OverviewResponse,
)

logger = logging.getLogger("pulse.http")

_CSV_COLUMNS = (
    "id",
    "title",
    "category",
    "severity",
    "status",
    "description",
    "zone_id",
    "latitude",
    "longitude",
    "reported_at",
    "updated_at",
)
_CSV_TEXT_COLUMNS = frozenset(
    {"id", "title", "category", "status", "description", "zone_id", "reported_at", "updated_at"}
)


def _spreadsheet_safe_text(value: object) -> str:
    """Prefix spreadsheet formula-like text so exports open as data, not formulas."""
    text_value = "" if value is None else str(value)
    first_non_whitespace = text_value.lstrip()
    if (
        first_non_whitespace.startswith(("=", "+", "-", "@"))
        or text_value.startswith(("\t", "\r"))
    ):
        return "'" + text_value
    return text_value


def _iter_incident_csv(rows: list[dict[str, object]]) -> Iterator[str]:
    """Yield a bounded incident export one CSV record at a time."""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(_CSV_COLUMNS)
    yield buffer.getvalue()
    buffer.seek(0)
    buffer.truncate(0)

    for row in rows:
        values: list[object] = []
        for column in _CSV_COLUMNS:
            value = row.get(column)
            if column in _CSV_TEXT_COLUMNS:
                value = _spreadsheet_safe_text(value)
            values.append(value)
        writer.writerow(values)
        yield buffer.getvalue()
        buffer.seek(0)
        buffer.truncate(0)


def create_app(
    *,
    database_path: str | Path | None = None,
    api_key: str | None = None,
    environment: str | None = None,
    cors_origins: tuple[str, ...] | list[str] | None = None,
) -> FastAPI:
    """Create an independently configurable PULSE application instance."""
    settings = Settings.from_environment()
    if database_path is not None:
        settings = Settings(
            environment=environment or settings.environment,
            database_path=str(database_path),
            api_key=api_key if api_key is not None else settings.api_key,
            cors_origins=tuple(cors_origins) if cors_origins is not None else settings.cors_origins,
        )
    elif any(value is not None for value in (api_key, environment, cors_origins)):
        settings = Settings(
            environment=environment or settings.environment,
            database_path=settings.database_path,
            api_key=api_key if api_key is not None else settings.api_key,
            cors_origins=tuple(cors_origins) if cors_origins is not None else settings.cors_origins,
        )

    repository = SQLiteRepository(settings.database_path)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        try:
            repository.initialize()
            yield
        finally:
            repository.close()

    application = FastAPI(
        title="PULSE Public Safety Urban Digital Twin API",
        description=(
            "An API-first reference service for public-safety incident operations, "
            "zone summaries, and GeoJSON map snapshots. It does not track individuals "
            "or make automated enforcement decisions."
        ),
        version=__version__,
        lifespan=lifespan,
    )
    application.state.repository = repository
    application.state.settings = settings

    static_directory = Path(__file__).resolve().parent / "static"
    application.mount("/assets", StaticFiles(directory=static_directory), name="assets")

    if settings.cors_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_credentials=False,
            allow_methods=["GET", "POST", "PATCH"],
            allow_headers=["Content-Type", "X-API-Key"],
            expose_headers=["X-Request-ID", "X-Total-Count", "X-Has-More"],
        )

    @application.middleware("http")
    async def security_headers(request: Request, call_next):
        request_id = str(uuid4())
        request.state.request_id = request_id
        started_at = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            logger.exception(
                "request_failed request_id=%s method=%s path=%s duration_ms=%.2f",
                request_id,
                request.method,
                request.url.path,
                (time.perf_counter() - started_at) * 1000,
            )
            raise

        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        # The first-party operator console and its assets use a strict CSP.
        # FastAPI's generated Swagger/ReDoc pages load framework documentation
        # assets from a CDN and are intentionally not given this self-only policy.
        if request.url.path == "/console" or request.url.path.startswith("/assets/"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; base-uri 'self'; object-src 'none'; "
                "frame-ancestors 'none'; form-action 'self'; img-src 'self' data:; "
                "style-src 'self'; script-src 'self'; connect-src 'self'"
            )
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "request_completed request_id=%s method=%s path=%s status_code=%s duration_ms=%.2f",
            request_id,
            request.method,
            request.url.path,
            response.status_code,
            (time.perf_counter() - started_at) * 1000,
        )
        return response

    def require_api_access(
        request: Request,
        x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
    ) -> None:
        current_settings: Settings = request.app.state.settings
        if current_settings.environment == "production" and not current_settings.api_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="API data access is disabled until PULSE_API_KEY is configured",
            )
        if current_settings.api_key and not hmac.compare_digest(
            current_settings.api_key, x_api_key or ""
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="A valid X-API-Key header is required",
                headers={"WWW-Authenticate": "ApiKey"},
            )

    @application.get("/", tags=["system"])
    def root() -> dict[str, str]:
        return {
            "service": "PULSE Public Safety Urban Digital Twin",
            "version": __version__,
            "docs": "/docs",
            "console": "/console",
            "health": "/health/ready",
        }

    @application.get("/console", include_in_schema=False, tags=["system"])
    def operator_console() -> FileResponse:
        """Serve the same-origin operator console."""
        return FileResponse(static_directory / "index.html")

    @application.get("/health/live", response_model=HealthResponse, tags=["health"])
    def liveness() -> dict[str, str]:
        return {"status": "ok", "service": "pulse"}

    @application.get("/health/ready", response_model=HealthResponse, tags=["health"])
    def readiness(request: Request) -> dict[str, str]:
        try:
            request.app.state.repository.check()
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Database is not ready",
            ) from exc
        return {"status": "ready", "service": "pulse"}

    @application.get(
        "/api/v1/incidents",
        response_model=list[IncidentResponse],
        tags=["incidents"],
        dependencies=[Depends(require_api_access)],
    )
    def list_incidents(
        request: Request,
        response: Response,
        incident_status: Annotated[IncidentStatus | None, Query(alias="status")] = None,
        severity: Annotated[int | None, Query(ge=1, le=5)] = None,
        zone_id: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
        search: Annotated[str | None, Query(alias="q", min_length=1, max_length=120)] = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> list[dict[str, object]]:
        repository: SQLiteRepository = request.app.state.repository
        normalized_search = search.strip() if search and search.strip() else None
        filters = {
            "status": incident_status,
            "severity": severity,
            "zone_id": zone_id,
            "search": normalized_search,
        }
        rows = repository.list_incidents(**filters, limit=limit, offset=offset)
        total = repository.count_incidents(**filters)
        response.headers["X-Total-Count"] = str(total)
        response.headers["X-Has-More"] = str(offset + len(rows) < total).lower()
        return rows

    @application.get(
        "/api/v1/incidents/export.csv",
        response_class=StreamingResponse,
        tags=["incidents"],
        dependencies=[Depends(require_api_access)],
    )
    def export_incidents_csv(
        request: Request,
        incident_status: Annotated[IncidentStatus | None, Query(alias="status")] = None,
        severity: Annotated[int | None, Query(ge=1, le=5)] = None,
        zone_id: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
        search: Annotated[str | None, Query(alias="q", min_length=1, max_length=120)] = None,
        limit: Annotated[int, Query(ge=1, le=10000)] = 1000,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> StreamingResponse:
        """Export a filtered, bounded page of incidents for GIS and reporting workflows."""
        rows = request.app.state.repository.list_incidents(
            status=incident_status,
            severity=severity,
            zone_id=zone_id,
            search=search.strip() if search and search.strip() else None,
            limit=limit,
            offset=offset,
        )
        return StreamingResponse(
            _iter_incident_csv(rows),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="pulse-incidents.csv"'},
        )

    @application.post(
        "/api/v1/incidents",
        response_model=IncidentResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["incidents"],
        dependencies=[Depends(require_api_access)],
    )
    def create_incident(payload: IncidentCreate, request: Request) -> dict[str, object]:
        return request.app.state.repository.create_incident(payload)

    @application.get(
        "/api/v1/incidents/{incident_id}",
        response_model=IncidentResponse,
        tags=["incidents"],
        dependencies=[Depends(require_api_access)],
    )
    def get_incident(incident_id: str, request: Request) -> dict[str, object]:
        incident = request.app.state.repository.get_incident(incident_id)
        if incident is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
        return incident

    @application.get(
        "/api/v1/incidents/{incident_id}/events",
        response_model=list[IncidentEventResponse],
        tags=["incidents"],
        dependencies=[Depends(require_api_access)],
    )
    def incident_events(
        incident_id: str,
        request: Request,
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> list[dict[str, object]]:
        events = request.app.state.repository.get_incident_events(
            incident_id, limit=limit, offset=offset
        )
        if events is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
        return events

    @application.patch(
        "/api/v1/incidents/{incident_id}/status",
        response_model=IncidentResponse,
        tags=["incidents"],
        dependencies=[Depends(require_api_access)],
    )
    def update_incident_status(
        incident_id: str,
        payload: IncidentStatusUpdate,
        request: Request,
    ) -> dict[str, object]:
        try:
            return request.app.state.repository.transition_status(incident_id, payload.status)
        except IncidentNotFound as exc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found"
            ) from exc
        except InvalidStatusTransition as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    @application.get(
        "/api/v1/overview",
        response_model=OverviewResponse,
        tags=["digital twin"],
        dependencies=[Depends(require_api_access)],
    )
    def overview(request: Request) -> dict[str, object]:
        return request.app.state.repository.overview()

    @application.get(
        "/api/v1/zones",
        tags=["digital twin"],
        dependencies=[Depends(require_api_access)],
    )
    def zones(request: Request) -> dict[str, object]:
        summary = request.app.state.repository.overview()
        return {"zones": summary["by_zone"]}

    @application.get(
        "/api/v1/twin/snapshot",
        tags=["digital twin"],
        dependencies=[Depends(require_api_access)],
    )
    def twin_snapshot(request: Request) -> dict[str, object]:
        return {
            "type": "FeatureCollection",
            "features": request.app.state.repository.geo_features(),
        }

    return application


app = create_app()
