from typing import Any
import csv
import json
from pathlib import Path

report = json.loads(
    Path("tmp/tasks/sensors/chirpstack/evidence/2026-09-09-sensor-rf-summary.json").read_text()
)
tb = json.loads(Path("tmp/task-rf-attribution/thingsboard-frames.json").read_text())
out: dict[str, Any] = {
    "window": {"start": report["start"], "end": report["end"]},
    "scope": (
        "ThingsBoard versus external PostgreSQL sink. Both depend on the local archive/rep"
        "lay path. Agreement cannot exclude an earlier shared loss."
    ),
    "devices": [],
}
for d in report["devices"]:
    path = Path(f"tmp/task-rf-attribution/sink-{d['dev_eui']}.csv")
    if not path.exists():
        continue
    frames = sorted(tb[d["dev_eui"]], key=lambda r: r["ts"])
    counters = [int(r["value"]) for r in frames]
    assert all(b > a for a, b in zip(counters, counters[1:]))
    missing = set(range(min(counters), max(counters) + 1)) - set(counters)
    assert len(missing) == d["missing"]
    sink = list(csv.DictReader(path.open()))
    sink_counters = {int(r["f_cnt"]) for r in sink if r["f_cnt"]}
    recovered = sorted(missing & sink_counters)
    rec = {
        "name": d["name"],
        "dev_eui": d["dev_eui"],
        "thingsboard_received": len(counters),
        "thingsboard_missing": len(missing),
        "postgres_received": len(sink),
        "missing_in_thingsboard_present_in_postgres": recovered,
        "thingsboard_counters_absent_from_postgres": sorted(set(counters) - sink_counters),
        "missing_from_both": sorted(missing - sink_counters),
    }
    out["devices"].append(rec)
    print(
        d["name"],
        "TB gaps",
        len(missing),
        "found in PG",
        len(recovered),
        "TB received absent PG",
        len(rec["thingsboard_counters_absent_from_postgres"]),
    )
Path("tmp/task-rf-attribution/sink-comparison.json").write_text(
    json.dumps(out, indent=2) + "\n"
)
