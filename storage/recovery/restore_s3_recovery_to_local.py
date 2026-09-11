#!/usr/bin/env python3
"""Restore verified S3 recovery objects to a local tree without overwriting files."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any


def parse_args() -> argparse.Namespace:
    """Parse the manifest-build and local-restore commands."""

    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    build = subparsers.add_parser("build-manifest")
    build.add_argument("--verification-report", type=Path, action="append", required=True)
    build.add_argument("--output", type=Path, required=True)
    build.add_argument("--aws", default=os.environ.get("AWS_CLI", "aws"))

    restore = subparsers.add_parser("restore")
    restore.add_argument("--manifest", type=Path, required=True)
    restore.add_argument("--root", type=Path, required=True)
    restore.add_argument("--report", type=Path, required=True)
    restore.add_argument("--rclone", default=os.environ.get("RCLONE", "rclone"))
    restore.add_argument("--apply", action="store_true")
    return parser.parse_args()


def load_json(path: Path) -> dict[str, Any]:
    """Load one JSON object."""

    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected a JSON object in {path}")
    return payload


def write_json(path: Path, payload: dict[str, Any]) -> None:
    """Atomically write one JSON report."""

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def run_json(command: list[str]) -> dict[str, Any]:
    """Run a command and decode its JSON object response."""

    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode != 0:
        detail = completed.stderr.strip() or completed.stdout.strip() or "unknown error"
        raise RuntimeError(detail)
    payload = json.loads(completed.stdout or "{}")
    if not isinstance(payload, dict):
        raise RuntimeError("Expected a JSON object from command")
    return payload


def normalized_etag(value: object) -> str:
    """Normalize an S3 ETag value."""

    return str(value or "").strip().strip('"').lower()


def multipart_md5(
    *, aws: str, endpoint_url: str, bucket: str, key: str, expected_size: int
) -> str:
    """Read rclone's whole-file MD5 metadata for a multipart S3 object."""

    head = run_json(
        [
            aws,
            "--endpoint-url",
            endpoint_url,
            "s3api",
            "head-object",
            "--bucket",
            bucket,
            "--key",
            key,
        ]
    )
    if int(head.get("ContentLength") or -1) != expected_size:
        raise RuntimeError(f"Live size changed while building recovery manifest: {key}")
    encoded = str((head.get("Metadata") or {}).get("md5chksum") or "")
    if not encoded:
        raise RuntimeError(f"Multipart object has no whole-file MD5 metadata: {key}")
    try:
        digest = base64.b64decode(encoded, validate=True).hex()
    except ValueError as exc:
        raise RuntimeError(f"Invalid multipart MD5 metadata for {key}") from exc
    if len(digest) != 32:
        raise RuntimeError(f"Unexpected multipart MD5 length for {key}")
    return digest


def build_manifest(args: argparse.Namespace) -> int:
    """Combine independently verified S3 restore reports for local recovery."""

    objects: dict[str, dict[str, Any]] = {}
    common_bucket = ""
    common_endpoint = ""
    for verification_path in args.verification_report:
        verification = load_json(verification_path)
        source_manifest = load_json(Path(str(verification["manifest"])))
        bucket = str(source_manifest["bucket"])
        endpoint_url = str(source_manifest["endpoint_url"])
        if common_bucket and (bucket, endpoint_url) != (common_bucket, common_endpoint):
            raise RuntimeError("Verification reports do not use one S3 bucket and endpoint")
        common_bucket = bucket
        common_endpoint = endpoint_url

        for item in verification.get("results") or []:
            if item.get("status") != "verified":
                raise RuntimeError(f"Unverified recovery object: {item.get('key')}")
            key = str(item["key"])
            if not key.startswith("IHV_UPLOAD/"):
                raise RuntimeError(f"Recovery key is outside IHV_UPLOAD: {key}")
            if key in objects:
                raise RuntimeError(f"Duplicate recovery key: {key}")
            size = int(item["size"])
            etag = normalized_etag(item.get("etag"))
            expected_md5 = (
                multipart_md5(
                    aws=args.aws,
                    endpoint_url=endpoint_url,
                    bucket=bucket,
                    key=key,
                    expected_size=size,
                )
                if "-" in etag
                else etag
            )
            if len(expected_md5) != 32:
                raise RuntimeError(f"Object lacks a usable whole-file MD5: {key}")
            objects[key] = {
                "key": key,
                "relative_path": key.removeprefix("IHV_UPLOAD/"),
                "size": size,
                "md5": expected_md5,
            }

    output = {
        "generated_at": datetime.now(UTC).isoformat(),
        "bucket": common_bucket,
        "endpoint_url": common_endpoint,
        "summary": {
            "object_count": len(objects),
            "bytes": sum(int(item["size"]) for item in objects.values()),
        },
        "objects": [objects[key] for key in sorted(objects)],
    }
    write_json(args.output, output)
    print(json.dumps(output["summary"], indent=2, sort_keys=True))
    return 0


def file_md5(path: Path) -> str:
    """Calculate one local file's MD5 without loading it into memory."""

    digest = hashlib.md5(usedforsecurity=False)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def destination_for(root: Path, relative_path: str) -> Path:
    """Resolve a manifest path below the selected local recovery root."""

    relative = PurePosixPath(relative_path)
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        raise ValueError(f"Unsafe recovery path: {relative_path}")
    return root.joinpath(*relative.parts)


def inspect_destination(destination: Path, *, size: int, md5: str) -> tuple[str, str]:
    """Classify one destination without changing it."""

    if not destination.exists() and not destination.is_symlink():
        return "ready", ""
    if destination.is_symlink() or not destination.is_file():
        return "conflict", "destination exists but is not a regular file"
    actual_size = destination.stat().st_size
    if actual_size != size:
        return "conflict", f"size differs: expected {size}, found {actual_size}"
    actual_md5 = file_md5(destination)
    if actual_md5 != md5:
        return "conflict", f"MD5 differs: expected {md5}, found {actual_md5}"
    return "identical", ""


def restore_local(args: argparse.Namespace) -> int:
    """Preflight or restore the verified objects below one local volume root."""

    manifest = load_json(args.manifest)
    root = args.root.resolve(strict=True)
    if not root.is_dir():
        raise RuntimeError(f"Recovery root is not a directory: {root}")
    objects = manifest.get("objects") or []
    results: list[dict[str, Any]] = []

    for item in objects:
        destination = destination_for(root, str(item["relative_path"]))
        status, detail = inspect_destination(
            destination,
            size=int(item["size"]),
            md5=str(item["md5"]),
        )
        result = {
            "key": str(item["key"]),
            "destination": str(destination),
            "size": int(item["size"]),
            "status": status,
        }
        if detail:
            result["detail"] = detail
        results.append(result)

    conflicts = [item for item in results if item["status"] == "conflict"]
    if conflicts or not args.apply:
        output = {
            "generated_at": datetime.now(UTC).isoformat(),
            "apply": args.apply,
            "manifest": str(args.manifest),
            "root": str(root),
            "results": results,
        }
        return finish_report(args.report, output)

    by_key = {str(item["key"]): item for item in objects}
    bucket = str(manifest["bucket"])
    for index, result in enumerate(results, start=1):
        if result["status"] == "identical":
            continue
        item = by_key[str(result["key"])]
        destination = Path(str(result["destination"]))
        destination.parent.mkdir(parents=True, exist_ok=True)
        recovery_id = hashlib.sha256(str(item["relative_path"]).encode("utf-8")).hexdigest()[
            :16
        ]
        temporary = destination.parent / (
            f".ihv-s3-recovery-{recovery_id}-{os.getpid()}.partial"
        )
        try:
            if destination.exists() or destination.is_symlink():
                raise RuntimeError("destination appeared after preflight")
            if temporary.exists() or temporary.is_symlink():
                raise RuntimeError(f"temporary recovery path already exists: {temporary}")
            source = f":s3:{bucket}/{item['key']}"
            completed = subprocess.run(
                [args.rclone, "copyto", "--checksum", "--no-traverse", source, str(temporary)],
                check=False,
                capture_output=True,
                text=True,
            )
            if completed.returncode != 0:
                detail = (
                    completed.stderr.strip() or completed.stdout.strip() or "unknown error"
                )
                raise RuntimeError(detail)
            status, detail = inspect_destination(
                temporary,
                size=int(item["size"]),
                md5=str(item["md5"]),
            )
            if status != "identical":
                raise RuntimeError(f"download verification failed: {detail}")
            if destination.exists() or destination.is_symlink():
                raise RuntimeError("destination appeared before atomic install")
            temporary.replace(destination)
            result["status"] = "restored"
            print(f"[{index}/{len(results)}] restored: {item['relative_path']}", flush=True)
        except Exception as exc:  # noqa: BLE001 - record every independent recovery failure
            result["status"] = "failed"
            result["detail"] = str(exc)
            print(f"[{index}/{len(results)}] failed: {item['relative_path']}", file=sys.stderr)
        finally:
            if temporary.exists() and temporary.is_file():
                temporary.unlink()
        write_json(
            args.report,
            {
                "generated_at": datetime.now(UTC).isoformat(),
                "apply": True,
                "manifest": str(args.manifest),
                "root": str(root),
                "results": results,
            },
        )

    output = {
        "generated_at": datetime.now(UTC).isoformat(),
        "apply": True,
        "manifest": str(args.manifest),
        "root": str(root),
        "results": results,
    }
    return finish_report(args.report, output)


def finish_report(path: Path, output: dict[str, Any]) -> int:
    """Add status totals, persist a local-recovery report, and return success."""

    counts: dict[str, int] = {}
    for item in output["results"]:
        status = str(item["status"])
        counts[status] = counts.get(status, 0) + 1
    output["summary"] = {
        "candidate_count": len(output["results"]),
        "bytes": sum(int(item["size"]) for item in output["results"]),
        "status_counts": dict(sorted(counts.items())),
    }
    write_json(path, output)
    print(json.dumps(output["summary"], indent=2, sort_keys=True))
    return 1 if counts.get("conflict") or counts.get("failed") else 0


def main() -> int:
    """Run the selected command."""

    args = parse_args()
    if args.command == "build-manifest":
        return build_manifest(args)
    return restore_local(args)


if __name__ == "__main__":
    raise SystemExit(main())
