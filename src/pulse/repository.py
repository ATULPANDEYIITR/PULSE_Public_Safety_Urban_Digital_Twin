"""SQLite persistence for incidents and digital-twin summaries."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator
from uuid import uuid4

from pulse.schemas import IncidentCreate, IncidentStatus


class IncidentNotFound(Exception):
    """Raised when an incident identifier does not exist."""


class InvalidStatusTransition(Exception):
    """Raised when an incident status transition is not allowed."""


_ALLOWED_TRANSITIONS: dict[IncidentStatus, set[IncidentStatus]] = {
    IncidentStatus.OPEN: {
        IncidentStatus.ACKNOWLEDGED,
        IncidentStatus.FALSE_ALARM,
    },
    IncidentStatus.ACKNOWLEDGED: {
        IncidentStatus.DISPATCHED,
        IncidentStatus.RESOLVED,
        IncidentStatus.FALSE_ALARM,
    },
    IncidentStatus.DISPATCHED: {
        IncidentStatus.RESOLVED,
        IncidentStatus.FALSE_ALARM,
    },
    IncidentStatus.RESOLVED: set(),
    IncidentStatus.FALSE_ALARM: set(),
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class SQLiteRepository:
    """Small SQLite repository; each operation owns and closes its connection."""

    def __init__(self, database_path: str) -> None:
        self.database_path = database_path
        self._memory_uri: str | None = None
        self._memory_keeper: sqlite3.Connection | None = None
        if database_path == ":memory:":
            self._memory_uri = f"file:pulse-{uuid4().hex}?mode=memory&cache=shared"
            self._memory_keeper = sqlite3.connect(
                self._memory_uri,
                uri=True,
                timeout=10,
                check_same_thread=False,
            )

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        if self._memory_uri is not None:
            connection = sqlite3.connect(
                self._memory_uri,
                uri=True,
                timeout=10,
                check_same_thread=False,
            )
        else:
            Path(self.database_path).expanduser().resolve().parent.mkdir(
                parents=True, exist_ok=True
            )
            connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def close(self) -> None:
        """Release the keeper connection used by a shared in-memory database."""
        if self._memory_keeper is not None:
            self._memory_keeper.close()
            self._memory_keeper = None

    def initialize(self) -> None:
        with self._connection() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS incidents (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL,
                    severity INTEGER NOT NULL CHECK (severity BETWEEN 1 AND 5),
                    status TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    zone_id TEXT,
                    latitude REAL,
                    longitude REAL,
                    reported_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    CHECK ((latitude IS NULL AND longitude IS NULL)
                        OR (latitude IS NOT NULL AND longitude IS NOT NULL))
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_incidents_reported_at ON incidents(reported_at DESC)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_incidents_zone_status ON incidents(zone_id, status)"
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS incident_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    incident_id TEXT NOT NULL REFERENCES incidents(id) ON DELETE RESTRICT,
                    event_type TEXT NOT NULL CHECK (
                        event_type IN ('created', 'status_changed')
                    ),
                    from_status TEXT,
                    to_status TEXT NOT NULL CHECK (
                        to_status IN (
                            'open', 'acknowledged', 'dispatched', 'resolved', 'false_alarm'
                        )
                    ),
                    occurred_at TEXT NOT NULL,
                    CHECK (
                        (event_type = 'created' AND from_status IS NULL AND to_status = 'open')
                        OR
                        (event_type = 'status_changed' AND from_status IS NOT NULL)
                    )
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_incident_events_incident_id "
                "ON incident_events(incident_id, id)"
            )
            connection.execute(
                """
                CREATE TRIGGER IF NOT EXISTS incident_events_prevent_update
                BEFORE UPDATE ON incident_events
                BEGIN
                    SELECT RAISE(ABORT, 'incident_events is append-only');
                END
                """
            )
            connection.execute(
                """
                CREATE TRIGGER IF NOT EXISTS incident_events_prevent_delete
                BEFORE DELETE ON incident_events
                BEGIN
                    SELECT RAISE(ABORT, 'incident_events is append-only');
                END
                """
            )

    @staticmethod
    def _to_dict(row: sqlite3.Row) -> dict[str, object]:
        return dict(row)

    def check(self) -> bool:
        required_objects = {
            ("table", "incidents"),
            ("table", "incident_events"),
            ("index", "idx_incidents_reported_at"),
            ("index", "idx_incidents_zone_status"),
            ("index", "idx_incident_events_incident_id"),
            ("trigger", "incident_events_prevent_update"),
            ("trigger", "incident_events_prevent_delete"),
        }
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT type, name
                FROM sqlite_master
                WHERE name IN (
                    'incidents',
                    'incident_events',
                    'idx_incidents_reported_at',
                    'idx_incidents_zone_status',
                    'idx_incident_events_incident_id',
                    'incident_events_prevent_update',
                    'incident_events_prevent_delete'
                )
                """
            ).fetchall()
            available_objects = {(row["type"], row["name"]) for row in rows}
            if not required_objects.issubset(available_objects):
                raise sqlite3.DatabaseError("Required application schema objects are missing")
            connection.execute("SELECT 1").fetchone()
        return True

    def create_incident(self, incident: IncidentCreate) -> dict[str, object]:
        incident_id = str(uuid4())
        timestamp = _utc_now()
        values = incident.model_dump(mode="json")
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO incidents (
                    id, title, category, severity, status, description, zone_id,
                    latitude, longitude, reported_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    incident_id,
                    values["title"],
                    values["category"],
                    values["severity"],
                    IncidentStatus.OPEN.value,
                    values["description"],
                    values["zone_id"],
                    values["latitude"],
                    values["longitude"],
                    timestamp,
                    timestamp,
                ),
            )
            connection.execute(
                """
                INSERT INTO incident_events (
                    incident_id, event_type, from_status, to_status, occurred_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    incident_id,
                    "created",
                    None,
                    IncidentStatus.OPEN.value,
                    timestamp,
                ),
            )
            row = connection.execute(
                "SELECT * FROM incidents WHERE id = ?", (incident_id,)
            ).fetchone()
        if row is None:
            raise RuntimeError("Incident was inserted but could not be retrieved")
        return self._to_dict(row)

    def get_incident(self, incident_id: str) -> dict[str, object] | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT * FROM incidents WHERE id = ?", (incident_id,)
            ).fetchone()
        return self._to_dict(row) if row is not None else None

    @staticmethod
    def _incident_filter_sql(
        *,
        status: IncidentStatus | None,
        severity: int | None,
        zone_id: str | None,
        search: str | None,
    ) -> tuple[str, list[object]]:
        clauses: list[str] = []
        parameters: list[object] = []
        if status is not None:
            clauses.append("status = ?")
            parameters.append(status.value)
        if severity is not None:
            clauses.append("severity = ?")
            parameters.append(severity)
        if zone_id is not None:
            clauses.append("zone_id = ?")
            parameters.append(zone_id)
        normalized_search = search.strip() if search else ""
        if normalized_search:
            clauses.append(
                "instr(lower(title || ' ' || description || ' ' || coalesce(zone_id, '')), lower(?)) > 0"
            )
            parameters.append(normalized_search)
        where_clause = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        return where_clause, parameters

    def list_incidents(
        self,
        *,
        status: IncidentStatus | None,
        severity: int | None,
        zone_id: str | None,
        limit: int,
        offset: int,
        search: str | None = None,
    ) -> list[dict[str, object]]:
        where_clause, parameters = self._incident_filter_sql(
            status=status,
            severity=severity,
            zone_id=zone_id,
            search=search,
        )
        parameters.extend((limit, offset))
        with self._connection() as connection:
            rows = connection.execute(
                f"SELECT * FROM incidents {where_clause} "
                "ORDER BY reported_at DESC, id ASC LIMIT ? OFFSET ?",
                parameters,
            ).fetchall()
        return [self._to_dict(row) for row in rows]

    def count_incidents(
        self,
        *,
        status: IncidentStatus | None = None,
        severity: int | None = None,
        zone_id: str | None = None,
        search: str | None = None,
    ) -> int:
        """Count incidents matching the same filters as list_incidents."""
        where_clause, parameters = self._incident_filter_sql(
            status=status,
            severity=severity,
            zone_id=zone_id,
            search=search,
        )
        with self._connection() as connection:
            row = connection.execute(
                f"SELECT COUNT(*) FROM incidents {where_clause}",
                parameters,
            ).fetchone()
        return int(row[0])

    def transition_status(
        self, incident_id: str, new_status: IncidentStatus
    ) -> dict[str, object]:
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT * FROM incidents WHERE id = ?", (incident_id,)
            ).fetchone()
            if row is None:
                raise IncidentNotFound(incident_id)
            current_status = IncidentStatus(row["status"])
            if new_status == current_status:
                return self._to_dict(row)
            if new_status not in _ALLOWED_TRANSITIONS[current_status]:
                raise InvalidStatusTransition(
                    f"Cannot move an incident from {current_status.value} to {new_status.value}"
                )
            updated_at = _utc_now()
            connection.execute(
                "UPDATE incidents SET status = ?, updated_at = ? WHERE id = ?",
                (new_status.value, updated_at, incident_id),
            )
            connection.execute(
                """
                INSERT INTO incident_events (
                    incident_id, event_type, from_status, to_status, occurred_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    incident_id,
                    "status_changed",
                    current_status.value,
                    new_status.value,
                    updated_at,
                ),
            )
            updated = connection.execute(
                "SELECT * FROM incidents WHERE id = ?", (incident_id,)
            ).fetchone()
        if updated is None:
            raise RuntimeError("Incident update completed but could not be retrieved")
        return self._to_dict(updated)

    def get_incident_events(
        self, incident_id: str, *, limit: int, offset: int
    ) -> list[dict[str, object]] | None:
        """Return a paginated, chronological event history or None for a missing incident."""
        with self._connection() as connection:
            exists = connection.execute(
                "SELECT 1 FROM incidents WHERE id = ?", (incident_id,)
            ).fetchone()
            if exists is None:
                return None
            rows = connection.execute(
                """
                SELECT id, incident_id, event_type, from_status, to_status, occurred_at
                FROM incident_events
                WHERE incident_id = ?
                ORDER BY id ASC
                LIMIT ? OFFSET ?
                """,
                (incident_id, limit, offset),
            ).fetchall()
        return [self._to_dict(row) for row in rows]

    def overview(self) -> dict[str, object]:
        with self._connection() as connection:
            total = connection.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
            by_status_rows = connection.execute(
                "SELECT status, COUNT(*) AS count FROM incidents GROUP BY status"
            ).fetchall()
            by_severity_rows = connection.execute(
                "SELECT severity, COUNT(*) AS count FROM incidents GROUP BY severity"
            ).fetchall()
            by_zone_rows = connection.execute(
                """
                SELECT zone_id, COUNT(*) AS incident_count
                FROM incidents
                WHERE zone_id IS NOT NULL
                GROUP BY zone_id
                ORDER BY incident_count DESC, zone_id ASC
                """
            ).fetchall()
        by_status = {status.value: 0 for status in IncidentStatus}
        by_status.update({row["status"]: row["count"] for row in by_status_rows})
        by_severity = {str(severity): 0 for severity in range(1, 6)}
        by_severity.update({str(row["severity"]): row["count"] for row in by_severity_rows})
        resolved = by_status[IncidentStatus.RESOLVED.value]
        false_alarms = by_status[IncidentStatus.FALSE_ALARM.value]
        return {
            "total_incidents": total,
            "active_incidents": total - resolved - false_alarms,
            "resolved_incidents": resolved,
            "by_status": by_status,
            "by_severity": by_severity,
            "by_zone": [
                {"zone_id": row["zone_id"], "incident_count": row["incident_count"]}
                for row in by_zone_rows
            ],
        }

    def geo_features(self) -> list[dict[str, object]]:
        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT id, title, category, severity, status, zone_id,
                       latitude, longitude, reported_at
                FROM incidents
                WHERE latitude IS NOT NULL AND longitude IS NOT NULL
                ORDER BY reported_at DESC, id ASC
                """
            ).fetchall()
        features: list[dict[str, object]] = []
        for row in rows:
            features.append(
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "Point",
                        "coordinates": [row["longitude"], row["latitude"]],
                    },
                    "properties": {
                        "id": row["id"],
                        "title": row["title"],
                        "category": row["category"],
                        "severity": row["severity"],
                        "status": row["status"],
                        "zone_id": row["zone_id"],
                        "reported_at": row["reported_at"],
                    },
                }
            )
        return features
