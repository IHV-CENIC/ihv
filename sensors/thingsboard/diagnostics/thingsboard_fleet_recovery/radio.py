from typing import Any
import json
import os
from pathlib import Path
from psycopg2.extras import register_uuid
from sensors.chirpstack.sensor_store_reconciliation_job import (
    _connect_postgres,
    _connect_thingsboard,
)
from sensors.chirpstack.sensor_store_sources import ThingsBoardSourceIndex
from sensors.chirpstack.local_archive.payloads import _best_rx_value
from sensors.thingsboard.thingsboard_auth import load_authenticated_session
from sensors.thingsboard.thingsboard_telemetry_batches import iter_telemetry_batches
from sensors.thingsboard.thingsboard_telemetry_writes import write_batch_with_retries

register_uuid()
tb = _connect_thingsboard()
pg = _connect_postgres(readonly=True)
sources = ThingsBoardSourceIndex.from_connection(tb)
report = json.loads(Path("/input/parity.json").read_text())
plans: dict[str, list[dict[str, Any]]] = {}
expected_count = 0
matched = 0
conflicts = []
for d in report["devices"]:
    identities = {
        (f["timestamp_ms"], f["frame_counter"]) for f in d["influx_postgres_only_frames"]
    }
    if not identities:
        continue
    source = sources.match(dev_eui=d["dev_eui"], device_name=d["device_name"])
    id = str(source["id"])
    times = [t for t, f in identities]
    with pg.cursor() as c:
        c.execute(
            (
                "SELECT observed_at_ns/1000000,f_cnt,rx_info FROM chirpstack.uplinks WHERE"
                " dev_eui=%s AND observed_at_ns>=%s AND observed_at_ns<%s AND sources @> A"
                "RRAY['influxdb']::text[]"
            ),
            (d["dev_eui"], min(times) * 1000000, (max(times) + 1) * 1000000),
        )
        rows = list(c)
    expected = {}
    for ts, fc, rx in rows:
        if (ts, fc) not in identities:
            continue
        for k in ("rssi", "snr"):
            v = _best_rx_value(rx, k)
            if v is not None:
                expected[(ts, k)] = v
    expected_count += len(expected)
    with tb.cursor() as c:
        c.execute(
            (
                "SELECT ts,k.key,t.long_v,t.dbl_v FROM ts_kv t JOIN key_dictionary k ON t."
                "key=k.key_id WHERE entity_id=%s AND ts=ANY(%s) AND k.key IN ('rssi','snr'"
                ")"
            ),
            (id, times),
        )
        for ts, k, lv, dv in c:
            if (ts, k) not in expected:
                continue
            v = lv if lv is not None else dv
            if v is None or abs(v - expected[(ts, k)]) > 1e-6:
                conflicts.append([d["device_name"], ts, k])
            else:
                matched += 1
                del expected[(ts, k)]
    byts: dict[int, dict[str, Any]] = {}
    for (ts, k), v in expected.items():
        byts.setdefault(ts, {})[k] = v
    plans[id] = [{"ts": ts, "values": v} for ts, v in sorted(byts.items())]
result: dict[str, Any] = {
    "expectedValues": expected_count,
    "alreadyMatching": matched,
    "plannedValues": sum(len(r["values"]) for rs in plans.values() for r in rs),
    "conflicts": conflicts,
    "writtenValues": 0,
}
assert not conflicts, result
if os.environ.get("RECONCILIATION_APPLY") == "true":
    s = load_authenticated_session(
        Path("/var/run/secrets/ihv/thingsboard-api/thingsboard-credentials.yaml")
    )
    for id, rs in plans.items():
        for batch in iter_telemetry_batches(rs, batch_size=250):
            retry, failure = write_batch_with_retries(
                s,
                path=f"/api/plugins/telemetry/DEVICE/{id}/timeseries/ANY",
                batch=batch,
                max_attempts=3,
                retry_delay_seconds=1,
            )
            assert failure is None, failure
            result["writtenValues"] += sum(len(r["values"]) for r in batch)
print(json.dumps(result, indent=2))
