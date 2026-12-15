"""Read and compare the latest archived payloads for fleet diagnostics."""

import math
from typing import Any

from sensors.chirpstack.local_archive.payloads import _flatten_thingsboard
from sensors.reconciliation.sensor_store.sources import ThingsBoardSourceIndex


def read_latest_payload_values(
    tb: Any,
    pg: Any,
    *,
    sources: ThingsBoardSourceIndex,
    frame_counter_key: int,
    end_ms: int,
) -> tuple[list[tuple[Any, ...]], list[dict[str, Any]]]:
    """Match the latest archived payloads to ThingsBoard frames and compare values.

    Args:
        tb: ThingsBoard database connection.
        pg: Read-only archive database connection.
        sources: Index used to match archive devices to ThingsBoard devices.
        frame_counter_key: ThingsBoard key ID for the frame counter.
        end_ms: Exclusive end of the one-hour archive window, in epoch milliseconds.

    Returns:
        Archive rows and ordered comparison reports for their nearest matching frames
        within five minutes. Rows remain available for further diagnostic queries.

    Raises:
        AssertionError: A payload has no matching ThingsBoard frame.
    """
    with pg.cursor() as c:
        c.execute(
            (
                "SELECT DISTINCT ON (dev_eui) dev_eui,device_name,observed_at_ns/1000000,f_cnt"
                ",object FROM chirpstack.uplinks WHERE observed_at_ns>=%s AND observed_at_ns<%"
                "s AND f_cnt IS NOT NULL AND object <> %s::jsonb ORDER BY dev_eui,observed_at_"
                "ns DESC"
            ),
            ((end_ms - 3600000) * 1000000, end_ms * 1000000, "{}"),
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
                (id, frame_counter_key, fc, ts - 300000, ts + 300000, ts),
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
    return rows, results
