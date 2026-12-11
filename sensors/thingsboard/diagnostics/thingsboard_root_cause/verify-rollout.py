"""Verify shared live payload readback, then report and check rollout frame coverage."""

from datetime import datetime, timezone
from sensors.reconciliation.sensor_store_frame_identity import (
    FrameIdentity,
    match_frame_identities,
)
from sensors.reconciliation.sensor_store_frame_reads import read_thingsboard_frames

import json
import time
from psycopg2.extras import register_uuid
from sensors.reconciliation.sensor_store_connections import (
    connect_map_postgres,
    connect_thingsboard,
)
from sensors.reconciliation.sensor_store_sources import ThingsBoardSourceIndex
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
live = {
    "deviceCount": len(results),
    "checkedValues": sum(d["checkedValues"] for d in results),
    "devices": results,
}
assert len(results) == 25 and all(not d["missing"] and not d["different"] for d in results)


start = int(datetime.fromisoformat("2026-09-08T02:12:00+00:00").timestamp() * 1000)
window = []
for eui, name, ts, fc, obj in rows:
    id = sources.match(dev_eui=eui, device_name=name)["id"]
    with pg.cursor() as c:
        c.execute(
            (
                "SELECT observed_at_ns/1000000,f_cnt FROM chirpstack.uplinks WHERE dev_eui"
                "=%s AND observed_at_ns>=%s AND observed_at_ns<%s AND f_cnt IS NOT NULL"
            ),
            (eui, start * 1000000, end * 1000000),
        )
        source_frames = [FrameIdentity(int(t), int(f)) for t, f in c]
    dest = read_thingsboard_frames(
        tb, device_id=id, frame_counter_key=fc_key, start_ms=start, end_ms=end
    )
    pairs, extra, missing_frames = match_frame_identities(dest, source_frames)
    window.append(
        {
            "device": name,
            "sourceFrames": len(source_frames),
            "matchedFrames": len(pairs),
            "missingFrames": len(missing_frames),
            "extraFrames": len(extra),
        }
    )
print(
    json.dumps(
        {
            "live": live,
            "rolloutWindow": {
                "start": datetime.fromtimestamp(start / 1000, timezone.utc).isoformat(),
                "end": datetime.fromtimestamp(end / 1000, timezone.utc).isoformat(),
                "sourceFrames": sum(d["sourceFrames"] for d in window),
                "missingFrames": sum(d["missingFrames"] for d in window),
                "devices": window,
            },
        },
        indent=2,
    )
)
assert all(not d["missingFrames"] for d in window)
