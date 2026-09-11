#!/usr/bin/env python3
"""Independently verify every restored key against its recovery manifest."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    """Parse verification inputs."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--apply-report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--aws", default=os.environ.get("AWS_CLI", "aws"))
    return parser.parse_args()


def load_json(path: Path) -> dict[str, Any]:
    """Load one JSON object."""

    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return payload


def normalize_etag(value: object) -> str:
    """Normalize a quoted S3 ETag."""

    return str(value or "").strip().strip('"')


def head_object(base: list[str], bucket: str, key: str) -> dict[str, Any]:
    """Read live object metadata with bounded retries."""

    command = [*base, "s3api", "head-object", "--bucket", bucket, "--key", key]
    for attempt in range(1, 6):
        result = subprocess.run(command, check=False, capture_output=True, text=True)
        if result.returncode == 0:
            payload = json.loads(result.stdout or "{}")
            if isinstance(payload, dict):
                return payload
            raise RuntimeError(f"Unexpected head-object response for {key}")
        if attempt == 5:
            detail = result.stderr.strip() or result.stdout.strip() or "unknown error"
            raise RuntimeError(detail)
        time.sleep(min(2**attempt, 30))
    raise AssertionError("unreachable")


def main() -> int:
    """Verify live size, ETag, and restored VersionId evidence."""

    args = parse_args()
    manifest = load_json(args.manifest)
    apply_report = load_json(args.apply_report)
    bucket = str(manifest["bucket"])
    endpoint = str(manifest["endpoint_url"])
    base = [args.aws, "--endpoint-url", endpoint]
    applied_by_key = {str(item["key"]): item for item in apply_report.get("results") or []}
    results: list[dict[str, Any]] = []

    for index, candidate in enumerate(manifest.get("recovery_candidates") or [], start=1):
        key = str(candidate["key"])
        prior = candidate.get("prior_version") or {}
        expected_size = int(prior.get("size") or 0)
        prior_etag = normalize_etag(prior.get("etag"))
        item: dict[str, Any] = {"key": key, "size": expected_size}
        try:
            head = head_object(base, bucket, key)
            current_size = int(head.get("ContentLength") or -1)
            current_etag = normalize_etag(head.get("ETag"))
            current_version = str(head.get("VersionId") or "")
            if current_size != expected_size:
                raise RuntimeError(
                    f"size mismatch: expected {expected_size}, found {current_size}"
                )
            if current_etag == prior_etag:
                verification = "prior_etag_and_exact_size"
            else:
                applied = applied_by_key.get(key) or {}
                if applied.get("verification") != "copy_response_etag_and_exact_size":
                    raise RuntimeError("current ETag differs without multipart copy evidence")
                if current_etag != normalize_etag(applied.get("verified_etag")):
                    raise RuntimeError("current ETag differs from the verified copy response")
                if current_version != str(applied.get("new_version_id") or ""):
                    raise RuntimeError("current VersionId differs from the restored version")
                verification = "copy_response_etag_version_and_exact_size"
            item.update(
                {
                    "status": "verified",
                    "version_id": current_version,
                    "etag": current_etag,
                    "verification": verification,
                }
            )
        except Exception as exc:  # noqa: BLE001 - retain every independent failure
            item.update({"status": "failed", "error": str(exc)})
        results.append(item)
        if index % 25 == 0 or item["status"] == "failed":
            print(f"[{index}/{len(manifest['recovery_candidates'])}] {item['status']}: {key}")

    failed = [item for item in results if item["status"] == "failed"]
    output = {
        "manifest": str(args.manifest),
        "apply_report": str(args.apply_report),
        "summary": {
            "candidate_count": len(results),
            "verified": len(results) - len(failed),
            "failed": len(failed),
            "bytes": sum(int(item["size"]) for item in results),
        },
        "results": results,
    }
    args.output.write_text(
        json.dumps(output, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(output["summary"], indent=2, sort_keys=True))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
