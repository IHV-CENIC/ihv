import json
from pathlib import Path
from datetime import datetime, timezone
from sensors.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH
from sensors.thingsboard.thingsboard_device_queries import load_device_snapshot
from sensors.thingsboard.thingsboard_entities import entity_id_from_item
from sensors.thingsboard.thingsboard_telemetry_window_reads import fetch_timeseries_rows
from sensors.thingsboard.thingsboard_transport import session_request

r = Path("tmp/task-packet-permanent")
snap = load_device_snapshot(THINGSBOARD_CREDENTIALS_PATH, 100)
start = int(
    datetime.fromisoformat(
        json.loads((r / "quad-deployment.json").read_text())["applied_at"]
    ).timestamp()
    * 1000
)
end = int(datetime.now(timezone.utc).timestamp() * 1000)
out = {}
for n in ["SE0X-LS-1", "SE0X-LS-2", "SE0X-LS-3", "SE0X-LS-4", "SDI-12-LS-US915-3"]:
    device_id = entity_id_from_item(snap.by_name[n])
    if device_id is None:
        raise ValueError("Device inventory entry has no identifier")
    rows = fetch_timeseries_rows(
        snap.session,
        device_id=device_id,
        keys=["f_cnt"],
        start_ts=start,
        end_ts=end,
        limit=1000,
    )
    out[n] = rows
p = json.loads((Path("tmp/task-packet-defects/tb-profile-before.json")).read_text())
assert (
    session_request(snap.session, path="/api/deviceProfile/" + p["id"]["id"], method="GET")
    == p
)
(r / "live-progress.json").write_text(
    json.dumps(
        {
            "start_ts": start,
            "end_ts": end,
            "thingsboard_profile_unchanged": True,
            "devices": out,
        },
        indent=2,
    )
    + "\n"
)
print({n: len(v.get("f_cnt", [])) for n, v in out.items()})
