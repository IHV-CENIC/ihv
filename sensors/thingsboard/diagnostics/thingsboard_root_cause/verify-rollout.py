from datetime import datetime, timezone
from sensors.chirpstack.sensor_store_frame_identity import (
    FrameIdentity,
    match_frame_identities,
)
from sensors.chirpstack.sensor_store_frame_reads import read_thingsboard_frames

import json
import time
import math
from psycopg2.extras import register_uuid
from sensors.chirpstack.sensor_store_reconciliation_job import (
    _connect_postgres,
    _connect_thingsboard,
)
from sensors.chirpstack.sensor_store_sources import (
    ThingsBoardSourceIndex,
    frame_counter_key_id,
)
from sensors.chirpstack.local_archive.payloads import _flatten_thingsboard

register_uuid()
tb = _connect_thingsboard()
pg = _connect_postgres(readonly=True)
sources = ThingsBoardSourceIndex.from_connection(tb)
fc_key = frame_counter_key_id(tb)
end = int(time.time() * 1000) - 120000
with pg.cursor() as c:
    c.execute(
        (
            "SELECT DISTINCT ON (dev_eui) dev_eui,device_name,observed_at_ns/1000000,f_cnt"
            ",object FROM chirpstack.uplinks WHERE observed_at_ns>=%s AND observed_at_ns<%"
            "s AND f_cnt IS NOT NULL AND object <> %s::jsonb ORDER BY dev_eui,observed_at_"
            "ns DESC"
        ),
        ((end - 3600000) * 1000000, end * 1000000, "{}"),
    )
    rows = list(c)
results = []
for eui, name, ts, fc, obj in rows:
    id = sources.match(dev_eui=eui, device_name=name)["id"]
    expected = dict(_flatten_thingsboard("data", obj))
    with tb.cursor() as c:
        c.execute(
            (
                "SELECT ts FROM ts_kv WHERE entity_id=%s AND key=%s AND coalesce(long_v,db"
                "l_v)=%s AND ts BETWEEN %s AND %s ORDER BY abs(ts-%s) LIMIT 1"
            ),
            (id, fc_key, fc, ts - 300000, ts + 300000, ts),
        )
        found = c.fetchone()
        assert found, (name, fc)
        c.execute(
            (
                "SELECT k.key,t.bool_v,t.long_v,t.dbl_v,t.str_v,t.json_v FROM ts_kv t JOIN"
                " key_dictionary k ON k.key_id=t.key WHERE t.entity_id=%s AND t.ts=%s"
            ),
            (id, found[0]),
        )
        actual = {k: next((v for v in vs if v is not None), None) for k, *vs in c}
    missing = []
    diff = []
    for k, v in expected.items():
        av = actual.get(k)
        if av is None and k == "data_data_sum":
            av = actual.get("data_sum")
        if av is None:
            missing.append(k)
            continue
        if isinstance(av, (float, int)) and isinstance(v, (float, int)):
            equal = math.isclose(av, v, rel_tol=1e-8, abs_tol=1e-6)
        elif k.endswith("Version"):
            equal = str(av) == str(v)
        elif k in ("data_data_sum", "data_sum"):
            equal = "".join(
                str(av).replace("\\r", "\r").replace("\\n", "\n").split()
            ) == "".join(str(v).replace("\\r", "\r").replace("\\n", "\n").split())
        else:
            equal = av == v
        if not equal:
            diff.append(k)
    results.append(
        {
            "device": name,
            "frame": fc,
            "sourceTimestampMs": ts,
            "thingsboardTimestampMs": found[0],
            "checkedValues": len(expected),
            "missing": missing,
            "different": diff,
        }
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
