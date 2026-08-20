"""Environment contracts for the ChirpStack sensor-ingestion service."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping

from map.environment import bounded_int


class ConfigurationError(ValueError):
    """Raised when sensor-ingestion runtime configuration is incomplete."""


@dataclass(frozen=True)
class PostgresSettings:
    """Connection settings for the existing IHV-CENIC Postgres database."""

    host: str
    port: int
    database: str
    user: str
    password: str


@dataclass(frozen=True)
class SensorIngestionSettings:
    """Validated settings for authenticated ChirpStack HTTP delivery."""

    token: str
    postgres: PostgresSettings
    max_event_bytes: int

    @classmethod
    def from_env(
        cls,
        environ: Mapping[str, str] | None = None,
    ) -> "SensorIngestionSettings":
        """Load the fail-closed service settings from environment variables."""

        values = os.environ if environ is None else environ
        return cls(
            token=_required(values, "SENSOR_INGESTION_TOKEN"),
            postgres=PostgresSettings(
                host=_required(values, "SENSOR_INGESTION_POSTGRES_HOST"),
                port=bounded_int(
                    values,
                    "SENSOR_INGESTION_POSTGRES_PORT",
                    default=5432,
                    minimum=1,
                    maximum=65535,
                    error_type=ConfigurationError,
                ),
                database=_required(values, "SENSOR_INGESTION_POSTGRES_DATABASE"),
                user=_required(values, "SENSOR_INGESTION_POSTGRES_USER"),
                password=_required(values, "SENSOR_INGESTION_POSTGRES_PASSWORD"),
            ),
            max_event_bytes=bounded_int(
                values,
                "SENSOR_INGESTION_MAX_EVENT_BYTES",
                default=1024 * 1024,
                minimum=1024,
                maximum=16 * 1024 * 1024,
                error_type=ConfigurationError,
            ),
        )


def _required(values: Mapping[str, str], name: str) -> str:
    value = values.get(name, "").strip()
    if not value:
        raise ConfigurationError(f"{name} is required")
    return value


__all__ = [
    "ConfigurationError",
    "PostgresSettings",
    "SensorIngestionSettings",
]
