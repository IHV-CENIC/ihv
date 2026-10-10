"""Verify selected archive observations and print one JSON array.

The complete payload uses only existing archive-service imports. Its selector controls the
exact device filter and error fields. Integration refresh retains its existing archive writes.
"""

import json
import os
import sys

from sensors.chirpstack.local_archive.postgres_connection import open_postgres_connection
from sensors.chirpstack.local_archive.delivery_contracts import replay_item_from_row
from sensors.chirpstack.local_archive.integration_repository import (
    ArchiveIntegrationRepository,
)
from sensors.chirpstack.local_archive import delivery_sinks, thingsboard_verification


_OBSERVATION_QUERY = (
    "SELECT e.deduplication_id,'thingsboard',1,e.time,e.tenant_id,e.tenant_name,e"
    ".application_id,e.application_name,e.device_profile_id,e.device_profile_name"
    ",e.device_name,e.dev_eui,e.tags,e.dev_addr,e.adr,e.dr,e.f_cnt,e.f_port,e.con"
    "firmed,e.data,e.object,e.rx_info,e.tx_info,a.event_time_ns,a.payload FROM ev"
    "ent_up e JOIN ihv_archive.application_events a USING(deduplication_id) WHERE"
    " e.deduplication_id IN (SELECT DISTINCT ON (dev_eui) deduplication_id FROM e"
    "vent_up WHERE time < now()-interval '2 minutes' AND time > now()-interval '2"
    " hours' ORDER BY dev_eui,time DESC)"
)


def verify_storage(selection: str = "shadow") -> None:
    """Verify a selected archive window with the original diagnostic behavior.

    Args:
        selection: `shadow` checks all observations, and `renamed` checks the original DevEUI.

    Query, refresh, conversion, and configuration errors propagate. Storage-check errors
    become result rows.

    Raises:
        ValueError: The selector is unknown. No database query or refresh starts.
    """
    if selection not in {"shadow", "renamed"}:
        raise ValueError(f"Unknown packet storage selection: {selection}")
    with open_postgres_connection(os.environ["ARCHIVE_POSTGRES_DSN"]) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute(_OBSERVATION_QUERY)
            rows = cursor.fetchall()
    repository = ArchiveIntegrationRepository(
        os.environ["ARCHIVE_POSTGRES_DSN"], os.environ["CHIRPSTACK_CORE_POSTGRES_DSN"]
    )
    repository.snapshot_integrations()
    results = []
    for row in rows:
        if selection == "renamed" and row[11] != "a8404117585fd05d":
            continue
        item = delivery_sinks._sanitized_item(
            replay_item_from_row(row, attempt_id=0, attempt_count=1)
        )
        config = repository.device_integrations(item.dev_eui)
        server = delivery_sinks._config_text(
            delivery_sinks._integration(config, "thingsboard"), "server"
        )
        try:
            stored = thingsboard_verification.is_stored(
                item,
                server=server,
                device_token=config.variables["ThingsBoardAccessToken"],
                api_key=os.environ["ARCHIVE_THINGSBOARD_API_KEY"],
                device_id=config.variables.get("ThingsBoardDeviceId", ""),
            )
            result = {
                "dev_eui": item.dev_eui,
                "name": item.device_name,
                "counter": item.f_cnt,
                "stored": stored,
            }
        except Exception as error:
            result = {
                "dev_eui": item.dev_eui,
                "name": item.device_name,
                "error_type": type(error).__name__,
            }
            if selection == "renamed":
                result.update(
                    http_status=getattr(error, "code", None),
                    configured_device_id=config.variables.get("ThingsBoardDeviceId", ""),
                    error_url=getattr(error, "url", ""),
                )
        results.append(result)
    print(json.dumps(results))


if __name__ == "__main__":
    verify_storage(sys.argv[1] if len(sys.argv) > 1 else "shadow")
