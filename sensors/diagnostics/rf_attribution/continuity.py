import csv
import json
from pathlib import Path
from datetime import datetime
from collections import defaultdict

root = Path("tmp/task-rf-attribution")
g = json.loads((root / "gateway-decoded.json").read_text())
native = list(csv.DictReader((root / "native.csv").open()))
index = defaultdict(list)
for r in g:
    index[(r["addr"], r["fcnt16"])].append(
        datetime.fromisoformat(r["captured_at"]).timestamp()
    )
missing = []
latencies = []
for r in native:
    t = datetime.fromisoformat(r["time"]).timestamp()
    near = [x for x in index[(r["dev_addr"], int(r["f_cnt"]) % 65536)] if abs(x - t) <= 60]
    if not near:
        missing.append({"name": r["dev_eui"], "counter": int(r["f_cnt"]), "time": r["time"]})
    else:
        latencies.append(min(abs(x - t) for x in near))
alltimes = sorted(datetime.fromisoformat(r["captured_at"]).timestamp() for r in g)
pauses = [
    {
        "from": datetime.fromtimestamp(a).astimezone().isoformat(),
        "to": datetime.fromtimestamp(b).astimezone().isoformat(),
        "seconds": b - a,
    }
    for a, b in zip(alltimes, alltimes[1:])
    if b - a > 90
]
out = {
    "native_records": len(native),
    "native_records_without_gateway_match_within_60s": missing,
    "max_matching_latency_seconds": max(latencies),
    "gateway_data_pauses_over_90s": pauses,
}
(root / "continuity.json").write_text(json.dumps(out, indent=2) + "\n")
print(json.dumps(out, indent=2))
