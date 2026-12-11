"""Check two archived observations in ThingsBoard before a key rotation revokes the old key.

``rotate-key.py`` sends this complete file to Python in the Studio's
``chirpstack-local-replay`` container. A read-only query takes the latest observation of each
device from the last two hours, skipping the last two minutes. For the first two observations,
it asks ThingsBoard whether the observation is stored, with the device's integration token and
``ARCHIVE_THINGSBOARD_API_KEY``. It prints one JSON array with ``stored`` or an ``error_type``
for each observation.
"""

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
        q.execute(
            (
                "SELECT e.deduplication_id,'thingsboard',1,e.time,e.tenant_id,e.tenant_nam"
                "e,e.application_id,e.application_name,e.device_profile_id,e.device_profil"
                "e_name,e.device_name,e.dev_eui,e.tags,e.dev_addr,e.adr,e.dr,e.f_cnt,e.f_p"
                "ort,e.confirmed,e.data,e.object,e.rx_info,e.tx_info,a.event_time_ns,a.pay"
                "load FROM event_up e JOIN ihv_archive.application_events a USING(deduplic"
                "ation_id) WHERE e.deduplication_id IN (SELECT DISTINCT ON (dev_eui) dedup"
                "lication_id FROM event_up WHERE time < now()-interval '2 minutes' AND tim"
                "e > now()-interval '2 hours' ORDER BY dev_eui,time DESC)"
            )
        )
        rows = q.fetchall()

repo = ArchiveIntegrationRepository(
    os.environ["ARCHIVE_POSTGRES_DSN"], os.environ["CHIRPSTACK_CORE_POSTGRES_DSN"]
)

out = []
for row in rows[:2]:
    item = delivery_sinks._sanitized_item(
        replay_item_from_row(row, attempt_id=0, attempt_count=1)
    )
    config = repo.device_integrations(item.dev_eui)
    server = "https://tb.nrp-nautilus.io"
    try:
        stored = thingsboard_verification.is_stored(
            item,
            server=server,
            device_token=config.variables["ThingsBoardAccessToken"],
            api_key=os.environ["ARCHIVE_THINGSBOARD_API_KEY"],
            device_id=config.variables.get("ThingsBoardDeviceId", ""),
        )
        out.append(
            {
                "dev_eui": item.dev_eui,
                "name": item.device_name,
                "counter": item.f_cnt,
                "stored": stored,
            }
        )
    except Exception as e:
        out.append(
            {"dev_eui": item.dev_eui, "name": item.device_name, "error_type": type(e).__name__}
        )
print(json.dumps(out))
