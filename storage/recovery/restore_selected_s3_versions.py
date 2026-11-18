#!/usr/bin/env python3
"""Restore an exact audited set of versioned S3 objects, including large objects."""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from botocore.config import Config
from boto3.session import Session


sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from storage.recovery.report_files import write_recovery_report  # noqa: E402
from storage.s3.s3_object_metadata import normalize_s3_etag  # noqa: E402
from storage.recovery import s3_version_copy as version_copy  # noqa: E402


MAX_SINGLE_COPY_BYTES = 5_000_000_000


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--verify-apply-report", type=Path)
    parser.add_argument("--workers", type=int, default=8)
    return parser.parse_args()


def now() -> str:
    """Return the current UTC timestamp."""

    return datetime.now(UTC).isoformat()


def candidate_prior(candidate: dict[str, Any]) -> dict[str, Any]:
    """Normalize and validate the audited prior-version fields."""

    prior = dict(candidate.get("prior_version") or {})
    version_id = prior.get("version_id")
    if version_id is None or str(version_id) == "":
        raise RuntimeError("missing audited prior version ID")
    prior["version_id"] = str(version_id)
    prior["size"] = int(prior.get("size") or 0)
    prior["etag"] = normalize_s3_etag(prior.get("etag"))
    if not prior["etag"]:
        raise RuntimeError("missing audited prior ETag")
    return prior


def restored_result_is_live(
    client: Any,
    bucket: str,
    key: str,
    prior: dict[str, Any],
    previous: dict[str, Any],
) -> bool:
    """Return whether a previously journaled result is still the live object."""

    current = version_copy.head_object(client, bucket, key)
    if current is None or int(current.get("ContentLength", -1)) != prior["size"]:
        return False
    if previous.get("status") == "already_restored":
        return version_copy.fingerprint_matches(current, prior)
    expected_version = str(previous.get("new_version_id") or "")
    expected_etag = normalize_s3_etag(previous.get("verified_etag"))
    return bool(expected_version and expected_etag) and (
        str(current.get("VersionId") or "") == expected_version
        and normalize_s3_etag(current.get("ETag")) == expected_etag
    )


def process_restore(
    client: Any,
    bucket: str,
    candidate: dict[str, Any],
    apply: bool,
    previous: dict[str, Any] | None,
) -> dict[str, Any]:
    """Preflight or restore one audited version."""

    key = str(candidate["key"])
    record: dict[str, Any] = {"key": key}
    try:
        prior = candidate_prior(candidate)
        record.update(
            {
                "prior_version_id": prior["version_id"],
                "size": prior["size"],
                "prior_etag": prior["etag"],
            }
        )
        if (
            apply
            and previous
            and restored_result_is_live(client, bucket, key, prior, previous)
        ):
            resumed = dict(previous)
            resumed["resumed_and_reverified_at"] = now()
            return resumed

        prior_head = version_copy.head_object(client, bucket, key, prior["version_id"])
        if prior_head is None:
            raise RuntimeError("audited prior version is no longer available")
        if not version_copy.fingerprint_matches(prior_head, prior):
            raise RuntimeError("audited prior version size/ETag no longer matches")

        current = version_copy.head_object(client, bucket, key)
        if current is not None:
            if version_copy.fingerprint_matches(current, prior):
                record["status"] = "already_restored"
                record["live_version_id"] = str(current.get("VersionId") or "")
                return record
            if (
                apply
                and int(current.get("ContentLength", -1)) == prior["size"]
                and "-" in prior["etag"]
            ):
                live_version_id = str(current.get("VersionId") or "")
                if not live_version_id:
                    raise RuntimeError("a same-size live multipart object has no VersionId")
                ranges = version_copy.compare_samples(
                    client,
                    bucket,
                    key,
                    prior["version_id"],
                    live_version_id,
                    prior["size"],
                )
                record.update(
                    {
                        "status": "restored",
                        "copy_mode": "reconciled-copy",
                        "new_version_id": live_version_id,
                        "verified_etag": normalize_s3_etag(current.get("ETag")),
                        "verification": (
                            "reconciled after interrupted run using source/live byte "
                            "samples, exact size, ETag, and VersionId"
                        ),
                        "verified_sample_ranges": ranges,
                    }
                )
                return record
            raise RuntimeError("a differing live object occupies the restore key")
        if not apply:
            record["status"] = "ready"
            record["copy_mode"] = (
                "multipart-copy" if prior["size"] > MAX_SINGLE_COPY_BYTES else "copy-object"
            )
            return record

        warnings: list[str] = []
        if prior["size"] > MAX_SINGLE_COPY_BYTES:
            copied, warnings = version_copy.copy_large_version(
                client, bucket, key, prior, prior_head
            )
            copy_mode = "multipart-copy"
            copied_etag = normalize_s3_etag(copied.get("ETag"))
        else:
            copied = client.copy_object(
                Bucket=bucket,
                Key=key,
                CopySource={
                    "Bucket": bucket,
                    "Key": key,
                    "VersionId": prior["version_id"],
                },
            )
            copy_mode = "copy-object"
            copied_etag = normalize_s3_etag((copied.get("CopyObjectResult") or {}).get("ETag"))
        response_version_id = str(copied.get("VersionId") or "")
        live = version_copy.wait_for_live_head(
            client, bucket, key, prior["size"], response_version_id
        )
        new_version_id = response_version_id or str(live.get("VersionId") or "")
        if not new_version_id:
            raise RuntimeError("neither copy response nor live head returned a VersionId")
        live_etag = normalize_s3_etag(live.get("ETag"))
        if not copied_etag or live_etag != copied_etag:
            raise RuntimeError("live ETag does not match the completed copy response")
        if "-" not in prior["etag"] and live_etag != prior["etag"]:
            raise RuntimeError("single-part source and restored ETags differ")

        record.update(
            {
                "status": "restored",
                "copy_mode": copy_mode,
                "new_version_id": new_version_id,
                "verified_etag": live_etag,
                "verification": "copy-response ETag, destination VersionId, and exact size",
            }
        )
        if copy_mode == "multipart-copy":
            ranges = version_copy.compare_samples(
                client,
                bucket,
                key,
                prior["version_id"],
                new_version_id,
                prior["size"],
            )
            record["verified_sample_ranges"] = ranges
        if warnings:
            record["warnings"] = warnings
    except Exception as exc:  # noqa: BLE001 - isolate and report each recovery failure
        record["status"] = "failed"
        record["error"] = (
            f"{version_copy.error_code(exc) + ': ' if version_copy.error_code(exc) else ''}"
            f"{exc}"
        )
    return record


def process_verify(
    client: Any,
    bucket: str,
    candidate: dict[str, Any],
    applied: dict[str, Any] | None,
) -> dict[str, Any]:
    """Independently verify one live restore against its source version and journal."""

    key = str(candidate["key"])
    record: dict[str, Any] = {"key": key}
    try:
        if not applied or applied.get("status") not in {"restored", "already_restored"}:
            raise RuntimeError("apply report has no successful restoration record")
        prior = candidate_prior(candidate)
        source = version_copy.head_object(client, bucket, key, prior["version_id"])
        live = version_copy.head_object(client, bucket, key)
        if source is None or not version_copy.fingerprint_matches(source, prior):
            raise RuntimeError("source version is absent or differs from the audit")
        if live is None or int(live.get("ContentLength", -1)) != prior["size"]:
            raise RuntimeError("live object is absent or has the wrong size")

        live_etag = normalize_s3_etag(live.get("ETag"))
        live_version_id = str(live.get("VersionId") or "")
        if applied.get("status") == "restored":
            journal_version = str(applied.get("new_version_id") or "")
            journal_etag = normalize_s3_etag(applied.get("verified_etag"))
            if live_version_id != journal_version or live_etag != journal_etag:
                record["journal_note"] = (
                    "apply version was superseded by another equivalent restore from "
                    "the interrupted copy run"
                )
        elif not version_copy.fingerprint_matches(live, prior):
            raise RuntimeError("the already-restored live fingerprint changed")

        if "-" in prior["etag"]:
            ranges = version_copy.compare_samples(
                client,
                bucket,
                key,
                prior["version_id"],
                live_version_id,
                prior["size"],
            )
            verification = "source/live byte samples, exact size, ETag, and VersionId"
            record["verified_sample_ranges"] = ranges
        else:
            if live_etag != prior["etag"]:
                raise RuntimeError("live ETag differs from the source content MD5")
            verification = "source/live content MD5, exact size, and VersionId"
        record.update(
            {
                "status": "verified",
                "size": prior["size"],
                "live_version_id": live_version_id,
                "live_etag": live_etag,
                "verification": verification,
            }
        )
    except Exception as exc:  # noqa: BLE001 - isolate and report each verification failure
        record["status"] = "failed"
        record["error"] = (
            f"{version_copy.error_code(exc) + ': ' if version_copy.error_code(exc) else ''}"
            f"{exc}"
        )
    return record


def load_previous(path: Path, *, successful_only: bool = False) -> dict[str, dict[str, Any]]:
    """Load prior keyed results from an existing report."""

    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    results = payload.get("results") or []
    if successful_only:
        results = [
            item for item in results if item.get("status") in {"restored", "already_restored"}
        ]
    return {str(item["key"]): item for item in results}


def main() -> int:
    """Run preflight, apply, or independent verification."""

    args = parse_args()
    if args.apply and args.verify_apply_report:
        raise SystemExit("choose either --apply or --verify-apply-report")
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    bucket = str(manifest["bucket"])
    endpoint_url = str(manifest["endpoint_url"])
    candidates = list(manifest.get("recovery_candidates") or [])
    if not candidates:
        raise SystemExit("manifest contains no recovery candidates")
    workers = max(1, args.workers)

    session = Session()
    client = session.client(
        "s3",
        endpoint_url=endpoint_url,
        region_name=os.environ.get("AWS_REGION", "us-east-1"),
        config=Config(
            retries={"max_attempts": 8, "mode": "standard"},
            max_pool_connections=max(10, workers),
        ),
    )
    versioning = client.get_bucket_versioning(Bucket=bucket)
    if versioning.get("Status") != "Enabled":
        raise SystemExit(f"bucket versioning is not enabled: {versioning!r}")

    mode = "verify" if args.verify_apply_report else ("apply" if args.apply else "preflight")
    previous = load_previous(args.report) if args.apply else {}
    applied_by_key: dict[str, dict[str, Any]] = {}
    if args.verify_apply_report:
        applied_by_key = load_previous(args.verify_apply_report, successful_only=True)
    report: dict[str, Any] = {
        "generated_at": now(),
        "manifest": str(args.manifest),
        "mode": mode,
        "bucket_versioning": versioning,
        "results": [],
    }
    slots: list[dict[str, Any] | None] = [None] * len(candidates)
    lock = threading.Lock()

    def work(index: int, candidate: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        key = str(candidate["key"])
        if mode == "verify":
            result = process_verify(client, bucket, candidate, applied_by_key.get(key))
        else:
            result = process_restore(client, bucket, candidate, args.apply, previous.get(key))
        return index, result

    completed_count = 0
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = [
            executor.submit(work, index, candidate)
            for index, candidate in enumerate(candidates)
        ]
        for future in as_completed(futures):
            index, result = future.result()
            slots[index] = result
            completed_count += 1
            with lock:
                report["results"] = [item for item in slots if item is not None]
                write_recovery_report(args.report, report)
            if (
                completed_count == 1
                or completed_count % 25 == 0
                or completed_count == len(candidates)
                or result.get("status") == "failed"
            ):
                print(
                    f"[{completed_count}/{len(candidates)}] {result.get('status')}: "
                    f"{result.get('key')}",
                    file=sys.stderr,
                    flush=True,
                )

    results = [item for item in slots if item is not None]
    counts: dict[str, int] = {}
    for item in results:
        status = str(item.get("status") or "unknown")
        counts[status] = counts.get(status, 0) + 1
    report["results"] = results
    report["completed_at"] = now()
    report["summary"] = {
        "candidate_count": len(candidates),
        "bytes": sum(int(item.get("size") or 0) for item in results),
        "status_counts": dict(sorted(counts.items())),
    }
    write_recovery_report(args.report, report)
    print(json.dumps(report["summary"], indent=2, sort_keys=True))
    return 1 if counts.get("failed") else 0


if __name__ == "__main__":
    sys.exit(main())
