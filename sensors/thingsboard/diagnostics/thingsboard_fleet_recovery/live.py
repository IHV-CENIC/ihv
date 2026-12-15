import json
import time
from datetime import datetime, timezone
from psycopg2.extras import register_uuid
from sensors.reconciliation.sensor_store.connections import (
    connect_map_postgres,
    connect_thingsboard,
)
from sensors.reconciliation.sensor_store.sources import ThingsBoardSourceIndex
from sensors.thingsboard.ts_kv import frame_counter_key_id

register_uuid()
tb = connect_thingsboard()
pg = connect_map_postgres(readonly=True)
sources = ThingsBoardSourceIndex.from_connection(tb)
fc_key = frame_counter_key_id(tb)
end = int(time.time() * 1000) - 120000
with pg.cursor() as c:
    c.execute(
        (
            "SELECT DISTINCT ON (dev_eui) dev_eui,device_name,observed_at_ns/1000000,f_cnt"
            " FROM chirpstack.uplinks WHERE observed_at_ns>=%s AND observed_at_ns<%s AND f"
            "_cnt IS NOT NULL ORDER BY dev_eui,observed_at_ns DESC"
        ),
        ((end - 3600000) * 1000000, end * 1000000),
    )
    rows = list(c)
result = []
for eui, name, ts, fc in rows:
    id = sources.match(dev_eui=eui, device_name=name)["id"]
    with tb.cursor() as c:
        c.execute(
            (
                "SELECT ts,coalesce(long_v,dbl_v)::bigint FROM ts_kv_latest WHERE entity_i"
                "d=%s AND key=%s"
            ),
            (id, fc_key),
        )
        current = c.fetchone()
    ok = current is not None and current[0] >= ts - 1000 and current[1] >= fc
    result.append(
        {
            "device": name,
            "sourceTime": datetime.fromtimestamp(ts / 1000, timezone.utc).isoformat(),
            "sourceFrame": fc,
            "thingsboardTime": datetime.fromtimestamp(
                current[0] / 1000, timezone.utc
            ).isoformat()
            if current
            else None,
            "thingsboardFrame": current[1] if current else None,
            "current": ok,
        }
    )
print(
    json.dumps(
        {
            "checkedAt": datetime.now(timezone.utc).isoformat(),
            "deviceCount": len(result),
            "currentCount": sum(d["current"] for d in result),
            "devices": result,
        },
        indent=2,
    )
)
assert len(result) == 25 and all(d["current"] for d in result)
