import csv
import json
from pathlib import Path
from datetime import datetime
from sensors.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH
from sensors.thingsboard.thingsboard_device_queries import load_device_snapshot
from sensors.thingsboard.thingsboard_entities import entity_id_from_item
from sensors.thingsboard.thingsboard_telemetry_window_reads import fetch_timeseries_rows

p = json.loads(
    Path("tmp/tasks/sensors/chirpstack/evidence/2026-09-09-sensor-rf-summary.json").read_text()
)
s = load_device_snapshot(THINGSBOARD_CREDENTIALS_PATH, page_size=100)
start = int(datetime.fromisoformat(p["start"]).timestamp() * 1000)
end = int(datetime.fromisoformat(p["end"]).timestamp() * 1000)
out = json.loads(Path("tmp/task-rf-attribution/thingsboard-frames.json").read_text())
inv = list(csv.DictReader(Path("gis/data/IHV Sensors.csv").open()))
for d in p["devices"]:
    if d["dev_eui"] in out:
        continue
    info = s.by_name.get(d["name"])
    if info is None:
        names = {
            r[k]
            for r in inv
            if r["euid"].lower() == d["dev_eui"]
            for k in ("IDB Device Name", "Device Name")
        }
        matches = [x for x in s.device_infos if x["name"] in names]
        if len(matches) == 1:
            info = matches[0]
    if info is None:
        choices = [x for x in s.device_infos if x["name"].startswith(d["name"])]
        assert len(choices) == 1, d["name"]
        info = choices[0]
    device_id = entity_id_from_item(info)
    if device_id is None:
        raise ValueError("Device inventory entry has no identifier")
    rows = fetch_timeseries_rows(
        s.session,
        device_id=device_id,
        keys=("f_cnt",),
        start_ts=start,
        end_ts=end - 1,
        limit=20000,
    )["f_cnt"]
    assert len(rows) < 20000
    out[d["dev_eui"]] = rows
    Path("tmp/task-rf-attribution/thingsboard-frames.json").write_text(json.dumps(out) + "\n")
    print(d["name"], len(rows), flush=True)
