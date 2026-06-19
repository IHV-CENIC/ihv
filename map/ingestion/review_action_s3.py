"""Plan and execute guarded S3 actions for reviewed map sorting decisions.

This module turns approved sorting and rollback manifests into report rows for Dagster and CLI
workflows. Copy/tagging and rollback execution are opt-in: trigger flags decide whether report
rows are generated, while execute flags decide whether the helper calls the AWS CLI. Per-object
execution failures are captured in the returned report instead of aborting the whole request.
"""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import quote, urlencode

from map.ingestion.s3_operation_reports import (
    S3OperationReportSpec,
    s3_operation_report,
)

CommandRunner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]


@dataclass(frozen=True)
class _S3ActionRuntime:
    """AWS CLI execution settings shared by guarded S3 actions."""

    aws: str
    endpoint_args: tuple[str, ...]
    run: CommandRunner


def run_copy_tagging_request(
    approval_plan: Mapping[str, Any],
    *,
    trigger_copy_tagging: bool,
    execute_copy_tagging: bool,
    max_copy_operations: int = 0,
    endpoint_url: str | None = None,
    aws_cli: str | None = None,
    runner: CommandRunner | None = None,
) -> dict[str, Any]:
    """Build a copy/tagging report from approved sorting candidates.

    Only candidates whose ``approval.status`` is ``approved`` contribute operations. When the
    trigger flag is disabled, the report records the approved operation count but does not emit
    operation rows. When the trigger is enabled and execution is disabled, selected operations
    are returned as dry-run rows.

    Args:
        approval_plan: Approval manifest produced by the sorting approval workflow.
        trigger_copy_tagging: Whether to include selected operation rows in the report.
        execute_copy_tagging: Whether selected rows should call the AWS CLI instead of staying
            in dry-run status.
        max_copy_operations: Maximum selected operations; ``0`` means no explicit limit.
        endpoint_url: Optional S3-compatible endpoint URL passed to ``aws s3api``.
        aws_cli: Optional AWS CLI executable path. ``MAP_AWS_CLI`` or ``aws`` is used when
            omitted.
        runner: Optional command runner used by tests or callers that need command injection.

    Returns:
        Report payload containing trigger flags, operation rows, and summary counts for
        approved, selected, copied, dry-run, failed, and skipped operations.
    """

    operations = [
        (candidate, operation)
        for candidate in approval_plan.get("approval_candidates", [])
        if (candidate.get("approval") or {}).get("status") == "approved"
        for operation in candidate.get("copy_operations", [])
    ]
    return s3_operation_report(
        operations,
        spec=S3OperationReportSpec(
            total_count_key="approved_operation_count",
            trigger_key="trigger_copy_tagging",
            trigger=trigger_copy_tagging,
            execute_key="execute_copy_tagging",
            execute=execute_copy_tagging,
            max_operations=max_copy_operations,
            success_status="copied",
        ),
        build_result=lambda pair: _copy_result(
            pair[0],
            pair[1],
            execute=execute_copy_tagging,
            endpoint_url=endpoint_url,
            aws_cli=aws_cli,
            runner=runner,
        ),
    )


def run_rollback_request(
    rollback_plan: Mapping[str, Any],
    *,
    trigger_rollback: bool,
    execute_rollback: bool,
    max_rollback_operations: int = 0,
    endpoint_url: str | None = None,
    aws_cli: str | None = None,
    runner: CommandRunner | None = None,
) -> dict[str, Any]:
    """Build a rollback report from approved destination-copy operations.

    Rollback only deletes destination copies from a rollback manifest and never deletes source
    objects. As with copy/tagging, trigger and execute flags are separate so operators can
    review a dry-run report before enabling destructive destination-copy deletion.

    Args:
        rollback_plan: Rollback manifest produced from an approval plan.
        trigger_rollback: Whether to include selected rollback rows in the report.
        execute_rollback: Whether selected rows should call the AWS CLI instead of staying in
            dry-run status.
        max_rollback_operations: Maximum selected operations; ``0`` means no explicit limit.
        endpoint_url: Optional S3-compatible endpoint URL passed to ``aws s3api``.
        aws_cli: Optional AWS CLI executable path. ``MAP_AWS_CLI`` or ``aws`` is used when
            omitted.
        runner: Optional command runner used by tests or callers that need command injection.

    Returns:
        Report payload containing trigger flags, operation rows, and summary counts for
        available, selected, deleted, dry-run, failed, and skipped rollback operations.
    """

    operations = list(rollback_plan.get("rollback_operations", []))
    return s3_operation_report(
        operations,
        spec=S3OperationReportSpec(
            total_count_key="rollback_operation_count",
            trigger_key="trigger_rollback",
            trigger=trigger_rollback,
            execute_key="execute_rollback",
            execute=execute_rollback,
            max_operations=max_rollback_operations,
            success_status="deleted",
        ),
        build_result=lambda operation: _rollback_result(
            operation,
            execute=execute_rollback,
            endpoint_url=endpoint_url,
            aws_cli=aws_cli,
            runner=runner,
        ),
    )


def _copy_result(
    candidate: Mapping[str, Any],
    operation: Mapping[str, Any],
    *,
    execute: bool,
    endpoint_url: str | None,
    aws_cli: str | None,
    runner: CommandRunner | None,
) -> dict[str, Any]:
    """Return one copy/tagging result row, executing the operation when requested.

    Args:
        candidate: Approved candidate that owns the destination bucket and set metadata.
        operation: Copy operation from the approval manifest.
        execute: Whether to call the AWS CLI or leave the row in dry-run status.
        endpoint_url: Optional S3-compatible endpoint URL.
        aws_cli: Optional AWS CLI executable path.
        runner: Optional command runner for tests or custom execution environments.

    Returns:
        Result row with ``dry_run``, ``copied``, or ``failed`` status. Exceptions from the
        execution helper are captured as ``failed`` rows with an ``error`` string.
    """

    result = {
        "set_id": candidate.get("set_id"),
        "source_key": operation.get("source_key"),
        "destination_key": operation.get("destination_key"),
        "status": "dry_run",
    }
    if not execute:
        return result
    try:
        _execute_copy(operation, candidate, endpoint_url, aws_cli, runner)
    except Exception as exc:  # pragma: no cover - exercised through tests with runner stubs.
        return {**result, "status": "failed", "error": str(exc)}
    return {**result, "status": "copied"}


def _rollback_result(
    operation: Mapping[str, Any],
    *,
    execute: bool,
    endpoint_url: str | None,
    aws_cli: str | None,
    runner: CommandRunner | None,
) -> dict[str, Any]:
    """Return one rollback result row, executing destination deletion when requested.

    Args:
        operation: Rollback operation from the rollback manifest.
        execute: Whether to call the AWS CLI or leave the row in dry-run status.
        endpoint_url: Optional S3-compatible endpoint URL.
        aws_cli: Optional AWS CLI executable path.
        runner: Optional command runner for tests or custom execution environments.

    Returns:
        Result row with ``dry_run``, ``deleted``, or ``failed`` status. Exceptions from the
        execution helper are captured as ``failed`` rows with an ``error`` string.
    """

    result = {
        "set_id": operation.get("set_id"),
        "source_key": operation.get("source_key"),
        "destination_key": operation.get("destination_key"),
        "status": "dry_run",
    }
    if not execute:
        return result
    try:
        _execute_rollback(operation, endpoint_url, aws_cli, runner)
    except Exception as exc:  # pragma: no cover - exercised through tests with runner stubs.
        return {**result, "status": "failed", "error": str(exc)}
    return {**result, "status": "deleted"}


def _execute_copy(
    operation: Mapping[str, Any],
    candidate: Mapping[str, Any],
    endpoint_url: str | None,
    aws_cli: str | None,
    runner: CommandRunner | None,
) -> None:
    """Execute one guarded S3 copy/tagging operation.

    The helper verifies the source object and expected ETag, refuses to overwrite an existing
    destination object, and then performs a tagged ``copy-object`` request.

    Args:
        operation: Copy operation with source key, destination key, expected source ETag, and
            optional tag mapping.
        candidate: Approval candidate containing the destination bucket.
        endpoint_url: Optional S3-compatible endpoint URL.
        aws_cli: Optional AWS CLI executable path.
        runner: Optional command runner for tests or custom execution environments.

    Raises:
        RuntimeError: If source preflight or copy execution returns a nonzero status.
        ValueError: If the live source ETag does not match the approval manifest.
        FileExistsError: If the destination object already exists.
        json.JSONDecodeError: If the source ``head-object`` response is not valid JSON.
        OSError: If the command runner cannot launch the AWS CLI.
    """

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


def _execute_rollback(
    operation: Mapping[str, Any],
    endpoint_url: str | None,
    aws_cli: str | None,
    runner: CommandRunner | None,
) -> None:
    """Execute one guarded rollback destination-delete operation.

    The helper verifies that the source object still matches the recorded ETag, verifies that
    the destination copy exists, and then deletes only the destination copy.

    Args:
        operation: Rollback operation with destination URI/key, source key, and expected source
            ETag.
        endpoint_url: Optional S3-compatible endpoint URL.
        aws_cli: Optional AWS CLI executable path.
        runner: Optional command runner for tests or custom execution environments.

    Raises:
        ValueError: If the rollback operation is missing destination data or the source ETag
            does not match the rollback manifest.
        RuntimeError: If source preflight or destination deletion returns a nonzero status.
        FileNotFoundError: If the destination copy does not exist.
        json.JSONDecodeError: If the source ``head-object`` response is not valid JSON.
        OSError: If the command runner cannot launch the AWS CLI.
    """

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
    """Return the bucket component from an S3 URI.

    Args:
        uri: URI in ``s3://bucket/key`` form.

    Returns:
        Bucket name, or an empty string when the URI is not an S3 URI.
    """

    if not uri.startswith("s3://"):
        return ""
    return uri.removeprefix("s3://").split("/", 1)[0]


def _run_command(args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    """Run an AWS CLI command and capture text output.

    Args:
        args: Command argument vector to execute.

    Returns:
        Completed process with stdout and stderr captured as text.

    Raises:
        OSError: If the executable cannot be launched.
    """

    return subprocess.run(
        list(args),
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
