import json
from pathlib import Path
from datetime import datetime

root = Path("tmp/task-rf-attribution")
a = datetime.fromisoformat("2026-09-06T18:46:58.971720+00:00")
b = datetime.fromisoformat("2026-09-09T18:46:58.971720+00:00")
items = []
bad = 0
for log_record in (root / "watchdog.log").read_text().splitlines():
    try:
        r = json.loads(log_record)
    except ValueError:
        bad += 1
        continue
    if not isinstance(r, dict) or not r.get("observed_at"):
        continue
    if a <= datetime.fromisoformat(r["observed_at"]) < b:
        items.append(r)
relevant = {
    "primary-broker-process",
    "private-broker-process",
    "archive-consumer-process",
    "replay-worker-process",
    "mqtt-bridge",
    "application-receipt-freshness",
    "gateway-receipt-freshness",
    "container-restarts",
}
fail = []
for r in items:
    for c in r.get("checks", []):
        if c["name"] in relevant and not c.get("ok"):
            fail.append(
                {"at": r["observed_at"], "check": c["name"], "summary": c.get("summary")}
            )
times = sorted(datetime.fromisoformat(r["observed_at"]).timestamp() for r in items)
out = {
    "samples": len(items),
    "non_json_lines_in_log": bad,
    "relevant_failures": fail,
    "max_sample_gap_seconds": max((y - x for x, y in zip(times, times[1:])), default=None),
    "first": items[0]["observed_at"] if items else None,
    "last": items[-1]["observed_at"] if items else None,
}
(root / "watchdog-summary.json").write_text(json.dumps(out, indent=2) + "\n")
print(json.dumps(out, indent=2)[:3000])
