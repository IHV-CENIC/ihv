import json
import re
from psycopg2.extras import register_uuid
from sensors.reconciliation.sensor_store.connections import (
    connect_map_postgres,
    connect_thingsboard,
)
from sensors.reconciliation.sensor_store.sources import ThingsBoardSourceIndex
from sensors.thingsboard.ts_kv import frame_counter_key_id
from sensors.reconciliation.sensor_store.frame_identity import (
    FrameIdentity,
    match_frame_identities,
)

register_uuid()
tb = connect_thingsboard()
pg = connect_map_postgres(readonly=True)
sources = ThingsBoardSourceIndex.from_connection(tb)
fc_key = frame_counter_key_id(tb)
out = []
for eui, name in [
    ("a8404166ab5c5efb", "SDI-12-LS-US915-3"),
    ("a8404117585fd05d", "SDI-12-LS-US915-6"),
]:
    id = sources.match(dev_eui=eui, device_name=name)["id"]
    with pg.cursor() as c:
        c.execute(
            (
                "SELECT observed_at_ns/1000000,f_cnt,object->>'data_sum' FROM chirpstack.u"
                "plinks WHERE dev_eui=%s AND observed_at_ns>=1788696000000000000 AND obser"
                "ved_at_ns<1788829500000000000 AND object ? 'data_sum' AND sources @> ARRA"
                "Y['influxdb']::text[]"
            ),
            (eui,),
        )
        pv = {FrameIdentity(int(t), int(fc)): s for t, fc, s in c}
    with tb.cursor() as c:
        c.execute(
            (
                "SELECT t.ts,coalesce(f.long_v,f.dbl_v)::bigint,t.str_v FROM ts_kv t JOIN "
                "key_dictionary k ON k.key_id=t.key JOIN ts_kv f ON f.entity_id=t.entity_i"
                "d AND f.ts=t.ts AND f.key=%s WHERE t.entity_id=%s AND t.ts>=1788696000000"
                " AND t.ts<1788829500000 AND k.key IN ('data_data_sum','data_sum')"
            ),
            (fc_key, id),
        )
        tv = {FrameIdentity(int(t), int(fc)): s for t, fc, s in c}
    pairs, mt, mp = match_frame_identities(list(tv), list(pv))
    rawdiff = 0
    normalizeddiff = []

    def norm(v):
        return re.sub(r"\s+", "", v.replace("\\r", "\r").replace("\\n", "\n"))

    for t, p in pairs:
        if re.sub(r"\s+", "", tv[t]) != re.sub(r"\s+", "", pv[p]):
            rawdiff += 1
        if norm(tv[t]) != norm(pv[p]):
            normalizeddiff.append(t.frame_counter)
    out.append(
        {
            "device": name,
            "pairs": len(pairs),
            "escapedLineEndingDifferences": rawdiff,
            "measurementTextDifferences": normalizeddiff,
            "unmatched": len(mt) + len(mp),
        }
    )
print(json.dumps(out, indent=2))
assert all(not d["measurementTextDifferences"] and not d["unmatched"] for d in out)
