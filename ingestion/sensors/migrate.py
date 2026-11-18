"""Run one bounded sensor migration and refresh statistics after releasing DDL locks."""

from __future__ import annotations

import logging
import os
from typing import Any

from ingestion.sensors.migration_sessions import migration_session_name
from ingestion.sensors.schema import SCHEMA, initialize_sensor_schema
from ingestion.sensors.settings import SensorIngestionSettings
from map.postgres.postgres_runtime import open_postgres_connection

_LOGGER = logging.getLogger(__name__)
_MIGRATION_LOCK = 0x49485653454E534F


def migrate_sensor_schema(connection: Any) -> None:
    """Serialize migrations, commit schema changes, then refresh planner statistics.

    The session advisory lock spans both transactions. A concurrent migration fails before
    acquiring table locks. Statistics failure leaves committed DDL available for a later retry.
    The connection always closes, which also releases the session advisory lock.

    Args:
        connection: Dedicated PostgreSQL connection with a finite connection timeout.

    Raises:
        RuntimeError: Another sensor migration already holds the advisory lock.
        psycopg2.Error: Schema changes or statistics refresh fail or exceed their deadlines.

    """

    try:
        with connection, connection.cursor() as cursor:
            cursor.execute("set local statement_timeout = '5s'")
            cursor.execute("select pg_try_advisory_lock(%s)", (_MIGRATION_LOCK,))
            if cursor.fetchone() != (True,):
                raise RuntimeError("another sensor schema migration is running")
        with connection, connection.cursor() as cursor:
            initialize_sensor_schema(cursor)
        _LOGGER.info("Sensor schema DDL committed")
        with connection, connection.cursor() as cursor:
            cursor.execute("set local lock_timeout = '1s'")
            cursor.execute("set local statement_timeout = '300s'")
            cursor.execute(f"analyze {SCHEMA}.events")
        _LOGGER.info("Sensor planner statistics refreshed")
    finally:
        connection.close()


def main() -> None:
    """Run the explicit migration Job using the configured PostgreSQL identity."""

    logging.basicConfig(level=logging.INFO)
    settings = SensorIngestionSettings.from_env()
    pod_uid = os.environ.get("SENSOR_INGESTION_MIGRATION_POD_UID")
    application_name = (
        migration_session_name(pod_uid)
        if pod_uid is not None
        else "ihv-sensor-schema-migration"
    )
    connection = open_postgres_connection(
        settings.postgres,
        application_name=application_name,
        connect_timeout=settings.postgres_connect_timeout_seconds,
        statement_timeout_ms=30_000,
        lock_timeout_ms=1_000,
    )
    migrate_sensor_schema(connection)


if __name__ == "__main__":
    main()
