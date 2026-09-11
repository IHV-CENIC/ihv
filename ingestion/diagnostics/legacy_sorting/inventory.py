"""Read legacy-report destinations, current S3 metadata, and local candidate inventories."""

import json
import os
from pathlib import Path
import subprocess
import sys
from collections import defaultdict

report = Path(
    "/Volumes/ihv-studio-ext/.ihv-preupload-reconcile/reports/20260906T090011Z/sorting-copy-report.json"
)
operations = json.loads(report.read_text())["operations"]
names = {Path(row["destination_key"]).name for row in operations}
by_name = defaultdict(list)
for prefix in ("IHV/SORTED/BLOCKS/", "IHV_UPLOAD/_sorted_data/", "IHV_UPLOAD/_unsorted/"):
    print("Listing S3 " + prefix, file=sys.stderr, flush=True)
    result = subprocess.run(
        [
            "aws",
            "--endpoint-url",
            os.environ["S3_ENDPOINT_URL"],
            "s3api",
            "list-objects-v2",
            "--bucket",
            "ihv-cenic",
            "--prefix",
            prefix,
            "--output",
            "json",
            "--no-cli-pager",
        ],
        capture_output=True,
        text=True,
        timeout=240,
    )
    if result.returncode:
        raise RuntimeError(result.stderr[-500:])
    items = json.loads(result.stdout).get("Contents") or []
    for item in items:
        if Path(item["Key"]).name in names:
            by_name[Path(item["Key"]).name].append(
                {k: item.get(k) for k in ("Key", "Size", "ETag")}
            )
    print("Listed " + str(len(items)) + " objects", file=sys.stderr, flush=True)
local_by_name = defaultdict(list)
roots = [
    "/Volumes/ihv-studio-ext/IHV/SORTED",
    "/Volumes/ihv-studio-ext/IHV-UPLOAD/_sorted_data",
    "/Volumes/ihv-studio-ext/IHV-UPLOAD/_unsorted",
    "/Volumes/ihv-studio-ext/IHV-UPLOAD/_quarantine",
    "/Volumes/ihv-studio-ext/IHV-UPLOAD-QUARANTINE",
    "/Volumes/ihv-studio-ext/IHV-UPLOAD-BISYNC-QUARANTINE",
    "/Volumes/ihv-studio-ext/.backup-quarantine-IHV-UPLOAD-20260728T001455Z",
]
errors: list[str] = []
for root in roots:
    print("Walking " + root, file=sys.stderr, flush=True)
    for parent, dirs, files in os.walk(root, onerror=lambda e: errors.append(str(e))):
        for name in files:
            if name in names:
                path = Path(parent) / name
                try:
                    local_by_name[name].append(
                        {"path": str(path), "size": path.stat().st_size}
                    )
                except OSError as e:
                    errors.append(str(e))
rows = []
for operation in operations:
    name = Path(operation["destination_key"]).name
    expected = operation["source_etag"].strip('"')
    candidates = by_name[name]
    matching = [x for x in candidates if (x.get("ETag") or "").strip('"') == expected]
    local = local_by_name[name]
    rows.append(
        {
            "source_key": operation["source_key"],
            "legacy_destination_key": operation["destination_key"],
            "expected_etag": expected,
            "s3_matches": matching,
            "s3_candidates": candidates,
            "local_candidates": local,
            "local_matching_s3_sizes": [
                x for x in local if any(x["size"] == y["Size"] for y in matching)
            ],
        }
    )
counts = {
    "operations": len(rows),
    "s3_etag_match": sum(bool(r["s3_matches"]) for r in rows),
    "canonical_s3_etag_match": sum(
        any(x["Key"].startswith("IHV/SORTED/BLOCKS/") for x in r["s3_matches"]) for r in rows
    ),
    "local_name_match": sum(bool(r["local_candidates"]) for r in rows),
    "local_name_size_match": sum(bool(r["local_matching_s3_sizes"]) for r in rows),
    "scan_errors": len(errors),
}
print(json.dumps({"counts": counts, "errors": errors, "rows": rows}, indent=2))
