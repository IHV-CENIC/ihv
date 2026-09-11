#!/usr/bin/env python3
"""Compare audited S3 recovery candidates with live Mac Studio source paths."""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from storage.recovery.remote_candidate_scan import (  # noqa: E402
    parse_candidate_scan_args,
    transfer_candidate_report,
)

from storage.recovery.report_files import write_recovery_report  # noqa: E402


REMOTE_PROGRAM = r"""
import csv
import os
import sys
from concurrent.futures import ThreadPoolExecutor

EXTERNAL_UPLOAD = "/Volumes/ihv-studio-ext/IHV-UPLOAD"
NVME_UPLOAD = "/Volumes/ihv-cenic-nvme/IHV-UPLOAD"
EXTERNAL_SORTED = "/Volumes/ihv-studio-ext/IHV/SORTED"
NVME_SORTED = "/Volumes/ihv-cenic-nvme/IHV/SORTED"
FIELDS = [
    "deleted_at_utc",
    "key",
    "expected_size",
    "etag",
    "prior_version_id",
    "external_exact_size",
    "nvme_exact_size",
    "external_sorted_size",
    "nvme_sorted_size",
    "classification",
]


def file_size(path):
    try:
        result = os.stat(path, follow_symlinks=False)
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError as exc:
        return "ERROR:%s" % exc
    if not os.path.isfile(path):
        return "NONFILE"
    return result.st_size


def matches(value, expected):
    return isinstance(value, int) and value == expected


def encode(value):
    return "" if value is None else str(value)


def check(row):
    key = row["key"]
    prefix = "IHV_UPLOAD/"
    if not key.startswith(prefix):
        raise RuntimeError("candidate outside IHV_UPLOAD/: %s" % key)
    relative = key[len(prefix):]
    expected = int(row["size"])
    external_exact = file_size(os.path.join(EXTERNAL_UPLOAD, relative))
    nvme_exact = file_size(os.path.join(NVME_UPLOAD, relative))
    external_sorted = None
    nvme_sorted = None
    if relative.startswith("_sorted_data/"):
        sorted_relative = relative[len("_sorted_data/"):]
        external_sorted = file_size(os.path.join(EXTERNAL_SORTED, sorted_relative))
        nvme_sorted = file_size(os.path.join(NVME_SORTED, sorted_relative))

    exact_external_match = matches(external_exact, expected)
    exact_nvme_match = matches(nvme_exact, expected)
    sorted_external_match = matches(external_sorted, expected)
    sorted_nvme_match = matches(nvme_sorted, expected)
    values = (external_exact, nvme_exact, external_sorted, nvme_sorted)
    present_values = [value for value in values if value is not None]
    wrong_size = any(
        isinstance(value, int) and value != expected for value in present_values
    )
    errors = any(isinstance(value, str) for value in present_values)
    if errors:
        classification = "read_error"
    elif wrong_size:
        classification = "path_size_conflict"
    elif exact_external_match and exact_nvme_match:
        classification = "both_upload_trees_exact_size"
    elif sorted_external_match and sorted_nvme_match:
        classification = "both_sorted_trees_exact_size"
    elif exact_external_match:
        classification = "external_upload_exact_size_only"
    elif exact_nvme_match:
        classification = "nvme_upload_exact_size_only"
    elif sorted_external_match:
        classification = "external_sorted_exact_size_only"
    elif sorted_nvme_match:
        classification = "nvme_sorted_exact_size_only"
    else:
        classification = "absent_at_exact_and_mapped_paths"
    return {
        "deleted_at_utc": row["deleted_at_utc"],
        "key": key,
        "expected_size": str(expected),
        "etag": row["etag"],
        "prior_version_id": row["prior_version_id"],
        "external_exact_size": encode(external_exact),
        "nvme_exact_size": encode(nvme_exact),
        "external_sorted_size": encode(external_sorted),
        "nvme_sorted_size": encode(nvme_sorted),
        "classification": classification,
    }


reader = csv.DictReader(sys.stdin)
writer = csv.DictWriter(sys.stdout, fieldnames=FIELDS, lineterminator="\n")
writer.writeheader()
with ThreadPoolExecutor(max_workers=24) as executor:
    chunk = []
    for row in reader:
        chunk.append(row)
        if len(chunk) >= 4096:
            for result in executor.map(check, chunk):
                writer.writerow(result)
            sys.stdout.flush()
            chunk = []
    if chunk:
        for result in executor.map(check, chunk):
            writer.writerow(result)
sys.stdout.flush()
"""


def main() -> int:
    """Run the remote exact-path comparison and summarize its local report."""

    args = parse_candidate_scan_args(__doc__)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result = transfer_candidate_report(
        candidates=args.candidates,
        output=args.output,
        host=args.host,
        identity=args.identity,
        program=REMOTE_PROGRAM,
        capture_stderr=True,
    )
    if result != 0:
        return result

    status_counts: Counter[str] = Counter()
    status_bytes: Counter[str] = Counter()
    top_level_counts: dict[str, Counter[str]] = {}
    with args.output.open(newline="", encoding="utf-8") as report:
        for row in csv.DictReader(report):
            status = row["classification"]
            size = int(row["expected_size"])
            status_counts[status] += 1
            status_bytes[status] += size
            relative = row["key"][len("IHV_UPLOAD/") :]
            top_level = relative.split("/", 1)[0] or "(root)"
            top_level_counts.setdefault(top_level, Counter())[status] += 1
    payload: dict[str, object] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "host": args.host,
        "candidate_source": str(args.candidates),
        "comparison_report": str(args.output),
        "status_counts": dict(sorted(status_counts.items())),
        "status_bytes": dict(sorted(status_bytes.items())),
        "top_level_status_counts": {
            key: dict(sorted(value.items())) for key, value in sorted(top_level_counts.items())
        },
        "candidate_count": sum(status_counts.values()),
        "candidate_bytes": sum(status_bytes.values()),
    }
    write_recovery_report(args.summary, payload, create_parents=False)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
