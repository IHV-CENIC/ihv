import json
import csv
import re
from pathlib import Path
from urllib.parse import unquote

report = Path("tmp/tasks/sensors/chirpstack/sensor-rf-summary-2026-09-09.md")
p = json.loads(
    Path("tmp/tasks/sensors/chirpstack/evidence/2026-09-09-sensor-rf-summary.json").read_text()
)
rows = list(csv.DictReader(Path("GIS/data/IHV Sensors.csv").open()))
assert len(p["devices"]) == 25
for d in p["devices"]:
    assert d["resets"] == d["duplicates"] == 0
    assert d["missing"] == sum(g["missing"] for g in d["gaps"])
    assert d["span"] == d["missing"] + d["received"]
    assert abs(d["loss_percent"] - 100 * d["missing"] / d["span"]) < 1e-9
    assert any(
        r["euid"].lower() == d["dev_eui"]
        and r["Label"] == d["label"]
        and r["Block"] == d["block"]
        and r["Slope"] == d["slope"]
        for r in rows
    )
    assert d["name"] in report.read_text()
for link in re.findall(r"\]\(([^)]+)\)", report.read_text()):
    if "://" not in link:
        assert (report.parent / unquote(link.split("#")[0])).exists(), link
print(
    (
        "PASS: 25 unique device records, inventory labels and locations, all gap totals an"
        "d rates, report membership, local links"
    )
)
