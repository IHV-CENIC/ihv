#!/usr/bin/env python3
"""Restore audited S3 versions as new live versions without removing delete markers."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

MAX_SINGLE_COPY_BYTES = 5_000_000_000


def parse_args() -> argparse.Namespace:
    """Parse the recovery CLI arguments."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--aws", default=os.environ.get("AWS_CLI", "aws"))
    parser.add_argument("--apply", action="store_true")
    return parser.parse_args()


def run_aws(command: list[str]) -> subprocess.CompletedProcess[str]:
    """Run one captured AWS CLI command."""

    return subprocess.run(command, check=False, capture_output=True, text=True)


def aws_json(command: list[str]) -> dict[str, Any]:
    """Run a successful AWS CLI command and decode its object response."""

    result = run_aws(command)
    if result.returncode != 0:
        message = result.stderr.strip() or result.stdout.strip() or "unknown AWS CLI failure"
        raise RuntimeError(message)
    payload = json.loads(result.stdout or "{}")
    if not isinstance(payload, dict):
        raise RuntimeError("AWS CLI response was not an object")
    return payload


def normalized_etag(value: object) -> str:
    """Normalize an S3 ETag."""

    return str(value or "").strip().strip('"')


def object_head(
    base: list[str], bucket: str, key: str, version_id: str | None = None
) -> tuple[dict[str, Any] | None, str]:
    """Return object metadata or the failed command's diagnostic."""

    command = [*base, "s3api", "head-object", "--bucket", bucket, "--key", key]
    if version_id:
        command.append(f"--version-id={version_id}")
    result = run_aws(command)
    if result.returncode != 0:
        return None, result.stderr.strip() or result.stdout.strip()
    payload = json.loads(result.stdout or "{}")
    if not isinstance(payload, dict):
        raise RuntimeError(f"Unexpected head-object response for {key}")
    return payload, ""


def fingerprint_matches(head: dict[str, Any], prior: dict[str, Any]) -> bool:
    """Return whether live metadata matches the audited prior version."""

    return int(head.get("ContentLength") or -1) == int(prior.get("size") or -2) and (
        normalized_etag(head.get("ETag")) == normalized_etag(prior.get("etag"))
    )


def content_length_matches(head: dict[str, Any], prior: dict[str, Any]) -> bool:
    """Return whether object length matches the audited prior version."""

    return int(head.get("ContentLength") or -1) == int(prior.get("size") or -2)


def write_report(path: Path, payload: dict[str, Any]) -> None:
    """Atomically persist resumable recovery results."""

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def main() -> int:
    """Preflight or apply every recovery candidate in an audit manifest."""

    args = parse_args()
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    bucket = str(manifest["bucket"])
    endpoint_url = str(manifest["endpoint_url"])
    base = [args.aws, "--endpoint-url", endpoint_url]
    candidates = manifest.get("recovery_candidates") or []
    report: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "manifest": str(args.manifest),
        "apply": args.apply,
        "results": [],
    }

    for index, candidate in enumerate(candidates, start=1):
        key = str(candidate["key"])
        prior = candidate.get("prior_version") or {}
        prior_version_id = str(prior.get("version_id") or "")
        size = int(prior.get("size") or 0)
        result_record: dict[str, Any] = {
            "key": key,
            "prior_version_id": prior_version_id,
            "size": size,
        }
        try:
            if not prior_version_id:
                raise RuntimeError("missing audited prior version ID")
            prior_head, prior_error = object_head(base, bucket, key, prior_version_id)
            if prior_head is None:
                raise RuntimeError(f"prior version unavailable: {prior_error}")
            if not fingerprint_matches(prior_head, prior):
                raise RuntimeError("prior version size/ETag no longer matches the audit")

            current_head, _ = object_head(base, bucket, key)
            if current_head is not None:
                if fingerprint_matches(current_head, prior):
                    result_record["status"] = "already_restored"
                    report["results"].append(result_record)
                    continue
                raise RuntimeError("a differing live object now occupies the recovery key")

            if size > MAX_SINGLE_COPY_BYTES:
                raise RuntimeError(
                    f"object is {size} bytes; single-request server-side restore limit is "
                    f"{MAX_SINGLE_COPY_BYTES}"
                )
            if not args.apply:
                result_record["status"] = "ready"
                report["results"].append(result_record)
                continue

            copy_source = f"{bucket}/{key}?versionId={prior_version_id}"
            copied = aws_json(
                [
                    *base,
                    "s3api",
                    "copy-object",
                    "--bucket",
                    bucket,
                    "--key",
                    key,
                    "--copy-source",
                    copy_source,
                ]
            )
            restored_head, restored_error = object_head(base, bucket, key)
            if restored_head is None or not content_length_matches(restored_head, prior):
                raise RuntimeError(f"post-restore verification failed: {restored_error}")
            prior_etag = normalized_etag(prior.get("etag"))
            restored_etag = normalized_etag(restored_head.get("ETag"))
            copied_etag = normalized_etag((copied.get("CopyObjectResult") or {}).get("ETag"))
            multipart_source = "-" in prior_etag
            if multipart_source:
                if not copied_etag or restored_etag != copied_etag:
                    raise RuntimeError(
                        "multipart post-restore ETag did not match the atomic copy response"
                    )
                verification = "copy_response_etag_and_exact_size"
            else:
                if restored_etag != prior_etag:
                    raise RuntimeError("post-restore ETag did not match the prior version")
                verification = "prior_etag_and_exact_size"
            result_record.update(
                {
                    "status": "restored",
                    "new_version_id": str(copied.get("VersionId") or ""),
                    "verified_etag": restored_etag,
                    "verification": verification,
                }
            )
        except Exception as exc:  # noqa: BLE001 - record each independent recovery failure
            result_record["status"] = "failed"
            result_record["error"] = str(exc)
        report["results"].append(result_record)
        write_report(args.report, report)
        print(
            f"[{index}/{len(candidates)}] {result_record['status']}: {key}",
            file=sys.stderr,
            flush=True,
        )

    counts: dict[str, int] = {}
    for item in report["results"]:
        status = str(item["status"])
        counts[status] = counts.get(status, 0) + 1
    report["summary"] = {
        "candidate_count": len(candidates),
        "status_counts": dict(sorted(counts.items())),
        "bytes": sum(int(item.get("size") or 0) for item in report["results"]),
    }
    write_report(args.report, report)
    print(json.dumps(report["summary"], indent=2, sort_keys=True))
    return 1 if counts.get("failed") else 0


if __name__ == "__main__":
    raise SystemExit(main())
