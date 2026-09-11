"""Verify selected archived observations using current integration tokens.

This complete payload is sent to remote Python on standard input. Its only runtime imports
come from the existing archive service; selection is supplied as the first command argument.
"""

import json
import os
import sys
from typing import Any

from sensors.chirpstack.local_archive.postgres_connection import open_postgres_connection
from sensors.chirpstack.local_archive.delivery_contracts import replay_item_from_row
from sensors.chirpstack.local_archive.integration_repository import (
    ArchiveIntegrationRepository,
)
from sensors.chirpstack.local_archive import delivery_sinks, thingsboard_verification


_OBSERVATION_QUERY = (
    "SELECT e.deduplication_id,'thingsboard',1,e.time,e.tenant_id,e.tenant_name,e.a"
    "pplication_id,e.application_name,e.device_profile_id,e.device_profile_name,e.d"
    "evice_name,e.dev_eui,e.tags,e.dev_addr,e.adr,e.dr,e.f_cnt,e.f_port,e.confirmed"
    ",e.data,e.object,e.rx_info,e.tx_info,a.event_time_ns,a.payload FROM event_up e"
    " JOIN ihv_archive.application_events a USING(deduplication_id) WHERE "
)

_QUERIES: dict[str, tuple[Any, ...]] = {
    "fixed-frames": (
        _OBSERVATION_QUERY
        + ("(e.device_name,e.f_cnt) IN %s AND e.time>now()-interval '2 hours'"),
        (
            (
                ("SE0X-LS-4", 45350),
                ("SDI-12-LS-US915-3", 137606),
                ("EM500-CO2-915M-4", 9188),
                ("SDI-12-LS-US915-1", 45350),
                ("EM500-CO2-915M-6", 9186),
                ("SE0X-LS-2", 45354),
                ("SDI-12-LS-US915-2", 83493),
                ("SDI-12-LS-US915-5", 45478),
                ("SE01-LS-1", 14433),
                ("EM500-CO2-915M-3", 9190),
                ("EM500-CO2-915M-1", 9189),
                ("SDI-12-LS-US915-6", 83624),
                ("SenseCAP-S2103-CO2-1", 3091),
                ("SenseCAP-S2103-CO2-2", 3100),
                ("SE01-LS-4", 45470),
                ("SE01-LS-2", 45531),
                ("SE0X-LS-3", 45352),
                ("SDI-12-LS-US915-4", 46323),
                ("EM500-PP-4842", 9202),
                ("EM500-CO2-915M-8", 9187),
                ("EM500-CO2-915M-7", 9181),
                ("EM500-CO2-915M-2", 9188),
                ("SE01-LS-3", 45610),
                ("SE0X-LS-1", 45352),
                ("EM500-CO2-915M-5", 9173),
            ),
        ),
    ),
    "latest": (
        _OBSERVATION_QUERY
        + (
            "e.deduplication_id IN (SELECT DISTINCT ON (dev_eui) deduplication_id FROM even"
            "t_up WHERE time < now()-interval '2 minutes' AND time > now()-interval '2 hour"
            "s' ORDER BY dev_eui,time DESC)"
        ),
    ),
    "assurance": (
        _OBSERVATION_QUERY
        + (
            "e.deduplication_id IN (SELECT DISTINCT ON (u.dev_eui) u.deduplication_id FROM "
            "event_up u JOIN ihv_archive.deliveries d ON d.deduplication_id=u.deduplication"
            "_id AND d.sink='thingsboard' WHERE u.time>='2026-09-10T15:40:00Z' AND d.status"
            "='delivered' ORDER BY u.dev_eui,u.time DESC)"
        ),
    ),
}


def verify_storage(selection: str) -> None:
    """Query a selected archive window and stream verified storage observations.

    Args:
        selection: Fixed frames, latest observations, or assurance observations.

    Raises:
        KeyError: If selection or required configuration is absent.
        AssertionError: If the server differs, fewer than 25 rows are selected, or any row
            fails verification.
    """

    with open_postgres_connection(os.environ["ARCHIVE_POSTGRES_DSN"]) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute("SET LOCAL statement_timeout='20s'")
            cursor.execute(*_QUERIES[selection])
            rows = cursor.fetchall()
    repository = ArchiveIntegrationRepository(
        os.environ["ARCHIVE_POSTGRES_DSN"], os.environ["CHIRPSTACK_CORE_POSTGRES_DSN"]
    )
    results = []
    for row in rows:
        item = delivery_sinks._sanitized_item(
            replay_item_from_row(row, attempt_id=0, attempt_count=1)
        )
        config = repository.device_integrations(item.dev_eui)
        server = delivery_sinks._config_text(
            delivery_sinks._integration(config, "thingsboard"), "server"
        )
        assert server == "https://tb.nrp-nautilus.io"
        try:
            stored = thingsboard_verification.is_stored(
                item,
                server=server,
                device_token=config.variables["ThingsBoardAccessToken"],
                api_key=os.environ["ARCHIVE_THINGSBOARD_API_KEY"],
                device_id=config.variables.get("ThingsBoardDeviceId", ""),
            )
            result = {
                "name": item.device_name,
                "dev_eui": item.dev_eui,
                "frame_counter": item.f_cnt,
            }
            if selection == "assurance":
                result["observation_time"] = str(row[3])
            result["stored"] = stored
        except Exception as error:
            result = {"name": item.device_name, "error_type": type(error).__name__}
        results.append(result)
        print(json.dumps(result), flush=True)
    assert len(results) >= 25 and all(value.get("stored") is True for value in results), (
        "Fleet storage verification did not pass"
    )


if __name__ == "__main__":
    verify_storage(sys.argv[1])
