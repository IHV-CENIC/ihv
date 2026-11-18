"""Environment contracts for the ChirpStack sensor-ingestion service."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import partial
from typing import Mapping

from map.postgres.postgres_runtime import PostgresSettings as _PostgresSettings
from map.postgres.postgres_runtime import (
    postgres_settings_from_environment as _postgres_settings_from_environment,
)
from common.config.environment import bounded_int_env, required_text_env


class ConfigurationError(ValueError):
    """Raised when sensor-ingestion runtime configuration is incomplete."""


@dataclass(frozen=True)
class SensorIngestionSettings:
    """Validated settings for authenticated ChirpStack HTTP delivery.

    Attributes:
        token: Shared secret required by the ingestion endpoint.
        postgres: Shared map PostgreSQL connection settings.
        max_event_bytes: Maximum accepted ChirpStack request body.
        postgres_connect_timeout_seconds: Database connection deadline in seconds.
        postgres_statement_timeout_ms: Server-side statement deadline in milliseconds.
        postgres_lock_timeout_ms: Server-side lock-wait deadline in milliseconds.
    """

    token: str
    postgres: _PostgresSettings
    max_event_bytes: int
    postgres_connect_timeout_seconds: int
    postgres_statement_timeout_ms: int
    postgres_lock_timeout_ms: int

    @classmethod
    def from_env(
        cls,
        environ: Mapping[str, str] | None = None,
    ) -> "SensorIngestionSettings":
        """Load the fail-closed service settings from environment variables.

        Args:
            environ: Optional environment mapping; process values are used when omitted.

        Returns:
            Validated token, shared PostgreSQL, payload-size, and timeout settings.

        Raises:
            ConfigurationError: If a required value is absent or a bounded value is invalid.
        """

        values = os.environ if environ is None else environ
        required = partial(
            required_text_env,
            environ=values,
            error_type=ConfigurationError,
        )
        return cls(
            token=required("SENSOR_INGESTION_TOKEN"),
            postgres=_postgres_settings_from_environment(
                "SENSOR_INGESTION_POSTGRES",
                values,
                error_type=ConfigurationError,
            ),
            max_event_bytes=bounded_int_env(
                "SENSOR_INGESTION_MAX_EVENT_BYTES",
                default=1024 * 1024,
                minimum=1024,
                maximum=16 * 1024 * 1024,
                environ=values,
                error_type=ConfigurationError,
            ),
            postgres_connect_timeout_seconds=bounded_int_env(
                "SENSOR_INGESTION_POSTGRES_CONNECT_TIMEOUT_SECONDS",
                default=5,
                minimum=1,
                maximum=60,
                environ=values,
                error_type=ConfigurationError,
            ),
            postgres_statement_timeout_ms=bounded_int_env(
                "SENSOR_INGESTION_POSTGRES_STATEMENT_TIMEOUT_MS",
                default=10_000,
                minimum=100,
                maximum=120_000,
                environ=values,
                error_type=ConfigurationError,
            ),
            postgres_lock_timeout_ms=bounded_int_env(
                "SENSOR_INGESTION_POSTGRES_LOCK_TIMEOUT_MS",
                default=5_000,
                minimum=100,
                maximum=120_000,
                environ=values,
                error_type=ConfigurationError,
            ),
        )


__all__ = [
    "ConfigurationError",
    "SensorIngestionSettings",
]
