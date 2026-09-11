import json
import os
import sys
from sensors.chirpstack.local_archive.postgres_connection import open_postgres_connection
from sensors.chirpstack.local_archive.delivery_contracts import replay_item_from_row
from sensors.chirpstack.local_archive.integration_repository import (
    ArchiveIntegrationRepository,
)
from sensors.chirpstack.local_archive.delivery_sinks import deliver
from sensors.chirpstack.local_archive.payloads import thingsboard_telemetry

identifier = "a90b5074-da3a-41a8-9e6f-b3f5bbe9ab4d"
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
                "ation_id) WHERE e.deduplication_id=%s"
            ),
            (identifier,),
        )
        rows = q.fetchall()
        assert len(rows) == 1
item = replay_item_from_row(rows[0], attempt_id=0, attempt_count=1)
assert (
    item.dev_eui == "a8404166ab5c5efb"
    and item.f_cnt == 133150
    and item.event_time_ns // 1000000 == 1788921010797
)
telemetry = thingsboard_telemetry(item)
if "--apply" in sys.argv:
    configs = ArchiveIntegrationRepository(
        os.environ["ARCHIVE_POSTGRES_DSN"], os.environ["CHIRPSTACK_CORE_POSTGRES_DSN"]
    ).device_integrations(item.dev_eui)
    status = deliver(item, configs, postgres_http_path_suffix="/chirpstack-integration")
    print(
        json.dumps(
            {"counter": item.f_cnt, "timestamp_ms": telemetry[0]["ts"], "http_status": status}
        )
    )
else:
    print(json.dumps({"counter": item.f_cnt, "dev_eui": item.dev_eui, "telemetry": telemetry}))
