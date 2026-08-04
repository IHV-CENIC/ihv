"""S3 execution helpers for sorted-media mismatch corrections."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from map.ingestion.s3_cli import aws_cli_base as _aws_cli_base
from map.ingestion.sorted_mismatch_contracts import (
    SortedMismatchS3Root as _SortedMismatchS3Root,
    same_object as _same_object,
    same_size as _same_size,
)
from scripts.s3_uri import parse_s3_uri as _parse_s3_uri


@dataclass(frozen=True)
class SortedMismatchRuntime:
    """AWS CLI runtime settings for sorted mismatch correction execution."""

    aws: str
    endpoint_url: str | None


def runtime_from_request(
    *,
    endpoint_url: str | None,
) -> SortedMismatchRuntime:
    """Build runtime settings from the shared AWS CLI and S3 endpoint owners."""

    return SortedMismatchRuntime(
        aws=_aws_cli_base(None)[0],
        endpoint_url=endpoint_url or os.environ.get("S3_ENDPOINT_URL") or None,
    )


def parse_s3_root(uri: str) -> _SortedMismatchS3Root:
    """Parse a sorted-media correction root S3 URI into bucket and prefix parts."""

    try:
        bucket, prefix = _parse_s3_uri(uri)
    except ValueError as exc:
        if str(exc).startswith("Missing bucket"):
            raise ValueError(f"root_uri is missing bucket: {uri}") from exc
        raise ValueError(f"root_uri must be an S3 URI: {uri}") from exc
    return _SortedMismatchS3Root(bucket=bucket, prefix=prefix)


def backup_prefix(root: _SortedMismatchS3Root, configured: str, timestamp: str) -> str:
    """Return the destination prefix used for correction safety backups."""

    if configured:
        return configured.strip("/")
    stamp = timestamp.replace("-", "").replace(":", "").replace("+00:00", "Z")
    return (
        f"{root.prefix.rsplit('/', 1)[0]}/_correction_backups/"
        f"sorted-media-tag-mismatches-{stamp}"
    )


def destination_objects(
    destination_prefixes: list[str],
    root: _SortedMismatchS3Root,
    runtime: SortedMismatchRuntime,
) -> dict[str, dict[str, Any]]:
    """List existing destination objects keyed by S3 key."""

    objects: dict[str, dict[str, Any]] = {}
    for prefix in destination_prefixes:
        for item in list_objects(prefix, root, runtime):
            key = str(item.get("Key") or "")
            if key:
                objects[key] = item
    return objects


def mismatched_after_sync(
    planned_by_dest_key: dict[str, dict[str, Any]],
    destination_prefixes: list[str],
    *,
    root: _SortedMismatchS3Root,
    runtime: SortedMismatchRuntime,
) -> list[dict[str, Any]]:
    """Return planned destination writes that are still absent or size-mismatched."""

    existing_destinations = destination_objects(destination_prefixes, root, runtime)
    repairs: list[dict[str, Any]] = []
    for destination_key, item in planned_by_dest_key.items():
        destination = existing_destinations.get(destination_key)
        if destination is None or not _same_size(item["source"], destination):
            repairs.append(item)
    return repairs


def verify_all_destinations(
    planned_by_dest_key: dict[str, dict[str, Any]],
    destination_prefixes: list[str],
    *,
    root: _SortedMismatchS3Root,
    runtime: SortedMismatchRuntime,
) -> None:
    """Raise when any planned destination object is missing or size-mismatched."""

    mismatched = mismatched_after_sync(
        planned_by_dest_key,
        destination_prefixes,
        root=root,
        runtime=runtime,
    )
    if mismatched:
        sample = [item["destination_key"] for item in mismatched[:5]]
        raise RuntimeError(
            f"destination verification failed for {len(mismatched)} keys: {sample}"
        )


def verify_key_matches(
    source: dict[str, Any],
    destination_key: str,
    root: _SortedMismatchS3Root,
    runtime: SortedMismatchRuntime,
) -> None:
    """Raise when a copied destination key does not match the expected source object."""

    destination = head_object(destination_key, root, runtime)
    if not _same_object(source, destination):
        raise RuntimeError(f"copy verification failed for {destination_key}")


def sync_prefix(
    source_uri: str,
    destination_uri: str,
    runtime: SortedMismatchRuntime,
) -> None:
    """Run an AWS CLI prefix sync for a sorted mismatch correction."""

    run_aws(
        runtime,
        "s3",
        "sync",
        source_uri,
        destination_uri,
        "--only-show-errors",
    )


def copy_object(
    source_key: str,
    destination_key: str,
    *,
    root: _SortedMismatchS3Root,
    runtime: SortedMismatchRuntime,
) -> None:
    """Copy one S3 object inside the sorted-media correction root bucket."""

    run_aws_json(
        runtime,
        "s3api",
        "copy-object",
        "--bucket",
        root.bucket,
        "--key",
        destination_key,
        "--copy-source",
        quote(f"{root.bucket}/{source_key}", safe="/"),
    )


def put_text_object(
    destination_key: str,
    content: str,
    *,
    content_type: str,
    root: _SortedMismatchS3Root,
    runtime: SortedMismatchRuntime,
) -> None:
    """Write one deterministic generated plaintext object."""

    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8") as handle:
        handle.write(content)
        handle.flush()
        run_aws_json(
            runtime,
            "s3api",
            "put-object",
            "--bucket",
            root.bucket,
            "--key",
            destination_key,
            "--body",
            handle.name,
            "--content-type",
            content_type,
        )


def verify_text_object(
    destination_key: str,
    content: str,
    *,
    root: _SortedMismatchS3Root,
    runtime: SortedMismatchRuntime,
) -> None:
    """Raise when a generated plaintext object's byte length differs."""

    destination = head_object(destination_key, root, runtime)
    expected_size = len(content.encode("utf-8"))
    if int(destination.get("ContentLength") or 0) != expected_size:
        raise RuntimeError(f"generated-object verification failed for {destination_key}")


def delete_keys(
    keys: list[str],
    *,
    root: _SortedMismatchS3Root,
    runtime: SortedMismatchRuntime,
) -> int:
    """Delete source S3 keys in bounded batches and return the deleted count."""

    deleted = 0
    for index in range(0, len(keys), 100):
        batch = keys[index : index + 100]
        payload = {"Objects": [{"Key": key} for key in batch], "Quiet": True}
        result = run_aws_json(
            runtime,
            "s3api",
            "delete-objects",
            "--bucket",
            root.bucket,
            "--delete",
            json.dumps(payload),
        )
        errors = result.get("Errors") or []
        if errors:
            raise RuntimeError(f"delete-objects reported errors: {errors[:3]}")
        deleted += len(batch)
    return deleted


def list_objects(
    prefix: str,
    root: _SortedMismatchS3Root,
    runtime: SortedMismatchRuntime,
) -> list[dict[str, Any]]:
    """List all S3 objects under one correction prefix."""

    objects: list[dict[str, Any]] = []
    token: str | None = None
    while True:
        args = [
            "s3api",
            "list-objects-v2",
            "--bucket",
            root.bucket,
            "--prefix",
            prefix,
        ]
        if token:
            args.extend(["--continuation-token", token])
        payload = run_aws_json(runtime, *args)
        objects.extend(item for item in payload.get("Contents", []) if isinstance(item, dict))
        if not payload.get("IsTruncated"):
            return objects
        token = payload.get("NextContinuationToken")
        if not token:
            return objects


def head_object(
    key: str,
    root: _SortedMismatchS3Root,
    runtime: SortedMismatchRuntime,
) -> dict[str, Any]:
    """Return an AWS CLI head-object payload for one S3 key."""

    return run_aws_json(
        runtime,
        "s3api",
        "head-object",
        "--bucket",
        root.bucket,
        "--key",
        key,
    )


def run_aws_json(runtime: SortedMismatchRuntime, *args: str) -> dict[str, Any]:
    """Run AWS CLI and parse an object-valued JSON response."""

    proc = run_aws(runtime, *args)
    payload = json.loads(proc.stdout or "{}")
    if not isinstance(payload, dict):
        raise RuntimeError("AWS CLI JSON output was not an object")
    return payload


def run_aws(
    runtime: SortedMismatchRuntime,
    *args: str,
) -> subprocess.CompletedProcess[str]:
    """Run one AWS CLI command with sorted correction timeout defaults."""

    command = [runtime.aws]
    if runtime.endpoint_url:
        command.extend(["--endpoint-url", runtime.endpoint_url])
    command.extend(["--cli-connect-timeout", "60", "--cli-read-timeout", "300"])
    command.extend(args)
    proc = subprocess.run(command, check=False, capture_output=True, text=True)
    if proc.returncode != 0:
        message = proc.stderr.strip() or proc.stdout.strip() or "unknown aws cli failure"
        raise RuntimeError(f"aws {' '.join(args[:2])} failed: {message}")
    return proc


__all__ = [
    "SortedMismatchRuntime",
    "backup_prefix",
    "copy_object",
    "delete_keys",
    "destination_objects",
    "head_object",
    "list_objects",
    "mismatched_after_sync",
    "parse_s3_root",
    "put_text_object",
    "run_aws",
    "run_aws_json",
    "runtime_from_request",
    "sync_prefix",
    "verify_all_destinations",
    "verify_key_matches",
    "verify_text_object",
]
