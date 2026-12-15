"""Print shared payload readback evidence, then assert complete fleet parity."""

import json
import time
from psycopg2.extras import register_uuid
from sensors.reconciliation.sensor_store.connections import (
    connect_map_postgres,
    connect_thingsboard,
)
from sensors.reconciliation.sensor_store.sources import ThingsBoardSourceIndex
from sensors.thingsboard.ts_kv import frame_counter_key_id
from sensors.thingsboard.diagnostics.live_payload_readback import read_latest_payload_values

register_uuid()
tb = connect_thingsboard()
pg = connect_map_postgres(readonly=True)
sources = ThingsBoardSourceIndex.from_connection(tb)
fc_key = frame_counter_key_id(tb)
end = int(time.time() * 1000) - 120000
rows, results = read_latest_payload_values(
    tb, pg, sources=sources, frame_counter_key=fc_key, end_ms=end
)
print(
    json.dumps(
        {
            "deviceCount": len(results),
            "checkedValues": sum(d["checkedValues"] for d in results),
            "devices": results,
        },
        indent=2,
    )
)
assert len(results) == 25 and all(not d["missing"] and not d["different"] for d in results)
