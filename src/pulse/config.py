"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit


def _normalize_origin(origin: str) -> str:
    candidate = origin.strip().rstrip("/")
    parsed = urlsplit(candidate)
    try:
        parsed.port
    except ValueError as exc:
        raise ValueError(f"Invalid CORS origin: {origin}") from exc
    if (
        parsed.scheme.lower() not in {"http", "https"}
        or not parsed.hostname
        or "*" in parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
        or any(character.isspace() for character in parsed.netloc)
    ):
        raise ValueError(f"CORS entries must be HTTP or HTTPS origins without paths: {origin}")
    return candidate


def _parse_origins(raw_value: str) -> tuple[str, ...]:
    origins = tuple(origin.strip() for origin in raw_value.split(",") if origin.strip())
    if "*" in origins:
        raise ValueError("PULSE_CORS_ORIGINS must list explicit origins; wildcard is not allowed")
    return tuple(dict.fromkeys(_normalize_origin(origin) for origin in origins))


@dataclass(frozen=True, slots=True)
class Settings:
    """Runtime settings for the PULSE API."""

    environment: str = "development"
    database_path: str = "./data/pulse.db"
    api_key: str | None = None
    cors_origins: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.environment not in {"development", "test", "production"}:
            raise ValueError("environment must be development, test, or production")
        if not self.database_path:
            raise ValueError("database_path must not be empty")
        if self.environment == "production" and self.api_key and len(self.api_key) < 32:
            raise ValueError("PULSE_API_KEY must contain at least 32 characters in production")
        if "*" in self.cors_origins:
            raise ValueError("CORS origins must be explicit; wildcard is not allowed")
        normalized_origins = tuple(
            dict.fromkeys(_normalize_origin(origin) for origin in self.cors_origins)
        )
        object.__setattr__(self, "cors_origins", normalized_origins)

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
