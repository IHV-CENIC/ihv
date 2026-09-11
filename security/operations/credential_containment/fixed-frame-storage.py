"""Verify current tokens against archived observations and live stored values."""

import json
import os
from sensors.chirpstack.local_archive.postgres_connection import open_postgres_connection
from sensors.chirpstack.local_archive.delivery_contracts import replay_item_from_row
from sensors.chirpstack.local_archive.integration_repository import (
    ArchiveIntegrationRepository,
)
from sensors.chirpstack.local_archive import delivery_sinks, thingsboard_verification

with open_postgres_connection(os.environ["ARCHIVE_POSTGRES_DSN"]) as c:
    with c.cursor() as q:
        q.execute("SET TRANSACTION READ ONLY")
        q.execute("SET LOCAL statement_timeout='20s'")
        q.execute(
            (
                "SELECT e.deduplication_id,'thingsboard',1,e.time,e.tenant_id,e.tenant_nam"
                "e,e.application_id,e.application_name,e.device_profile_id,e.device_profil"
                "e_name,e.device_name,e.dev_eui,e.tags,e.dev_addr,e.adr,e.dr,e.f_cnt,e.f_p"
                "ort,e.confirmed,e.data,e.object,e.rx_info,e.tx_info,a.event_time_ns,a.pay"
                "load FROM event_up e JOIN ihv_archive.application_events a USING(deduplic"
                "ation_id) WHERE (e.device_name,e.f_cnt) IN %s AND e.time>now()-interval '"
                "2 hours'"
            ),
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
        )
        rows = q.fetchall()
repo = ArchiveIntegrationRepository(
    os.environ["ARCHIVE_POSTGRES_DSN"], os.environ["CHIRPSTACK_CORE_POSTGRES_DSN"]
)
out = []
for row in rows:
    item = delivery_sinks._sanitized_item(
        replay_item_from_row(row, attempt_id=0, attempt_count=1)
    )
    config = repo.device_integrations(item.dev_eui)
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
            "stored": stored,
        }
    except Exception as e:
        result = {"name": item.device_name, "error_type": type(e).__name__}
    out.append(result)
    print(json.dumps(result), flush=True)
assert len(out) >= 25 and all(x.get("stored") is True for x in out), (
    "Fleet storage verification did not pass"
)
