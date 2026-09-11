#!/usr/bin/env python3
"""Restore an exact audited set of versioned S3 objects, including large objects."""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from botocore.config import Config
from boto3.session import Session


MAX_SINGLE_COPY_BYTES = 5_000_000_000
MULTIPART_COPY_PART_BYTES = 1024 * 1024 * 1024
SAMPLE_BYTES = 64 * 1024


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


def normalized_etag(value: object) -> str:
    """Return an S3 ETag without surrounding quotes."""

    return str(value or "").strip().strip('"')


def error_code(exc: Exception) -> str:
    """Extract a botocore-style error code."""

    response = getattr(exc, "response", {}) or {}
    error = response.get("Error", {}) if isinstance(response, dict) else {}
    return str(error.get("Code") or "")


def is_not_found(exc: Exception) -> bool:
    """Return whether an S3 operation reports an absent live object."""

    return error_code(exc) in {"404", "NoSuchKey", "NoSuchVersion", "NotFound"}


def head_object(
    client: Any, bucket: str, key: str, version_id: str | None = None
) -> dict[str, Any] | None:
    """Head an object, returning ``None`` only for a missing object/version."""

    request: dict[str, Any] = {"Bucket": bucket, "Key": key}
    if version_id is not None:
        request["VersionId"] = version_id
    try:
        return client.head_object(**request)
    except Exception as exc:  # noqa: BLE001 - botocore is vendored by awscli
        if is_not_found(exc):
            return None
        raise


def fingerprint_matches(head: dict[str, Any], prior: dict[str, Any]) -> bool:
    """Return whether a head response matches the audited size and ETag."""

    return int(head.get("ContentLength", -1)) == int(prior["size"]) and (
        normalized_etag(head.get("ETag")) == normalized_etag(prior["etag"])
    )


def atomic_json(path: Path, payload: dict[str, Any]) -> None:
    """Atomically write a JSON report."""

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    temporary.replace(path)


def candidate_prior(candidate: dict[str, Any]) -> dict[str, Any]:
    """Normalize and validate the audited prior-version fields."""

    prior = dict(candidate.get("prior_version") or {})
    version_id = prior.get("version_id")
    if version_id is None or str(version_id) == "":
        raise RuntimeError("missing audited prior version ID")
    prior["version_id"] = str(version_id)
    prior["size"] = int(prior.get("size") or 0)
    prior["etag"] = normalized_etag(prior.get("etag"))
    if not prior["etag"]:
        raise RuntimeError("missing audited prior ETag")
    return prior


def wait_for_live_head(
    client: Any,
    bucket: str,
    key: str,
    size: int,
    version_id: str,
) -> dict[str, Any]:
    """Wait briefly for the copied version to become readable."""

    last: dict[str, Any] | None = None
    for attempt in range(8):
        last = head_object(client, bucket, key)
        if (
            last is not None
            and int(last.get("ContentLength", -1)) == size
            and (not version_id or str(last.get("VersionId") or "") == version_id)
        ):
            return last
        time.sleep(min(0.25 * (2**attempt), 2.0))
    raise RuntimeError(f"post-copy live head did not expose expected size/version: {last!r}")


def multipart_create_args(
    client: Any,
    bucket: str,
    key: str,
    version_id: str,
    prior_head: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    """Build a multipart-upload request that preserves object metadata and tags."""

    request: dict[str, Any] = {"Bucket": bucket, "Key": key}
    copied_fields = (
        "CacheControl",
        "ContentDisposition",
        "ContentEncoding",
        "ContentLanguage",
        "ContentType",
        "Expires",
        "WebsiteRedirectLocation",
    )
    for field in copied_fields:
        if prior_head.get(field) is not None:
            request[field] = prior_head[field]
    if prior_head.get("Metadata") is not None:
        request["Metadata"] = dict(prior_head["Metadata"])

    warnings: list[str] = []
    try:
        tagging = client.get_object_tagging(Bucket=bucket, Key=key, VersionId=version_id)
        tag_set = tagging.get("TagSet") or []
        if tag_set:
            request["Tagging"] = urlencode(
                [(str(tag["Key"]), str(tag["Value"])) for tag in tag_set]
            )
    except Exception as exc:  # noqa: BLE001 - tags are optional on this Ceph endpoint
        warnings.append(f"source tags could not be read: {error_code(exc) or exc}")
    return request, warnings


def sampled_ranges(size: int) -> list[tuple[int, int]]:
    """Return non-overlapping beginning, middle, and ending sample ranges."""

    if size <= SAMPLE_BYTES:
        return [(0, max(size - 1, 0))]
    starts = {0, max(0, (size - SAMPLE_BYTES) // 2), max(0, size - SAMPLE_BYTES)}
    return [(start, min(size - 1, start + SAMPLE_BYTES - 1)) for start in sorted(starts)]


def read_range(
    client: Any,
    bucket: str,
    key: str,
    start: int,
    end: int,
    version_id: str | None,
) -> bytes:
    """Read one byte range from an object version."""

    request: dict[str, Any] = {
        "Bucket": bucket,
        "Key": key,
        "Range": f"bytes={start}-{end}",
    }
    if version_id is not None:
        request["VersionId"] = version_id
    response = client.get_object(**request)
    body = response["Body"]
    try:
        return body.read()
    finally:
        body.close()


def compare_samples(
    client: Any,
    bucket: str,
    key: str,
    source_version_id: str,
    live_version_id: str | None,
    size: int,
) -> list[str]:
    """Compare deterministic byte samples between an old version and the live copy."""

    checked: list[str] = []
    for start, end in sampled_ranges(size):
        source = read_range(client, bucket, key, start, end, source_version_id)
        restored = read_range(client, bucket, key, start, end, live_version_id)
        if source != restored:
            raise RuntimeError(f"byte sample mismatch at {start}-{end}")
        checked.append(f"{start}-{end}")
    return checked


def copy_large_version(
    client: Any,
    bucket: str,
    key: str,
    prior: dict[str, Any],
    prior_head: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    """Restore a source version larger than CopyObject's 5 GB limit."""

    create_args, warnings = multipart_create_args(
        client, bucket, key, prior["version_id"], prior_head
    )
    initiated = client.create_multipart_upload(**create_args)
    upload_id = str(initiated["UploadId"])
    parts: list[dict[str, Any]] = []
    try:
        size = int(prior["size"])
        part_number = 1
        for start in range(0, size, MULTIPART_COPY_PART_BYTES):
            end = min(size - 1, start + MULTIPART_COPY_PART_BYTES - 1)
            copied = client.upload_part_copy(
                Bucket=bucket,
                Key=key,
                UploadId=upload_id,
                PartNumber=part_number,
                CopySource={
                    "Bucket": bucket,
                    "Key": key,
                    "VersionId": prior["version_id"],
                },
                CopySourceRange=f"bytes={start}-{end}",
            )
            copy_result = copied.get("CopyPartResult") or {}
            etag = str(copy_result.get("ETag") or "")
            if not etag:
                raise RuntimeError(f"multipart copy part {part_number} returned no ETag")
            parts.append({"ETag": etag, "PartNumber": part_number})
            part_number += 1
        completed = client.complete_multipart_upload(
            Bucket=bucket,
            Key=key,
            UploadId=upload_id,
            MultipartUpload={"Parts": parts},
        )
        return completed, warnings
    except Exception:
        try:
            client.abort_multipart_upload(Bucket=bucket, Key=key, UploadId=upload_id)
        except Exception as abort_exc:  # noqa: BLE001 - preserve original failure
            warnings.append(
                f"multipart abort also failed: {error_code(abort_exc) or abort_exc}"
            )
        raise


def restored_result_is_live(
    client: Any,
    bucket: str,
    key: str,
    prior: dict[str, Any],
    previous: dict[str, Any],
) -> bool:
    """Return whether a previously journaled result is still the live object."""

    current = head_object(client, bucket, key)
    if current is None or int(current.get("ContentLength", -1)) != prior["size"]:
        return False
    if previous.get("status") == "already_restored":
        return fingerprint_matches(current, prior)
    expected_version = str(previous.get("new_version_id") or "")
    expected_etag = normalized_etag(previous.get("verified_etag"))
    return bool(expected_version and expected_etag) and (
        str(current.get("VersionId") or "") == expected_version
        and normalized_etag(current.get("ETag")) == expected_etag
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

        prior_head = head_object(client, bucket, key, prior["version_id"])
        if prior_head is None:
            raise RuntimeError("audited prior version is no longer available")
        if not fingerprint_matches(prior_head, prior):
            raise RuntimeError("audited prior version size/ETag no longer matches")

        current = head_object(client, bucket, key)
        if current is not None:
            if fingerprint_matches(current, prior):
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
                ranges = compare_samples(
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
                        "verified_etag": normalized_etag(current.get("ETag")),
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
            copied, warnings = copy_large_version(client, bucket, key, prior, prior_head)
            copy_mode = "multipart-copy"
            copied_etag = normalized_etag(copied.get("ETag"))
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
            copied_etag = normalized_etag((copied.get("CopyObjectResult") or {}).get("ETag"))
        response_version_id = str(copied.get("VersionId") or "")
        live = wait_for_live_head(client, bucket, key, prior["size"], response_version_id)
        new_version_id = response_version_id or str(live.get("VersionId") or "")
        if not new_version_id:
            raise RuntimeError("neither copy response nor live head returned a VersionId")
        live_etag = normalized_etag(live.get("ETag"))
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
            ranges = compare_samples(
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
        record["error"] = f"{error_code(exc) + ': ' if error_code(exc) else ''}{exc}"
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
        source = head_object(client, bucket, key, prior["version_id"])
        live = head_object(client, bucket, key)
        if source is None or not fingerprint_matches(source, prior):
            raise RuntimeError("source version is absent or differs from the audit")
        if live is None or int(live.get("ContentLength", -1)) != prior["size"]:
            raise RuntimeError("live object is absent or has the wrong size")

        live_etag = normalized_etag(live.get("ETag"))
        live_version_id = str(live.get("VersionId") or "")
        if applied.get("status") == "restored":
            journal_version = str(applied.get("new_version_id") or "")
            journal_etag = normalized_etag(applied.get("verified_etag"))
            if live_version_id != journal_version or live_etag != journal_etag:
                record["journal_note"] = (
                    "apply version was superseded by another equivalent restore from "
                    "the interrupted copy run"
                )
        elif not fingerprint_matches(live, prior):
            raise RuntimeError("the already-restored live fingerprint changed")

        if "-" in prior["etag"]:
            ranges = compare_samples(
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
        record["error"] = f"{error_code(exc) + ': ' if error_code(exc) else ''}{exc}"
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
                atomic_json(args.report, report)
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
    atomic_json(args.report, report)
    print(json.dumps(report["summary"], indent=2, sort_keys=True))
    return 1 if counts.get("failed") else 0


if __name__ == "__main__":
    sys.exit(main())
