#!/usr/bin/env python3
"""Content-verify Studio copies for candidates lacking a live S3 ETag match."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import shlex
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from botocore.config import Config
from botocore.session import get_session


SAMPLE_BYTES = 64 * 1024
ROOTS = {
    "external_ihv": "/Volumes/ihv-studio-ext/IHV",
    "external_upload": "/Volumes/ihv-studio-ext/IHV-UPLOAD",
    "nvme_upload": "/Volumes/ihv-cenic-nvme/IHV-UPLOAD",
    "external_preupload_quarantine": "/Volumes/ihv-studio-ext/IHV-UPLOAD-QUARANTINE",
    "external_bisync_quarantine": "/Volumes/ihv-studio-ext/IHV-UPLOAD-BISYNC-QUARANTINE",
    ("external_backup_quarantine"): (
        "/Volumes/ihv-studio-ext/.backup-quarantine-IHV-UPLOAD-20260728T001455Z"
    ),
    "nvme_bisync_bootstrap": "/Volumes/ihv-cenic-nvme/.ihv-upload-bisync-bootstrap",
    "external_i360studio": "/Volumes/ihv-studio-ext/i360studio",
    "nvme_i360studio": "/Volumes/ihv-cenic-nvme/i360studio",
}


REMOTE_PROGRAM = r"""
import csv
import hashlib
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

SAMPLE_BYTES = 64 * 1024
FIELDS = [
    "key",
    "size",
    "etag",
    "prior_version_id",
    "source_kind",
    "local_status",
    "verified_local_path",
    "local_checks_json",
    "error",
]


def ranges(size):
    if size <= SAMPLE_BYTES:
        return [(0, max(0, size - 1))]
    starts = {0, max(0, (size - SAMPLE_BYTES) // 2), max(0, size - SAMPLE_BYTES)}
    return [(start, min(size - 1, start + SAMPLE_BYTES - 1)) for start in sorted(starts)]


def stable_md5(path, expected_size):
    before = os.stat(path, follow_symlinks=False)
    if not os.path.isfile(path) or before.st_size != expected_size:
        raise RuntimeError("path is absent, non-file, or wrong size")
    digest = hashlib.md5()
    with open(path, "rb", buffering=0) as source:
        while True:
            chunk = source.read(8 * 1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    after = os.stat(path, follow_symlinks=False)
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise RuntimeError("file changed while hashing")
    return digest.hexdigest(), before.st_mtime_ns


def stable_samples(path, expected_size):
    before = os.stat(path, follow_symlinks=False)
    if not os.path.isfile(path) or before.st_size != expected_size:
        raise RuntimeError("path is absent, non-file, or wrong size")
    samples = []
    with open(path, "rb", buffering=0) as source:
        for start, end in ranges(expected_size):
            source.seek(start)
            content = source.read(end - start + 1)
            if len(content) != end - start + 1:
                raise RuntimeError("short sample read at %d-%d" % (start, end))
            samples.append(
                {"start": start, "end": end, "sha256": hashlib.sha256(content).hexdigest()}
            )
    after = os.stat(path, follow_symlinks=False)
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise RuntimeError("file changed while sampling")
    return samples, before.st_mtime_ns


def check(row):
    expected_size = int(row["size"])
    expected_etag = row["etag"].strip('"')
    paths = json.loads(row["local_paths_json"])
    checks = []
    errors = []
    multipart = "-" in expected_etag
    for path in paths:
        try:
            if multipart:
                samples, mtime_ns = stable_samples(path, expected_size)
                checks.append({"path": path, "mtime_ns": mtime_ns, "samples": samples})
            else:
                md5, mtime_ns = stable_md5(path, expected_size)
                checks.append({"path": path, "mtime_ns": mtime_ns, "md5": md5})
                if md5 == expected_etag:
                    return {
                        "key": row["key"],
                        "size": row["size"],
                        "etag": expected_etag,
                        "prior_version_id": row["prior_version_id"],
                        "source_kind": row["source_kind"],
                        "local_status": "md5_verified",
                        "verified_local_path": path,
                        "local_checks_json": json.dumps(checks, separators=(",", ":")),
                        "error": "",
                    }
        except Exception as exc:
            errors.append("%s: %s" % (path, exc))
    if multipart and checks:
        status = "samples_ready"
    elif checks:
        status = "md5_mismatch"
    else:
        status = "local_read_failed"
    return {
        "key": row["key"],
        "size": row["size"],
        "etag": expected_etag,
        "prior_version_id": row["prior_version_id"],
        "source_kind": row["source_kind"],
        "local_status": status,
        "verified_local_path": "",
        "local_checks_json": json.dumps(checks, separators=(",", ":")),
        "error": " | ".join(errors),
    }


rows = list(csv.DictReader(sys.stdin))
writer = csv.DictWriter(sys.stdout, fieldnames=FIELDS, lineterminator="\n")
writer.writeheader()
completed = 0
with ThreadPoolExecutor(max_workers=6) as executor:
    for result in executor.map(check, rows):
        writer.writerow(result)
        completed += 1
        if completed == 1 or completed % 100 == 0 or completed == len(rows):
            print(
                "local-content-check %d/%d status=%s"
                % (completed, len(rows), result["local_status"]),
                file=sys.stderr,
                flush=True,
            )
        if completed % 100 == 0:
            sys.stdout.flush()
sys.stdout.flush()
"""


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", type=Path, required=True)
    parser.add_argument("--path-comparison", type=Path, required=True)
    parser.add_argument("--alternate-comparison", type=Path, required=True)
    parser.add_argument("--s3-comparison", type=Path, required=True)
    parser.add_argument("--remote-report", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--host", required=True)
    parser.add_argument("--identity", type=Path, required=True)
    parser.add_argument("--bucket", required=True)
    parser.add_argument("--endpoint-url", required=True)
    parser.add_argument("--workers", type=int, default=24)
    return parser.parse_args()


def sample_ranges(size: int) -> list[tuple[int, int]]:
    """Return deterministic beginning, middle, and ending ranges."""

    if size <= SAMPLE_BYTES:
        return [(0, max(0, size - 1))]
    starts = {0, max(0, (size - SAMPLE_BYTES) // 2), max(0, size - SAMPLE_BYTES)}
    return [(start, min(size - 1, start + SAMPLE_BYTES - 1)) for start in sorted(starts)]


def read_source_hashes(
    client: Any, bucket: str, row: dict[str, str]
) -> list[dict[str, object]]:
    """Hash the same immutable source-version samples used on the Studio."""

    size = int(row["size"])
    samples: list[dict[str, object]] = []
    for start, end in sample_ranges(size):
        response = client.get_object(
            Bucket=bucket,
            Key=row["key"],
            VersionId=row["prior_version_id"],
            Range=f"bytes={start}-{end}",
        )
        body = response["Body"]
        try:
            content = body.read()
        finally:
            body.close()
        if len(content) != end - start + 1:
            raise RuntimeError(f"short S3 sample read at {start}-{end}")
        samples.append(
            {
                "start": start,
                "end": end,
                "sha256": hashlib.sha256(content).hexdigest(),
            }
        )
    return samples


def absolute_alternate_paths(row: dict[str, str]) -> list[str]:
    """Expand alternate report matches into absolute Studio paths."""

    paths: list[str] = []
    for match in json.loads(row["alternate_matches_json"]):
        root = ROOTS.get(str(match["root"]))
        if root is None:
            continue
        path = os.path.join(root, str(match["relative_path"]))
        if path not in paths:
            paths.append(path)
    return paths


def load_by_key(path: Path) -> dict[str, dict[str, str]]:
    """Load a CSV report keyed by object key."""

    with path.open(newline="", encoding="utf-8") as source:
        return {row["key"]: row for row in csv.DictReader(source)}


def build_remote_input(args: argparse.Namespace) -> tuple[Path, int]:
    """Select local-only evidence candidates and write the remote verification input."""

    path_rows = load_by_key(args.path_comparison)
    alternate_rows = load_by_key(args.alternate_comparison)
    s3_rows = load_by_key(args.s3_comparison)
    input_path = args.remote_report.with_suffix(".input.csv")
    fields = [
        "key",
        "size",
        "etag",
        "prior_version_id",
        "source_kind",
        "local_paths_json",
    ]
    count = 0
    temporary = input_path.with_suffix(input_path.suffix + ".tmp")
    with (
        args.candidates.open(newline="", encoding="utf-8") as source,
        temporary.open("w", newline="", encoding="utf-8") as destination,
    ):
        writer = csv.DictWriter(destination, fieldnames=fields)
        writer.writeheader()
        for row in csv.DictReader(source):
            key = row["key"]
            if s3_rows[key]["classification"] == "exact_live_fingerprint_elsewhere":
                continue
            path_status = path_rows[key]["classification"]
            if path_status == "external_sorted_exact_size_only":
                relative = key[len("IHV_UPLOAD/_sorted_data/") :]
                paths = [os.path.join("/Volumes/ihv-studio-ext/IHV/SORTED", relative)]
                source_kind = "direct_sorted_mapping"
            else:
                alternate = alternate_rows.get(key)
                if not alternate or alternate["classification"] != "basename_and_size_match":
                    continue
                paths = absolute_alternate_paths(alternate)
                source_kind = "alternate_basename_and_size"
            if not paths:
                continue
            writer.writerow(
                {
                    "key": key,
                    "size": row["size"],
                    "etag": row["etag"],
                    "prior_version_id": row["prior_version_id"],
                    "source_kind": source_kind,
                    "local_paths_json": json.dumps(paths, separators=(",", ":")),
                }
            )
            count += 1
    temporary.replace(input_path)
    return input_path, count


def run_remote_checks(args: argparse.Namespace, input_path: Path) -> None:
    """Hash or sample candidate files on the live Studio."""

    temporary = args.remote_report.with_suffix(args.remote_report.suffix + ".tmp")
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
    with input_path.open("rb") as source, temporary.open("wb") as destination:
        completed = subprocess.run(
            command,
            stdin=source,
            stdout=destination,
            stderr=None,
            check=False,
        )
    if completed.returncode != 0:
        temporary.unlink(missing_ok=True)
        raise RuntimeError(f"remote content checks exited {completed.returncode}")
    temporary.replace(args.remote_report)


def write_csv(path: Path, fields: list[str], rows: list[dict[str, object]]) -> None:
    """Atomically write a CSV report."""

    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", newline="", encoding="utf-8") as destination:
        writer = csv.DictWriter(destination, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def main() -> int:
    """Verify local candidate content and compare multipart byte samples to S3."""

    args = parse_args()
    input_path, selected_count = build_remote_input(args)
    print(f"selected_local_only_candidates={selected_count}", flush=True)
    run_remote_checks(args, input_path)

    with args.remote_report.open(newline="", encoding="utf-8") as source:
        remote_rows = list(csv.DictReader(source))
    session = get_session()
    client = session.create_client(
        "s3",
        endpoint_url=args.endpoint_url,
        region_name=os.environ.get("AWS_REGION", "us-east-1"),
        config=Config(
            retries={"max_attempts": 8, "mode": "standard"},
            max_pool_connections=max(10, args.workers),
        ),
    )

    results: list[dict[str, object] | None] = [None] * len(remote_rows)

    def verify(index: int, row: dict[str, str]) -> tuple[int, dict[str, object]]:
        result: dict[str, object] = {
            "key": row["key"],
            "size": int(row["size"]),
            "etag": row["etag"],
            "prior_version_id": row["prior_version_id"],
            "source_kind": row["source_kind"],
            "local_status": row["local_status"],
            "verified_local_path": row["verified_local_path"],
            "verification": "",
            "status": "failed",
            "error": row["error"],
        }
        try:
            if row["local_status"] == "md5_verified":
                result["status"] = "verified"
                result["verification"] = "full local MD5 matched immutable S3 source ETag"
                return index, result
            if row["local_status"] != "samples_ready":
                raise RuntimeError(row["error"] or f"local status was {row['local_status']}")
            source_hashes = read_source_hashes(client, args.bucket, row)
            checks = json.loads(row["local_checks_json"])
            for check in checks:
                if check.get("samples") == source_hashes:
                    result["status"] = "verified"
                    result["verified_local_path"] = str(check["path"])
                    result["verification"] = (
                        "three stable local byte ranges matched immutable S3 source version"
                    )
                    result["sample_ranges_json"] = json.dumps(
                        source_hashes, separators=(",", ":")
                    )
                    return index, result
            raise RuntimeError("no stable local candidate matched all three S3 byte samples")
        except Exception as exc:  # noqa: BLE001 - isolate every candidate result
            result["error"] = str(exc)
            return index, result

    completed_count = 0
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as executor:
        futures = [
            executor.submit(verify, index, row) for index, row in enumerate(remote_rows)
        ]
        for future in as_completed(futures):
            index, result = future.result()
            results[index] = result
            completed_count += 1
            if (
                completed_count == 1
                or completed_count % 100 == 0
                or completed_count == len(remote_rows)
                or result["status"] == "failed"
            ):
                print(
                    f"s3-content-compare {completed_count}/{len(remote_rows)} "
                    f"status={result['status']}",
                    flush=True,
                )

    final_rows = [result for result in results if result is not None]
    fields = [
        "key",
        "size",
        "etag",
        "prior_version_id",
        "source_kind",
        "local_status",
        "verified_local_path",
        "verification",
        "status",
        "error",
        "sample_ranges_json",
    ]
    for row in final_rows:
        row.setdefault("sample_ranges_json", "")
    write_csv(args.report, fields, final_rows)
    counts = Counter(str(row["status"]) for row in final_rows)
    sizes: Counter[str] = Counter()
    for row in final_rows:
        sizes[str(row["status"])] += int(str(row["size"]))
    summary = {
        "generated_at": datetime.now(UTC).isoformat(),
        "selected_candidate_count": selected_count,
        "result_count": len(final_rows),
        "status_counts": dict(sorted(counts.items())),
        "status_bytes": dict(sorted(sizes.items())),
        "remote_report": str(args.remote_report),
        "comparison_report": str(args.report),
    }
    temporary = args.summary.with_suffix(args.summary.suffix + ".tmp")
    temporary.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    temporary.replace(args.summary)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 1 if counts.get("failed") else 0


if __name__ == "__main__":
    sys.exit(main())
