"""Adapt shared AWS CLI transport for sorted-media mismatch corrections."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from ingestion.sorting.mismatch.contracts import SortedMismatchS3Root
import common.s3.cli as _s3_cli
from common.s3.uri import parse_s3_uri as _parse_s3_uri


_AWS_TIMEOUT_OPTIONS = (
    "--cli-connect-timeout",
    "60",
    "--cli-read-timeout",
    "300",
)


@dataclass(frozen=True)
class SortedMismatchRuntime:
    """AWS CLI runtime settings for sorted mismatch correction execution."""

    aws: str
    endpoint_url: str | None


def runtime_from_request(*, endpoint_url: str | None) -> SortedMismatchRuntime:
    """Build runtime settings from the shared AWS CLI and S3 endpoint owners."""

    return SortedMismatchRuntime(
        aws=_s3_cli.aws_cli_base(None)[0],
        endpoint_url=endpoint_url or os.environ.get("S3_ENDPOINT_URL") or None,
    )


def parse_s3_root(uri: str) -> SortedMismatchS3Root:
    """Parse a sorted-media correction root S3 URI into bucket and prefix parts."""

    try:
        bucket, prefix = _parse_s3_uri(uri)
    except ValueError as exc:
        if str(exc).startswith("Missing bucket"):
            raise ValueError(f"root_uri is missing bucket: {uri}") from exc
        raise ValueError(f"root_uri must be an S3 URI: {uri}") from exc
    return SortedMismatchS3Root(bucket=bucket, prefix=prefix)


def backup_prefix(root: SortedMismatchS3Root, configured: str, timestamp: str) -> str:
    """Return the destination prefix used for correction safety backups."""

    if configured:
        return configured.strip("/")
    stamp = timestamp.replace("-", "").replace(":", "").replace("+00:00", "Z")
    return (
        f"{root.prefix.rsplit('/', 1)[0]}/_correction_backups/"
        f"sorted-media-tag-mismatches-{stamp}"
    )


def sync_prefix(
    source_uri: str,
    destination_uri: str,
    runtime: SortedMismatchRuntime,
) -> None:
    """Run an AWS CLI prefix sync for a sorted mismatch correction."""

    _run_text_operation(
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
    root: SortedMismatchS3Root,
    runtime: SortedMismatchRuntime,
) -> None:
    """Copy one S3 object inside the sorted-media correction root bucket."""

    _run_json_operation(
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
    root: SortedMismatchS3Root,
    runtime: SortedMismatchRuntime,
) -> None:
    """Write one deterministic generated plaintext object."""

    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8") as handle:
        handle.write(content)
        handle.flush()
        _run_json_operation(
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


def delete_keys(
    keys: list[str],
    *,
    root: SortedMismatchS3Root,
    runtime: SortedMismatchRuntime,
) -> int:
    """Delete source S3 keys in bounded batches and return the deleted count."""

    deleted = 0
    for index in range(0, len(keys), 100):
        batch = keys[index : index + 100]
        payload = {"Objects": [{"Key": key} for key in batch], "Quiet": True}
        result = _run_json_operation(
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
    root: SortedMismatchS3Root,
    runtime: SortedMismatchRuntime,
) -> list[dict[str, Any]]:
    """List all S3 objects through the shared paginated transport owner."""

    try:
        return _s3_cli.list_s3_objects(
            root.bucket,
            prefix,
            runtime.endpoint_url,
            executable=runtime.aws,
            global_options=_AWS_TIMEOUT_OPTIONS,
        )
    except RuntimeError as exc:
        raise RuntimeError(f"aws s3api list-objects-v2 failed: {exc}") from exc


def get_object_bytes(
    key: str,
    root: SortedMismatchS3Root,
    runtime: SortedMismatchRuntime,
) -> bytes:
    """Return the body of one small S3 object, such as a generated lineage marker.

    ``s3api get-object`` writes the body to a private temporary file and prints the object
    metadata, which this reader ignores.
    """

    with tempfile.TemporaryDirectory(prefix="ihv-sorted-mismatch-") as directory:
        body = os.path.join(directory, "body")
        _run_json_operation(
            runtime,
            "s3api",
            "get-object",
            "--bucket",
            root.bucket,
            "--key",
            key,
            body,
        )
        with open(body, "rb") as handle:
            return handle.read()


def head_object(
    key: str,
    root: SortedMismatchS3Root,
    runtime: SortedMismatchRuntime,
) -> dict[str, Any]:
    """Return an AWS CLI head-object payload for one S3 key."""

    return _run_json_operation(
        runtime,
        "s3api",
        "head-object",
        "--bucket",
        root.bucket,
        "--key",
        key,
    )


def bucket_versioning_status(
    root: SortedMismatchS3Root,
    runtime: SortedMismatchRuntime,
) -> str:
    """Return the live bucket-versioning status for destructive cleanup guards."""

    result = _run_json_operation(
        runtime,
        "s3api",
        "get-bucket-versioning",
        "--bucket",
        root.bucket,
    )
    return str(result.get("Status") or "")


def _command(runtime: SortedMismatchRuntime, *args: str) -> list[str]:
    """Build one correction command while retaining its bounded timeout policy."""

    command = _s3_cli.aws_cli_base(runtime.endpoint_url, executable=runtime.aws)
    command.extend(_AWS_TIMEOUT_OPTIONS)
    command.extend(args)
    return command


def _run_text_operation(runtime: SortedMismatchRuntime, *args: str) -> None:
    """Run one non-JSON correction operation with domain-specific error context."""

    proc = _s3_cli.run_aws_cli(_command(runtime, *args))
    if proc.returncode != 0:
        message = proc.stderr.strip() or proc.stdout.strip() or "unknown aws cli failure"
        raise RuntimeError(f"aws {' '.join(args[:2])} failed: {message}")


def _run_json_operation(runtime: SortedMismatchRuntime, *args: str) -> dict[str, Any]:
    """Decode one object response while retaining correction-specific error context."""

    try:
        return _s3_cli.aws_cli_json(_command(runtime, *args))
    except RuntimeError as exc:
        raise RuntimeError(f"aws {' '.join(args[:2])} failed: {exc}") from exc


__all__ = [
    "SortedMismatchRuntime",
    "backup_prefix",
    "bucket_versioning_status",
    "copy_object",
    "delete_keys",
    "get_object_bytes",
    "head_object",
    "list_objects",
    "parse_s3_root",
    "put_text_object",
    "runtime_from_request",
    "sync_prefix",
]
