"""Environment contracts for the ChirpStack sensor-ingestion service."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import partial
from typing import Mapping

from map.environment import bounded_int, required_text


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
    postgres_connect_timeout_seconds: int
    postgres_statement_timeout_ms: int
    postgres_lock_timeout_ms: int

    @classmethod
    def from_env(
        cls,
        environ: Mapping[str, str] | None = None,
    ) -> "SensorIngestionSettings":
        """Load the fail-closed service settings from environment variables."""

        values = os.environ if environ is None else environ
        required = partial(required_text, values, error_type=ConfigurationError)
        return cls(
            token=required("SENSOR_INGESTION_TOKEN"),
            postgres=PostgresSettings(
                host=required("SENSOR_INGESTION_POSTGRES_HOST"),
                port=bounded_int(
                    values,
                    "SENSOR_INGESTION_POSTGRES_PORT",
                    default=5432,
                    minimum=1,
                    maximum=65535,
                    error_type=ConfigurationError,
                ),
                database=required("SENSOR_INGESTION_POSTGRES_DATABASE"),
                user=required("SENSOR_INGESTION_POSTGRES_USER"),
                password=required("SENSOR_INGESTION_POSTGRES_PASSWORD"),
            ),
            max_event_bytes=bounded_int(
                values,
                "SENSOR_INGESTION_MAX_EVENT_BYTES",
                default=1024 * 1024,
                minimum=1024,
                maximum=16 * 1024 * 1024,
                error_type=ConfigurationError,
            ),
            postgres_connect_timeout_seconds=bounded_int(
                values,
                "SENSOR_INGESTION_POSTGRES_CONNECT_TIMEOUT_SECONDS",
                default=5,
                minimum=1,
                maximum=60,
                error_type=ConfigurationError,
            ),
            postgres_statement_timeout_ms=bounded_int(
                values,
                "SENSOR_INGESTION_POSTGRES_STATEMENT_TIMEOUT_MS",
                default=10_000,
                minimum=100,
                maximum=120_000,
                error_type=ConfigurationError,
            ),
            postgres_lock_timeout_ms=bounded_int(
                values,
                "SENSOR_INGESTION_POSTGRES_LOCK_TIMEOUT_MS",
                default=5_000,
                minimum=100,
                maximum=120_000,
                error_type=ConfigurationError,
            ),
        )


__all__ = [
    "ConfigurationError",
    "PostgresSettings",
    "SensorIngestionSettings",
]
