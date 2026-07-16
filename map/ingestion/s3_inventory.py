"""Shared S3 object inventory helpers for map-ingestion scans."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, Mapping

import map.ingestion.s3_cli as _s3_cli
from map.ingestion.value_helpers import optional_str

IGNORED_OBJECT_NAMES = {".DS_Store", ".gitkeep"}
IGNORED_OBJECT_PREFIXES = ("._",)


def list_s3_objects(
    bucket: str,
    prefix: str,
    endpoint_url: str | None = None,
) -> list[dict[str, Any]]:
    """List all S3 objects under a prefix using the AWS CLI.

    Args:
        bucket: Bucket to scan.
        prefix: Prefix to pass to ``list-objects-v2``.
        endpoint_url: Optional S3 endpoint override.

    Returns:
        Raw object dictionaries returned by the AWS CLI pagination loop.
    """

    objects: list[dict[str, Any]] = []
    continuation_token: str | None = None
    while True:
        command = _s3_cli.aws_cli_base(endpoint_url)
        command.extend(["s3api", "list-objects-v2", "--bucket", bucket])
        if prefix:
            command.extend(["--prefix", prefix])
        if continuation_token:
            command.extend(["--continuation-token", continuation_token])

        payload = _aws_cli_json(command)
        contents = payload.get("Contents")
        if isinstance(contents, list):
            objects.extend(item for item in contents if isinstance(item, dict))
        if not payload.get("IsTruncated"):
            return objects
        continuation_token = optional_str(payload.get("NextContinuationToken"))
        if not continuation_token:
            return objects


def _relative_key(key: str, prefix: str) -> str:
    """Strip the sorted root prefix from an object key when present."""
    prefix = prefix.strip("/")
    if prefix and key.startswith(f"{prefix}/"):
        return key[len(prefix) + 1 :]
    return key


def _is_scannable_object(payload: Mapping[str, Any]) -> bool:
    """Return whether an S3 object payload should be included in scan results."""
    key = str(payload.get("Key") or "").strip("/")
    if not key:
        return False
    return not is_ignored_object_name(Path(key).name)


def is_ignored_object_name(name: str) -> bool:
    """Return whether a basename is an operator/system metadata object."""
    return name in IGNORED_OBJECT_NAMES or name.startswith(IGNORED_OBJECT_PREFIXES)


def _aws_cli_json(command: list[str]) -> dict[str, Any]:
    """Run an AWS CLI command and decode the JSON payload."""
    proc = subprocess.run(command, check=False, capture_output=True, text=True)
    if proc.returncode != 0:
        message = proc.stderr.strip() or proc.stdout.strip() or "unknown aws cli failure"
        raise RuntimeError(message)
    payload = json.loads(proc.stdout or "{}")
    if not isinstance(payload, dict):
        raise RuntimeError("AWS CLI JSON output was not an object")
    return payload


def _clean_etag(value: Any) -> str | None:
    """Normalize an AWS ETag value by stripping surrounding quotes."""
    text = optional_str(value)
    return text.strip('"') if text else None


__all__ = ["list_s3_objects"]
