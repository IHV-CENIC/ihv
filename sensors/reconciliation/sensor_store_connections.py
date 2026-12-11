"""Open the two sensor stores that reconciliation compares, and read mounted secrets.

The reconciliation Job and the sensor diagnostics share these openers. Both database
connections identify themselves as ``ihv-sensor-store-reconciliation`` and stop a
connection attempt after 20 seconds.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import psycopg2

from common.config.environment import required_raw_env


def secret_value(name: str) -> str:
    """Read one secret from the environment, or from the file the environment names.

    The file form is what a Kubernetes secret mount provides, and it is preferred over
    putting the value in an environment variable a process listing can show.

    Args:
        name: Environment variable holding the value, or naming the file with ``_FILE``.

    Returns:
        The secret value.

    Raises:
        ValueError: If neither form is set, or the named file is empty.
    """

    value = os.getenv(name, "")
    if value:
        return value
    path = os.getenv(f"{name}_FILE", "")
    if not path:
        raise ValueError(f"{name} or {name}_FILE is required")
    value = Path(path).read_text(encoding="utf-8").strip()
    if not value:
        raise ValueError(f"{name}_FILE is empty")
    return value


def connect_thingsboard() -> Any:
    """Open a read-only connection to the ThingsBoard database.

    Returns:
        The open connection.

    Raises:
        ValueError: If neither ``TB_PG_PASSWORD`` nor ``TB_PG_PASSWORD_FILE`` gives a password.
        psycopg2.OperationalError: If the database refuses or cannot take the connection.
    """

    connection = psycopg2.connect(
        host=os.getenv(
            "TB_PG_HOST",
            "thingsboard-native-postgres-rw.nrp-thingsboard.svc.cluster.local",
        ),
        port=int(os.getenv("TB_PG_PORT", "5432")),
        dbname=os.getenv("TB_PG_DATABASE", "thingsboard"),
        user=os.getenv("TB_PG_USER", "thingsboard"),
        password=secret_value("TB_PG_PASSWORD"),
        connect_timeout=20,
        application_name="ihv-sensor-store-reconciliation",
    )
    connection.set_session(readonly=True)
    return connection


def connect_map_postgres(*, readonly: bool) -> Any:
    """Open the map PostgreSQL sensor store, read-only unless the run will mutate.

    A planning run connects read-only, so a coding mistake cannot write during a run
    that we asked to be a preview.

    Args:
        readonly: Whether to refuse writes on this connection.

    Returns:
        The open connection.

    Raises:
        ValueError: If ``POSTGRES_USER`` is unset or no password is set.
        psycopg2.OperationalError: If the database refuses or cannot take the connection.
    """

    connection = psycopg2.connect(
        host=os.getenv(
            "POSTGRES_HOST",
            "map-postgis.ihv-cenic.svc.cluster.local",
        ),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        dbname=os.getenv("POSTGRES_DB", "ihv-cenic"),
        user=required_raw_env("POSTGRES_USER"),
        password=secret_value("POSTGRES_PASSWORD"),
        connect_timeout=20,
        application_name="ihv-sensor-store-reconciliation",
    )
    connection.set_session(readonly=readonly)
    return connection


__all__ = ["connect_map_postgres", "connect_thingsboard", "secret_value"]
