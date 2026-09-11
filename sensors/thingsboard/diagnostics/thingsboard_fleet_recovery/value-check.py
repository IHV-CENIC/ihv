import json
from pathlib import Path
from psycopg2.extras import register_uuid
from sensors.chirpstack.sensor_store_reconciliation_job import (
    _connect_postgres,
    _connect_thingsboard,
)
from sensors.chirpstack.reconcile_sensor_store_parity import plan_thingsboard_repairs

register_uuid()
tb = _connect_thingsboard()
pg = _connect_postgres(readonly=True)
records, skipped = plan_thingsboard_repairs(
    json.loads(Path("/input/parity.json").read_text()), pg, tb
)
collisions = []
same = 0
for device, rows in records.items():
    expected = {(r["ts"], k): v for r in rows for k, v in r["values"].items()}
    with tb.cursor() as cur:
        cur.execute(
            (
                "SELECT t.ts,k.key,t.bool_v,t.long_v,t.dbl_v,t.str_v,t.json_v FROM ts_kv t"
                " JOIN key_dictionary k ON k.key_id=t.key WHERE entity_id=%s AND ts=ANY(%s"
                ")"
            ),
            (device, [r["ts"] for r in rows]),
        )
        for ts, k, *vs in cur:
            if (ts, k) not in expected:
                continue
            v = next((v for v in vs if v is not None), None)
            if v != expected[(ts, k)]:
                collisions.append({"device": device, "ts": ts, "key": k})
            else:
                same += 1
print(
    json.dumps(
        {
            "devices": len(records),
            "records": sum(map(len, records.values())),
            "values": sum(len(r["values"]) for rows in records.values() for r in rows),
            "existingEqualValues": same,
            "conflicts": collisions,
            "skippedNestedFields": len(skipped),
        },
        indent=2,
    )
)
assert not collisions

assert same == sum(len(r["values"]) for rows in records.values() for r in rows), (
    "Missing restored values"
)
