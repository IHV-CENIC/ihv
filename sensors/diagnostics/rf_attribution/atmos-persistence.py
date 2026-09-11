import json
from pathlib import Path
from sensors.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH
from sensors.thingsboard.thingsboard_device_queries import load_device_snapshot
from sensors.thingsboard.thingsboard_entities import entity_id_from_item
from sensors.thingsboard.thingsboard_telemetry_snapshot_reads import fetch_timeseries_keys
from sensors.thingsboard.thingsboard_telemetry_window_reads import fetch_timeseries_rows

s = load_device_snapshot(THINGSBOARD_CREDENTIALS_PATH, page_size=100)
id = entity_id_from_item(s.by_name["SDI-12-LS-US915-3"])
if id is None:
    raise ValueError("Device inventory entry has no identifier")
keys = fetch_timeseries_keys(s.session, device_id=id)
ts = 1788921010797
rows = fetch_timeseries_rows(
    s.session, device_id=id, keys=keys, start_ts=ts, end_ts=ts, limit=100
)
p = {
    "device": "SDI-12-LS-US915-3",
    "counter": 133150,
    "timestamp_ms": ts,
    "queried_keys": len(keys),
    "present_keys": sorted(k for k, v in rows.items() if v),
}
Path("tmp/task-rf-attribution/atmos-persistence.json").write_text(
    json.dumps(p, indent=2) + "\n"
)
print(p)
