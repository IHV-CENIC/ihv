"""Guarded AWS CLI execution helpers for S3 review actions."""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass
from typing import Callable, Mapping, Sequence
from urllib.parse import quote, urlencode

from map.ingestion.review_action_s3_destinations import (
    destination_matches_source,
    existing_destination_copy_state,
    operation_size,
)
from map.ingestion.review_action_python_s3 import (
    client_error_code,
    python_s3_client,
    python_s3_head_source_or_none,
)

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
) -> dict[str, object]:
    """Execute one guarded S3 copy/tagging operation."""

    bucket = str((candidate.get("destination") or {}).get("bucket") or "")
    source_key = str(operation.get("source_key") or "")
    destination_key = str(operation.get("destination_key") or "")
    expected_etag = str(operation.get("source_etag") or "").strip('"')
    expected_size = operation_size(operation)
    allow_size_only_destination = bool(operation.get("allow_existing_destination_size_match"))
    if runner is None and _prefer_python_s3_runtime():
        try:
            return _execute_copy_operation_python_s3(
                bucket,
                source_key,
                destination_key,
                expected_etag,
                expected_size,
                dict(operation.get("copy_tags") or {}),
                endpoint_url,
                allow_size_only_destination=allow_size_only_destination,
            )
        except ModuleNotFoundError:
            pass
    runtime = _s3_action_runtime(endpoint_url, aws_cli, runner)
    source_payload = _head_source_or_none(runtime, bucket, source_key, expected_etag)
    destination = _run_s3api(runtime, "head-object", bucket, destination_key)
    if destination.returncode == 0:
        destination_payload = json.loads(destination.stdout or "{}")
        destination_state = existing_destination_copy_state(
            source_payload,
            destination_payload,
            expected_etag=expected_etag,
            expected_size=expected_size,
            allow_size_only_destination=allow_size_only_destination,
        )
        if destination_state is not None:
            return destination_state
        raise FileExistsError(destination_key)
    if source_payload is None:
        raise FileNotFoundError(
            f"source object is missing and destination is not verified: {source_key}"
        )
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
    verified = _run_s3api(runtime, "head-object", bucket, destination_key)
    if verified.returncode != 0:
        raise RuntimeError(
            f"destination verification failed for {destination_key}: {verified.stderr}"
        )
    destination_payload = json.loads(verified.stdout or "{}")
    if not destination_matches_source(
        source_payload,
        destination_payload,
        expected_etag=expected_etag,
    ):
        raise RuntimeError(f"destination copy mismatch for {destination_key}")
    return {"destination_state": "copied", "source_present": True}


def execute_source_delete_operation(
    operation: Mapping[str, object],
    candidate: Mapping[str, object],
    endpoint_url: str | None,
    aws_cli: str | None,
    runner: CommandRunner | None,
) -> str:
    """Delete the unsorted source object after all destination copies are verified."""

    bucket = str((candidate.get("destination") or {}).get("bucket") or "")
    source_key = str(operation.get("source_key") or "")
    expected_etag = str(operation.get("source_etag") or "").strip('"')
    if runner is None and _prefer_python_s3_runtime():
        try:
            return _execute_source_delete_python_s3(
                bucket,
                source_key,
                expected_etag,
                endpoint_url,
            )
        except ModuleNotFoundError:
            pass
    runtime = _s3_action_runtime(endpoint_url, aws_cli, runner)
    return _execute_source_delete_cli_s3(runtime, bucket, source_key, expected_etag)


def _execute_copy_operation_python_s3(
    bucket: str,
    source_key: str,
    destination_key: str,
    expected_etag: str,
    expected_size: int | None,
    copy_tags: Mapping[str, object],
    endpoint_url: str | None,
    allow_size_only_destination: bool = False,
) -> dict[str, object]:
    """Execute one copy/tagging operation through an in-process boto3 S3 client."""

    from botocore.exceptions import ClientError

    client = python_s3_client(endpoint_url)
    source_payload = python_s3_head_source_or_none(
        client,
        bucket,
        source_key,
        expected_etag,
    )
    try:
        destination_payload = client.head_object(Bucket=bucket, Key=destination_key)
    except ClientError as exc:
        if client_error_code(exc) not in {"404", "NoSuchKey", "NotFound"}:
            raise RuntimeError(
                f"destination object check failed for {destination_key}: {exc}"
            ) from exc
    else:
        destination_state = existing_destination_copy_state(
            source_payload,
            destination_payload,
            expected_etag=expected_etag,
            expected_size=expected_size,
            allow_size_only_destination=allow_size_only_destination,
        )
        if destination_state is not None:
            return destination_state
        raise FileExistsError(destination_key)
    if source_payload is None:
        raise FileNotFoundError(
            f"source object is missing and destination is not verified: {source_key}"
        )
    client.copy(
        CopySource={"Bucket": bucket, "Key": source_key},
        Bucket=bucket,
        Key=destination_key,
        ExtraArgs={
            "TaggingDirective": "REPLACE",
            "Tagging": urlencode(
                {str(key): str(value) for key, value in copy_tags.items()}
            ),
        },
    )
    destination_payload = client.head_object(Bucket=bucket, Key=destination_key)
    if not destination_matches_source(
        source_payload,
        destination_payload,
        expected_etag=expected_etag,
    ):
        raise RuntimeError(f"destination copy mismatch for {destination_key}")
    return {"destination_state": "copied", "source_present": True}


def _execute_source_delete_python_s3(
    bucket: str,
    source_key: str,
    expected_etag: str,
    endpoint_url: str | None,
) -> str:
    """Delete one source key through an in-process boto3 S3 client."""

    client = python_s3_client(endpoint_url)
    source_payload = python_s3_head_source_or_none(
        client,
        bucket,
        source_key,
        expected_etag,
    )
    if source_payload is None:
        return "already_absent"
    client.delete_object(Bucket=bucket, Key=source_key)
    if python_s3_head_source_or_none(client, bucket, source_key, "") is not None:
        raise RuntimeError(f"source delete verification failed for {source_key}")
    return "deleted"


def _execute_source_delete_cli_s3(
    runtime: _S3ActionRuntime,
    bucket: str,
    source_key: str,
    expected_etag: str,
) -> str:
    """Delete one source key through the AWS CLI runtime."""

    source_payload = _head_source_or_none(runtime, bucket, source_key, expected_etag)
    if source_payload is None:
        return "already_absent"
    deleted = _run_s3api(runtime, "delete-object", bucket, source_key)
    if deleted.returncode != 0:
        raise RuntimeError(f"source delete failed for {source_key}: {deleted.stderr}")
    verified = _run_s3api(runtime, "head-object", bucket, source_key)
    if verified.returncode == 0 or not _is_not_found_error(verified):
        raise RuntimeError(f"source delete verification failed for {source_key}")
    return "deleted"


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
) -> Mapping[str, object]:
    """Verify that the source object exists and still matches the recorded ETag."""

    source = _run_s3api(runtime, "head-object", bucket, source_key)
    if source.returncode != 0:
        raise RuntimeError(f"source object check failed for {source_key}: {source.stderr}")
    source_payload = json.loads(source.stdout or "{}")
    actual_etag = str(source_payload.get("ETag") or "").strip('"')
    if expected_etag and actual_etag != expected_etag:
        raise ValueError(f"source ETag mismatch for {source_key}")
    return source_payload


def _head_source_or_none(
    runtime: _S3ActionRuntime,
    bucket: str,
    source_key: str,
    expected_etag: str,
) -> Mapping[str, object] | None:
    """Return the source head payload, or ``None`` when the source key is absent."""

    source = _run_s3api(runtime, "head-object", bucket, source_key)
    if source.returncode != 0:
        if _is_not_found_error(source):
            return None
        raise RuntimeError(f"source object check failed for {source_key}: {source.stderr}")
    source_payload = json.loads(source.stdout or "{}")
    actual_etag = str(source_payload.get("ETag") or "").strip('"')
    if expected_etag and actual_etag != expected_etag:
        raise ValueError(f"source ETag mismatch for {source_key}")
    return source_payload


def _prefer_python_s3_runtime() -> bool:
    """Return whether copy execution should use the Python S3 client instead of AWS CLI."""

    return os.environ.get("MAP_REVIEW_ACTION_S3_RUNTIME", "boto3").lower() != "cli"


def _is_not_found_error(result: subprocess.CompletedProcess[str]) -> bool:
    """Return whether a failed AWS CLI head call represents a missing object."""

    text = f"{result.stderr} {result.stdout}".lower()
    return any(token in text for token in ("404", "not found", "notfound", "nosuchkey"))


def _s3_action_runtime(
    endpoint_url: str | None,
    aws_cli: str | None,
    runner: CommandRunner | None,
) -> _S3ActionRuntime:
    """Build the shared AWS CLI execution settings for one request."""

    effective_endpoint_url = endpoint_url or os.environ.get("S3_ENDPOINT_URL") or None
    endpoint_args = (
        ("--endpoint-url", effective_endpoint_url) if effective_endpoint_url else ()
    )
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
    "execute_source_delete_operation",
    "execute_rollback_operation",
]
