"""Run bounded migration write and session probes inside the sensor runtime image."""

from __future__ import annotations

import argparse
import json
import urllib.request
from typing import TYPE_CHECKING, cast
from uuid import UUID

from ingestion.sensors.migration_sessions import terminate_migration_sessions
from ingestion.sensors.settings import SensorIngestionSettings
from map.postgres.postgres_runtime import open_postgres_connection

if TYPE_CHECKING:
    from psycopg2.extensions import connection as PostgresConnection


def probe(action: str, identity: str, url: str | None = None) -> dict[str, object]:
    """Verify one committed event or stop sessions for one migration Pod.

    The caller supplies a trusted in-cluster API URL for ordinary deployments. A first
    installation uses a direct database write after its migration has completed. Each
    connection and request has a deadline. Credentials remain inside the runtime Pod.

    Args:
        action: ``write`` for a committed event or ``terminate`` for session cleanup.
        identity: Event UUID for writes or Pod UUID for session cleanup.
        url: Trusted API base URL, omitted only for first-install verification.

    Returns:
        Committed event identity or terminated backend IDs.

    Raises:
        ValueError: The action or identity is invalid.
        RuntimeError: The event was not committed with the expected payload.
        Exception: Database access, HTTP delivery, or session cleanup fails.
    """

    if action not in {"write", "terminate"}:
        raise ValueError("Unknown migration probe action")
    identity = str(UUID(identity))
    settings = SensorIngestionSettings.from_env()
    payload = {"deduplicationId": identity, "probePurpose": "sensor-migration"}
    if action == "write" and url is not None:
        request = urllib.request.Request(
            url.rstrip("/") + "/chirpstack-integration?event=migration_probe",
            data=json.dumps(payload).encode(),
            headers={
                "Authorization": "Bearer " + settings.token,
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(request, timeout=15) as response:
            if response.status != 204:
                raise RuntimeError("Migration write probe did not return HTTP 204")
    connection = cast(
        "PostgresConnection",
        open_postgres_connection(
            settings.postgres,
            application_name="ihv-sensor-migration-controller",
            connect_timeout=5,
            statement_timeout_ms=15_000 if action == "terminate" else 3_000,
            lock_timeout_ms=1_000,
        ),
    )
    try:
        if action == "terminate":
            return {"terminated": list(terminate_migration_sessions(connection, identity))}
        with connection, connection.cursor() as cursor:
            if url is None:
                cursor.execute(
                    "insert into chirpstack.events (event_id,event_type,payload,sources) "
                    "values (%s,'migration_probe',%s::jsonb,array['migration_probe'])",
                    (identity, json.dumps(payload)),
                )
        # Read after the write transaction commits, including the first-install path.
        with connection, connection.cursor() as cursor:
            cursor.execute(
                "select event_type,payload from chirpstack.events where event_id=%s",
                (identity,),
            )
            if cursor.fetchone() != ("migration_probe", payload):
                raise RuntimeError("Migration probe event was not committed")
        return {"committed": identity}
    finally:
        connection.close()


def main() -> None:
    """Execute one probe without printing credentials or stored sensor data."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("write", "terminate"))
    parser.add_argument("identity")
    parser.add_argument("--url")
    args = parser.parse_args()
    print(json.dumps(probe(args.action, args.identity, args.url)))


if __name__ == "__main__":
    main()
