"""Guarded AWS CLI execution helpers for S3 review actions."""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass
from typing import Callable, Mapping, Sequence
from urllib.parse import quote, urlencode

CommandRunner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]


@dataclass(frozen=True)
class _S3ActionRuntime:
    """AWS CLI execution settings shared by guarded S3 actions."""

    aws: str
    endpoint_args: tuple[str, ...]
    run: CommandRunner


def execute_copy_operation(
    operation: Mapping[str, object],
    candidate: Mapping[str, object],
    endpoint_url: str | None,
    aws_cli: str | None,
    runner: CommandRunner | None,
) -> None:
    """Execute one guarded S3 copy/tagging operation."""

    bucket = str((candidate.get("destination") or {}).get("bucket") or "")
    source_key = str(operation.get("source_key") or "")
    destination_key = str(operation.get("destination_key") or "")
    expected_etag = str(operation.get("source_etag") or "").strip('"')
    runtime = _s3_action_runtime(endpoint_url, aws_cli, runner)
    _verify_source_etag(runtime, bucket, source_key, expected_etag)
    destination = _run_s3api(runtime, "head-object", bucket, destination_key)
    if destination.returncode == 0:
        raise FileExistsError(destination_key)
    tags = urlencode(
        {str(key): str(value) for key, value in dict(operation.get("copy_tags") or {}).items()}
    )
    copied = _run_s3api(
        runtime,
        "copy-object",
        bucket,
        destination_key,
        "--copy-source",
        quote(f"{bucket}/{source_key}", safe="/"),
        "--tagging-directive",
        "REPLACE",
        "--tagging",
        tags,
    )
    if copied.returncode != 0:
        raise RuntimeError(f"copy failed for {destination_key}: {copied.stderr}")


def execute_rollback_operation(
    operation: Mapping[str, object],
    endpoint_url: str | None,
    aws_cli: str | None,
    runner: CommandRunner | None,
) -> None:
    """Execute one guarded rollback destination-delete operation."""

    bucket = _bucket_from_s3_uri(str(operation.get("destination_uri") or ""))
    source_key = str(operation.get("source_key") or "")
    destination_key = str(operation.get("destination_key") or "")
    expected_etag = str(operation.get("source_etag") or "").strip('"')
    if not bucket or not destination_key:
        raise ValueError("rollback operation is missing destination bucket or key")
    runtime = _s3_action_runtime(endpoint_url, aws_cli, runner)
    _verify_source_etag(runtime, bucket, source_key, expected_etag)
    destination = _run_s3api(runtime, "head-object", bucket, destination_key)
    if destination.returncode != 0:
        raise FileNotFoundError(destination_key)
    deleted = _run_s3api(runtime, "delete-object", bucket, destination_key)
    if deleted.returncode != 0:
        raise RuntimeError(f"rollback delete failed for {destination_key}: {deleted.stderr}")


def _verify_source_etag(
    runtime: _S3ActionRuntime,
    bucket: str,
    source_key: str,
    expected_etag: str,
) -> None:
    """Verify that the source object exists and still matches the recorded ETag."""

    source = _run_s3api(runtime, "head-object", bucket, source_key)
    if source.returncode != 0:
        raise RuntimeError(f"source object check failed for {source_key}: {source.stderr}")
    source_payload = json.loads(source.stdout or "{}")
    actual_etag = str(source_payload.get("ETag") or "").strip('"')
    if expected_etag and actual_etag != expected_etag:
        raise ValueError(f"source ETag mismatch for {source_key}")


def _s3_action_runtime(
    endpoint_url: str | None,
    aws_cli: str | None,
    runner: CommandRunner | None,
) -> _S3ActionRuntime:
    """Build the shared AWS CLI execution settings for one request."""

    endpoint_args = ("--endpoint-url", endpoint_url) if endpoint_url else ()
    return _S3ActionRuntime(
        aws=aws_cli or os.environ.get("MAP_AWS_CLI") or "aws",
        endpoint_args=endpoint_args,
        run=runner or _run_command,
    )


def _run_s3api(
    runtime: _S3ActionRuntime,
    action: str,
    bucket: str,
    key: str,
    *extra_args: str,
) -> subprocess.CompletedProcess[str]:
    """Run one ``aws s3api`` action using shared endpoint and runner settings."""

    return runtime.run(
        [
            runtime.aws,
            *runtime.endpoint_args,
            "s3api",
            action,
            "--bucket",
            bucket,
            "--key",
            key,
            *extra_args,
        ]
    )


def _bucket_from_s3_uri(uri: str) -> str:
    """Return the bucket component from an S3 URI."""

    if not uri.startswith("s3://"):
        return ""
    return uri.removeprefix("s3://").split("/", 1)[0]


def _run_command(args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    """Run an AWS CLI command and capture text output."""

    return subprocess.run(
        list(args),
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


__all__ = [
    "CommandRunner",
    "execute_copy_operation",
    "execute_rollback_operation",
]
