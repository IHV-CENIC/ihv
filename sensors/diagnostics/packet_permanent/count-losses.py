import json
import re
import collections
from pathlib import Path
from sensors.thingsboard.thingsboard_auth import (
    THINGSBOARD_CREDENTIALS_PATH,
    load_authenticated_session,
)
from sensors.thingsboard.thingsboard_telemetry_window_reads import fetch_timeseries_rows

r = Path("tmp/task-packet-permanent")
xs = json.loads((r / "tb-timeouts.json").read_text())
groups = collections.defaultdict(list)
for x in xs:
    if not x["counter"]:
        continue
    log_record = x["log"]
    dev_match = re.search(r"originator=([a-f0-9-]+)", log_record)
    if dev_match is None:
        raise ValueError("Timeout record has no originator")
    dev = dev_match.group(1)
    meta_match = re.search(r"metaData=TbMsgMetaData\(data=\{(.*?)\}\)", log_record)
    if meta_match is None:
        raise ValueError("Timeout record has no metadata")
    meta = meta_match.group(1)
    time_match = re.search(r"(?:^|, )ts=(\d+)", meta)
    if time_match is None:
        raise ValueError("Timeout metadata has no timestamp")
    ts = int(time_match.group(1))
    groups[dev].append({"name": x["device"], "ts": ts, "counter": int(x["counter"])})
s = load_authenticated_session(THINGSBOARD_CREDENTIALS_PATH)
out = []
for dev, entries in groups.items():
    rows = fetch_timeseries_rows(
        s,
        device_id=dev,
        keys=["f_cnt"],
        start_ts=min(x["ts"] for x in entries) - 1,
        end_ts=max(x["ts"] for x in entries) + 1,
        limit=100000,
    )["f_cnt"]
    stored = {(x["ts"], int(float(x["value"]))) for x in rows}
    for e in entries:
        e.update(device_id=dev, present=(e["ts"], e["counter"]) in stored)
    out += entries
    print(
        entries[0]["name"],
        len(entries),
        "timeouts,",
        sum(not x["present"] for x in entries),
        "missing",
        flush=True,
    )
(r / "tb-timeout-persistence.json").write_text(json.dumps(out, indent=2) + "\n")
