import csv
import json
from pathlib import Path

base = Path("tmp/tasks/sensors/chirpstack")
report = json.loads(Path("tmp/task-rf-sensors/current.json").read_text())
inventory = list(csv.DictReader(Path("gis/data/IHV Sensors.csv").open()))
for d in report["devices"]:
    rows = [r for r in inventory if r["euid"].lower() == d["dev_eui"]]
    parent = [r for r in rows if " Sensor " not in r["Device Name"]]
    assert len(parent) == 1, (d["name"], len(parent))
    r = parent[0]
    d.update(
        label=r["Label"],
        block=r["Block"],
        slope=r["Slope"],
        probe_labels=[r["Label"] for r in rows if r not in parent],
    )
    d["assessment"] = (
        "likely RF loss"
        if d["missing"] and d["loss_percent"] >= 3 and (d["rssi"] <= -105 or d["snr"] <= 3)
        else "small gap; RF attribution uncertain"
    )
assert len(report["devices"]) == 25, len(report["devices"])
assert len({d["dev_eui"] for d in report["devices"]}) == 25
out = base / "evidence/2026-09-09-sensor-rf-summary.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
likely = sorted(
    [d for d in report["devices"] if d["assessment"] == "likely RF loss"],
    key=lambda d: d["loss_percent"],
    reverse=True,
)
lines = [
    "# Sensor packet loss, September 9, 2026",
    "",
    f"Fresh 72-hour window: {report['start']} to {report['end']} (UTC).",
    "",
    (
        f"{len(likely)}"
        " nodes have at least 3% missing counter values and weak or ma"
        "rginal radio measurements."
    ),
    "The largest losses are on the Ca upslope quad node and CO₂ unit 8 in F downslope.",
    (
        "These are likely RF-loss candidates. The percentages include all observed counter"
        " gaps, not proven RF-only losses."
    ),
    "",
    "## Sensors with likely RF loss",
    "",
    "| Device | Nice label | Block | Slope | Missing / span | Loss | Median RSSI / SNR |",
    "| --- | --- | --- | --- | --- | --- | --- |",
]
for d in likely:
    lines.append(
        f"| {d['name']} | {d['label']} | {d['block']} | {d['slope'] or ('unspecified')} | {
            d[('missing')]
        } / {d['span']} | {d[('loss_percent')]:.2f}% | {d['rssi']:.1f} dBm / {
            d['snr']:.1f} dB |"
    )
lines += [
    "",
    (
        "Each quad row covers its four probes, labeled with the same base name plus `Senso"
        "r 1` through `Sensor 4`."
    ),
    (
        "They share one radio and one packet-loss rate. Exact probe labels and DevEUIs are"
        " retained in the JSON evidence."
    ),
    "",
    "## Other active nodes",
    "",
    "| Device | Nice label | Block | Slope | Missing / span | Loss |",
    "| --- | --- | --- | --- | --- | --- |",
]
for d in report["devices"]:
    if d in likely:
        continue
    lines.append(
        f"| {d['name']} | {d['label']} | {d['block']} | {d['slope'] or ('unspecified')} | {
            d[('missing')]
        } / {d['span']} | {d[('loss_percent')]:.2f}% |"
    )
lines += [
    "",
    (
        "These smaller gaps do not establish RF problems. No analyzed active node had a co"
        "unter reset or repeated counter."
    ),
    (
        "The RAK earthquake node has no matching current ThingsBoard inventory entry. The "
        "August audit recorded it as never joined."
    ),
    "",
    (
        "[Fresh counters, radio summaries, and gap boundaries](evidence/2026-09-09-s"
        "ensor-rf-summary.json) preserve the evidence."
    ),
    "",
]
lines += [Path("tmp/task-rf-sensors/report-body.md").read_text()]
(base / "sensor-rf-summary-2026-09-09.md").write_text("\n".join(lines))
print("RF candidates", len(likely))
