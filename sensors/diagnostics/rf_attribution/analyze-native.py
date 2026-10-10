from typing import Any
import csv
import json
from pathlib import Path
from collections import Counter
from datetime import datetime
from chirpstack_api import gw

root = Path("tmp/task-rf-attribution")
report = json.loads(
    Path("tmp/tasks/sensors/chirpstack/evidence/2026-09-09-sensor-rf-summary.json").read_text()
)
tb = json.loads((root / "thingsboard-frames.json").read_text())
native = list(csv.DictReader((root / "native.csv").open()))
app = list(csv.DictReader((root / "application.csv").open()))
delivery = list(csv.DictReader((root / "delivery.csv").open()))
gateway: list[dict[str, Any]] = []
types: Counter[int] = Counter()
crc: Counter[int] = Counter()
for row in csv.DictReader((root / "gateway.csv").open()):
    f = gw.UplinkFrame.FromString(bytes.fromhex(row["payload_hex"]))
    b = f.phy_payload
    types[b[0] >> 5 if b else -1] += 1
    crc[f.rx_info.crc_status] += 1
    if len(b) < 12 or b[0] >> 5 not in (2, 4):
        continue
    gateway.append(
        {
            "id": row["gateway_frame_id"],
            "addr": b[1:5][::-1].hex(),
            "fcnt16": int.from_bytes(b[6:8], "little"),
            "captured_at": row["captured_at"],
            "crc": f.rx_info.crc_status,
            "rssi": f.rx_info.rssi,
            "snr": f.rx_info.snr,
            "qos": row["mqtt_qos"],
        }
    )
out: dict[str, Any] = {
    "window": {"start": report["start"], "end": report["end"]},
    "native_count": len(native),
    "application_count": len(app),
    "gateway_data_count": len(gateway),
    "gateway_mtypes": dict(types),
    "gateway_crc_statuses": dict(crc),
    "delivery_states": dict(Counter((d["sink"] + ":" + d["status"]) for d in delivery)),
    "devices": [],
}
for d in report["devices"]:
    eui = d["dev_eui"]
    ns = [r for r in native if r["dev_eui"] == eui]
    aps = [r for r in app if r["dev_eui"] == eui]
    addrs = {r["dev_addr"] for r in ns}
    frames = sorted(tb[eui], key=lambda x: x["ts"])
    tbc = {int(r["value"]) for r in frames}
    missing = set(range(min(tbc), max(tbc) + 1)) - tbc
    nc = {int(r["f_cnt"]) for r in ns}
    ac = {int(r["f_cnt"]) for r in aps}
    matches = []
    for count in sorted(missing):
        before = max(r["ts"] for r in frames if int(r["value"]) < count)
        after = min(r["ts"] for r in frames if int(r["value"]) > count)
        received = [
            r
            for r in gateway
            if r["addr"] in addrs
            and r["fcnt16"] == count % 65536
            and before - 60000
            <= datetime.fromisoformat(r["captured_at"]).timestamp() * 1000
            <= after + 60000
        ]
        if received:
            matches.append({"counter": count, "gateway_records": received})
    rec = {
        "name": d["name"],
        "dev_eui": eui,
        "dev_addrs": sorted(addrs),
        "thingsboard_missing": len(missing),
        "missing_found_native": sorted(missing & nc),
        "missing_found_application": sorted(missing & ac),
        "missing_found_gateway": matches,
        "native_missing_application": sorted(nc - ac),
        "native_missing_thingsboard": sorted(nc - tbc),
        "thingsboard_missing_native": sorted(tbc - nc),
    }
    out["devices"].append(rec)
    print(
        d["name"],
        "gaps",
        len(missing),
        "in native",
        len(missing & nc),
        "in MQTT",
        len(missing & ac),
        "in gateway",
        len(matches),
        flush=True,
    )
(root / "native-comparison.json").write_text(json.dumps(out, indent=2) + "\n")
(root / "gateway-decoded.json").write_text(json.dumps(gateway) + "\n")
print(out["delivery_states"])
print("crc", crc)
