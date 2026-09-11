import json
from pathlib import Path

p = json.loads(Path("tmp/task-rf-sensors/current.json").read_text())
print(p["start"], p["end"])
for d in p["devices"]:
    print(
        d["name"],
        d["label"],
        d["block"],
        d["slope"],
        d["received"],
        d["missing"],
        round(d["loss_percent"] or 0, 2),
        d["rssi"],
        d["snr"],
        d["resets"],
        d["duplicates"],
    )
