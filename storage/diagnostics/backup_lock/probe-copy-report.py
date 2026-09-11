import json
from collections import Counter
from pathlib import Path

root = Path("/Volumes/ihv-studio-ext/.ihv-preupload-reconcile/reports/20260906T090011Z")
d = json.loads((root / "sorting-copy-report.json").read_text())
print(type(d).__name__)
print(list(d)[:30] if isinstance(d, dict) else "list length " + str(len(d)))
for key, value in d.items():
    if isinstance(value, list):
        print(key, len(value), "sample", value[:1])
    elif key in {"summary", "counts"}:
        print(key, value)
m = json.loads((root / "preupload-reconcile-report.json").read_text())["moves"]
print("extensions:", dict(Counter(Path(r["source"]).suffix for r in m)))
