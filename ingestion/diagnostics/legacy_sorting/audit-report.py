import json
from collections import Counter
from pathlib import Path, PurePosixPath

report = Path(
    "/Volumes/ihv-studio-ext/.ihv-preupload-reconcile/reports/20260906T090011Z/sorting-copy-report.json"
)
operations = json.loads(report.read_text())["operations"]
print(
    "destination prefixes:",
    dict(Counter(str(PurePosixPath(r["destination_key"]).parent) for r in operations)),
)
print("destination state:", dict(Counter(r.get("destination_state") for r in operations)))
print("source status:", dict(Counter(r.get("source_delete_status") for r in operations)))
print(
    "local candidate directories:",
    [
        str(p)
        for p in Path("/Volumes/ihv-studio-ext").iterdir()
        if "quarantine" in p.name.lower() or p.name in {"IHV", "IHV-UPLOAD"}
    ],
)
print(
    "quarantine root directories:",
    [
        str(p)
        for p in Path("/Volumes/ihv-studio-ext/IHV-UPLOAD").iterdir()
        if "quarantine" in p.name.lower()
    ],
)
