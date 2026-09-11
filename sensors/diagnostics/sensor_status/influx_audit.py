from typing import Any
from sensors.influxdb.runtime import bridge, bridge_store, bridge_mapping
from sensors.influxdb.runtime.runtime_support import utc_second_stamp
import json
import urllib.request
from datetime import datetime, timedelta, timezone

now = datetime.now(timezone.utc)
end = (now - timedelta(minutes=2)).replace(microsecond=0)
start = end - timedelta(minutes=30)
report: dict[str, Any] = {
    "checked_at": now.isoformat(),
    "window_start": start.isoformat(),
    "window_end": end.isoformat(),
    "stores": {},
    "comparison": {},
}
if not bridge.INFLUX_TOKEN:
    raise ValueError("INFLUXDB_TOKEN is required")
points = {}
for name, url in [("primary", bridge.INFLUX_URL), ("standby", "http://influxdb-standby:80")]:
    with bridge.InfluxDBClient(
        url=url, token=bridge.INFLUX_TOKEN, org=bridge.INFLUX_ORG, timeout=120000
    ) as client:
        groups: dict[str, dict[str, Any]] = {}
        keys = {}
        query = (
            'from(bucket: "ihv") |> range(start: '
            f"{utc_second_stamp(start)}"
            ", stop: "
            f"{utc_second_stamp(end)}"
            ")"
        )
        for record in client.query_api().query_stream(query, org=bridge.INFLUX_ORG):
            tags = {
                key: value
                for key, value in record.values.items()
                if key not in bridge_mapping.SKIP_TAGS and not key.startswith("_")
            }
            device = (
                tags.get("dev_eui")
                or tags.get("device_name")
                or tags.get("sensor_index")
                or tags.get("station_id")
                or "(untagged)"
            )
            group = groups.setdefault(
                str(device),
                {
                    "name": tags.get("device_name", str(device)),
                    "dev_eui": tags.get("dev_eui"),
                    "points": 0,
                    "newest": None,
                    "oldest": None,
                    "fields": set(),
                    "frame_counters": [],
                },
            )
            stamp = record.get_time().isoformat()
            group["points"] += 1
            group["newest"] = max(group["newest"] or stamp, stamp)
            group["oldest"] = min(group["oldest"] or stamp, stamp)
            group["fields"].add(str(record.get_measurement()) + "." + str(record.get_field()))
            if (
                "f_cnt" in str(record.get_measurement()).lower()
                or record.get_field() == "f_cnt"
            ):
                group["frame_counters"].append([stamp, record.get_value()])
            key = json.dumps(
                [stamp, record.get_measurement(), record.get_field(), tags],
                sort_keys=True,
                default=str,
            )
            keys[key] = json.dumps(record.get_value(), sort_keys=True, default=str)
        for group in groups.values():
            group["fields"] = sorted(group["fields"])
            group["frame_counters"] = sorted(group["frame_counters"])
        report["stores"][name] = {
            "device_count": len(groups),
            "points": len(keys),
            "devices": groups,
        }
        points[name] = keys
        request = urllib.request.Request(url + "/health")
        with urllib.request.urlopen(request, timeout=20) as response:
            report["stores"][name]["health"] = json.load(response)["status"]
        print("finished", name, len(keys), "points", len(groups), "devices", flush=True)
pkeys = set(points["primary"])
skeys = set(points["standby"])
report["comparison"] = {
    "primary_only_points": len(pkeys - skeys),
    "standby_only_points": len(skeys - pkeys),
    "different_values": sum(
        points["primary"][key] != points["standby"][key] for key in pkeys & skeys
    ),
}
# A separate latest-time scan includes slow-cadence and currently silent sensors.
with bridge.create_influx_client() as client:
    latest: dict[str, Any] = {}
    query = (
        'from(bucket: "ihv") |> range(start: -48h) |> last(column: "_time") |> keep(column'
        's: ["_time", "device_name", "dev_eui", "_measurement", "_field"])'
    )
    for table in client.query_api().query(query, org=bridge.INFLUX_ORG):
        for record in table.records:
            dev = str(
                record.values.get("dev_eui")
                or record.values.get("device_name")
                or "(untagged)"
            )
            entry = latest.setdefault(
                dev,
                {
                    "name": record.values.get("device_name", dev),
                    "newest": record.get_time().isoformat(),
                    "fields": {},
                },
            )
            entry["newest"] = max(entry["newest"], record.get_time().isoformat())
            entry["fields"][str(record.get_measurement()) + "." + str(record.get_field())] = (
                record.get_time().isoformat()
            )
    report["latest_48h"] = latest
with bridge_store.timescale_connection() as conn, conn.cursor() as cur:
    cur.execute("SET TRANSACTION READ ONLY")
    cur.execute(
        (
            "SELECT organization,bucket,watermark,updated_at,advanced_at FROM telemetry.br"
            "idge_targets ORDER BY 1,2"
        )
    )
    report["bridge_targets"] = cur.fetchall()
    cur.execute("SELECT count(*) FROM telemetry.bridge_points WHERE time >= %s", (start,))
    report["bridge_points_in_recent_window"] = cur.fetchone()[0]
print("REPORT_JSON " + json.dumps(report, default=str, sort_keys=True), flush=True)
