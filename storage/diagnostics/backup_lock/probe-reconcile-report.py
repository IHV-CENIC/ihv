import json
from collections import Counter
from pathlib import Path

p = Path(
    "/Volumes/ihv-studio-ext/.ihv-preupload-reconcile/reports/20260906T090011Z/preupload-reconcile-report.json"
)
d = json.loads(p.read_text())
print("dry_run:", d["dry_run"])
print("sorted_plan_counts:", d["sorted_plan_counts"])
print("reconcile reasons:", dict(Counter(row.get("reason") for row in d["moves"])))
print("first move:", d["moves"][0])
print("copy_report:", d["copy_report"])
