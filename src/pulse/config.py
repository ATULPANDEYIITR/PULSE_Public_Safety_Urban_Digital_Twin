"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _parse_origins(raw_value: str) -> tuple[str, ...]:
    origins = tuple(origin.strip().rstrip("/") for origin in raw_value.split(",") if origin.strip())
    if "*" in origins:
        raise ValueError("PULSE_CORS_ORIGINS must list explicit origins; wildcard is not allowed")
    return origins


@dataclass(frozen=True, slots=True)
class Settings:
    """Runtime settings for the PULSE API."""

    environment: str = "development"
    database_path: str = "./data/pulse.db"
    api_key: str | None = None
    cors_origins: tuple[str, ...] = ()

    @classmethod
    def from_environment(cls) -> Settings:
        environment = os.getenv("PULSE_ENVIRONMENT", "development").strip().lower()
        if environment not in {"development", "test", "production"}:
            raise ValueError("PULSE_ENVIRONMENT must be development, test, or production")

        database_path = os.getenv("PULSE_DATABASE_PATH", "./data/pulse.db").strip()
        if not database_path:
            raise ValueError("PULSE_DATABASE_PATH must not be empty")

        api_key = os.getenv("PULSE_API_KEY") or None
        cors_origins = _parse_origins(os.getenv("PULSE_CORS_ORIGINS", ""))
        return cls(
            environment=environment,
            database_path=str(Path(database_path)),
            api_key=api_key,
            cors_origins=cors_origins,
        )
