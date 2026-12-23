"""Validated request and response models for the PULSE API."""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class IncidentCategory(str, Enum):
    FIRE = "fire"
    MEDICAL = "medical"
    TRAFFIC = "traffic"
    INFRASTRUCTURE = "infrastructure"
    ENVIRONMENTAL = "environmental"
    PUBLIC_HAZARD = "public_hazard"
    OTHER = "other"


class IncidentStatus(str, Enum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    DISPATCHED = "dispatched"
    RESOLVED = "resolved"
    FALSE_ALARM = "false_alarm"


class IncidentEventType(str, Enum):
    CREATED = "created"
    STATUS_CHANGED = "status_changed"


class IncidentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=3, max_length=120)
    category: IncidentCategory
    severity: int = Field(ge=1, le=5, description="1 is lowest severity; 5 is highest severity")
    description: str = Field(default="", max_length=1000)
    zone_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$",
    )
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def validate_coordinate_pair(self) -> IncidentCreate:
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be supplied together")
        return self


class IncidentStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: IncidentStatus


class IncidentResponse(BaseModel):
    id: str
    title: str
    category: IncidentCategory
    severity: int
    status: IncidentStatus
    description: str
    zone_id: str | None
    latitude: float | None
    longitude: float | None
    reported_at: datetime
    updated_at: datetime


class HealthResponse(BaseModel):
    status: str
    service: str


class OverviewResponse(BaseModel):
    total_incidents: int
    active_incidents: int
    resolved_incidents: int
    by_status: dict[str, int]
    by_severity: dict[str, int]
    by_zone: list[dict[str, int | str]]


class IncidentEventResponse(BaseModel):
    id: int
    incident_id: str
    event_type: IncidentEventType
    from_status: IncidentStatus | None
    to_status: IncidentStatus
    occurred_at: datetime
