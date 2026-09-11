#!/usr/bin/env python3
"""Compare audited S3 recovery candidates with live Mac Studio source paths."""

from __future__ import annotations

import argparse
import csv
import json
import shlex
import subprocess
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path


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


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--host", required=True)
    parser.add_argument("--identity", type=Path, required=True)
    return parser.parse_args()


def atomic_json(path: Path, payload: dict[str, object]) -> None:
    """Atomically write a JSON report."""

    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    temporary.replace(path)


def main() -> int:
    """Run the remote exact-path comparison and summarize its local report."""

    args = parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(args.output.suffix + ".tmp")
    command = [
        "ssh",
        "-i",
        str(args.identity),
        "-o",
        "IdentitiesOnly=yes",
        "-o",
        "BatchMode=yes",
        "-o",
        "ConnectTimeout=8",
        args.host,
        f"python3 -c {shlex.quote(REMOTE_PROGRAM)}",
    ]
    with args.candidates.open("rb") as source, temporary.open("wb") as destination:
        completed = subprocess.run(
            command,
            stdin=source,
            stdout=destination,
            stderr=subprocess.PIPE,
            check=False,
        )
    if completed.returncode != 0:
        temporary.unlink(missing_ok=True)
        sys.stderr.buffer.write(completed.stderr)
        return completed.returncode
    temporary.replace(args.output)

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
    atomic_json(args.summary, payload)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
