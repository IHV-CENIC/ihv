from typing import Any
import csv
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from collections import Counter
from sensors.inventory.sensor_inventory_policy import is_ignored_sensor_identity
from sensors.thingsboard.thingsboard_auth import THINGSBOARD_CREDENTIALS_PATH
from sensors.thingsboard.thingsboard_device_queries import load_device_snapshot
from sensors.thingsboard.thingsboard_entities import entity_id_from_item
from sensors.thingsboard.thingsboard_telemetry_window_reads import fetch_timeseries_rows

root = Path("tmp/task-rf-sensors")
snapshot = load_device_snapshot(THINGSBOARD_CREDENTIALS_PATH, page_size=100)
old = json.loads(
    Path("tmp/tasks/sensors/chirpstack/evidence/lorawan-fleet-rf-audit.json").read_text()
)
inventory = {
    r["euid"].lower(): r for r in csv.DictReader(Path("gis/data/IHV Sensors.csv").open())
}
end = datetime.now(timezone.utc)
start = end - timedelta(hours=72)
report: dict[str, Any] = {
    "start": start.isoformat(),
    "end": end.isoformat(),
    "source": "ThingsBoard retained telemetry; counter gaps are not RF-only proof",
    "devices": [],
}
if (root / "current.json").exists():
    report = json.loads((root / "current.json").read_text())
    start = datetime.fromisoformat(report["start"])
    end = datetime.fromisoformat(report["end"])
for device in old["devices"]:
    eui = device["dev_eui"]
    inv = inventory.get(eui, {})
    if any(d["dev_eui"] == eui for d in report["devices"]):
        continue
    if is_ignored_sensor_identity(device_name=device["name"], dev_eui=eui):
        continue
    candidates = [
        x
        for x in snapshot.device_infos
        if x.get("name")
        in (device["name"], inv.get("IDB Device Name"), inv.get("Device Name"))
    ]
    if not candidates and device["classification"] == "inactive":
        report["excluded_inactive"] = {
            "name": device["name"],
            "dev_eui": eui,
            "reason": (
                "No matching current ThingsBoard inventory entry; historically never joined"
            ),
        }
        continue
    if len(candidates) != 1:
        raise ValueError(f"Inventory match count {device['name']}: {len(candidates)}")
    info = candidates[0]
    device_id = entity_id_from_item(info)
    if device_id is None:
        raise ValueError("Device inventory entry has no identifier")
    rows: dict[str, list[dict[str, Any]]] = {k: [] for k in ("f_cnt", "rssi", "snr", "dr")}
    for h in range(0, 72, 6):
        window_start = start + timedelta(hours=h)
        window_end = min(window_start + timedelta(hours=6), end)
        part = fetch_timeseries_rows(
            snapshot.session,
            device_id=device_id,
            keys=tuple(rows),
            start_ts=int(window_start.timestamp() * 1000),
            end_ts=int(window_end.timestamp() * 1000) - 1,
            limit=10000,
        )
        if any(len(v) >= 10000 for v in part.values()):
            raise ValueError("Query truncated")
        for k in rows:
            rows[k].extend(part.get(k, []))
    seq = sorted(rows["f_cnt"], key=lambda x: x["ts"])
    missing = 0
    resets = 0
    duplicates = 0
    gaps = []
    for a, b in zip(seq, seq[1:]):
        delta = int(b["value"]) - int(a["value"])
        if delta < 0:
            resets += 1
        elif delta == 0:
            duplicates += 1
        elif delta > 1:
            missing += delta - 1
            gaps.append({"start_ts": a["ts"], "end_ts": b["ts"], "missing": delta - 1})
    span = len(seq) - duplicates + missing
    record = {
        "name": device["name"],
        "dev_eui": eui,
        "label": inv.get("Label"),
        "block": inv.get("Block"),
        "slope": inv.get("Slope"),
        "received": len(seq),
        "missing": missing,
        "span": span,
        "loss_percent": 100 * missing / span if span else None,
        "resets": resets,
        "duplicates": duplicates,
        "gaps": gaps,
    }
    for k in ("rssi", "snr"):
        record[k] = median(float(x["value"]) for x in rows[k]) if rows[k] else None
    record["dr"] = dict(Counter(int(x["value"]) for x in rows["dr"]))
    report["devices"].append(record)
    (root / "current.json").write_text(json.dumps(report, indent=2) + "\n")
    print(device["name"], len(seq), missing, record["rssi"], record["snr"], flush=True)
