"""S3 execution helpers for reviewed map sorting actions."""

from __future__ import annotations

import json
import os
import subprocess
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import quote, urlencode

CommandRunner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]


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
    """Plan or execute approved S3 copy/tagging operations."""

    operations = [
        (candidate, operation)
        for candidate in approval_plan.get("approval_candidates", [])
        if (candidate.get("approval") or {}).get("status") == "approved"
        for operation in candidate.get("copy_operations", [])
    ]
    limit = max_copy_operations if max_copy_operations > 0 else len(operations)
    selected = operations[:limit]
    results = [
        _copy_result(
            candidate,
            operation,
            execute=execute_copy_tagging,
            endpoint_url=endpoint_url,
            aws_cli=aws_cli,
            runner=runner,
        )
        for candidate, operation in selected
        if trigger_copy_tagging
    ]
    return {
        "schema_version": 1,
        "trigger_copy_tagging": trigger_copy_tagging,
        "execute_copy_tagging": execute_copy_tagging,
        "summary": {
            "approved_operation_count": len(operations),
            "selected_operation_count": len(selected) if trigger_copy_tagging else 0,
            "executed_operation_count": sum(
                1 for item in results if item["status"] == "copied"
            ),
            "dry_run_operation_count": sum(
                1 for item in results if item["status"] == "dry_run"
            ),
            "failed_operation_count": sum(1 for item in results if item["status"] == "failed"),
            "skipped_operation_count": len(operations) - len(selected),
        },
        "operations": results,
    }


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
    """Plan or execute deletion of approved destination copies from a rollback manifest."""

    operations = list(rollback_plan.get("rollback_operations", []))
    limit = max_rollback_operations if max_rollback_operations > 0 else len(operations)
    selected = operations[:limit]
    results = [
        _rollback_result(
            operation,
            execute=execute_rollback,
            endpoint_url=endpoint_url,
            aws_cli=aws_cli,
            runner=runner,
        )
        for operation in selected
        if trigger_rollback
    ]
    return {
        "schema_version": 1,
        "trigger_rollback": trigger_rollback,
        "execute_rollback": execute_rollback,
        "summary": {
            "rollback_operation_count": len(operations),
            "selected_operation_count": len(selected) if trigger_rollback else 0,
            "executed_operation_count": sum(
                1 for item in results if item["status"] == "deleted"
            ),
            "dry_run_operation_count": sum(
                1 for item in results if item["status"] == "dry_run"
            ),
            "failed_operation_count": sum(1 for item in results if item["status"] == "failed"),
            "skipped_operation_count": len(operations) - len(selected),
        },
        "operations": results,
    }


def _copy_result(
    candidate: Mapping[str, Any],
    operation: Mapping[str, Any],
    *,
    execute: bool,
    endpoint_url: str | None,
    aws_cli: str | None,
    runner: CommandRunner | None,
) -> dict[str, Any]:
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
    bucket = str((candidate.get("destination") or {}).get("bucket") or "")
    source_key = str(operation.get("source_key") or "")
    destination_key = str(operation.get("destination_key") or "")
    expected_etag = str(operation.get("source_etag") or "").strip('"')
    run = runner or _run_command
    aws = aws_cli or os.environ.get("MAP_AWS_CLI") or "aws"
    endpoint_args = ["--endpoint-url", endpoint_url] if endpoint_url else []
    head = run(
        [
            aws,
            *endpoint_args,
            "s3api",
            "head-object",
            "--bucket",
            bucket,
            "--key",
            source_key,
        ]
    )
    if head.returncode != 0:
        raise RuntimeError(f"source object check failed for {source_key}: {head.stderr}")
    source = json.loads(head.stdout or "{}")
    actual_etag = str(source.get("ETag") or "").strip('"')
    if expected_etag and actual_etag != expected_etag:
        raise ValueError(f"source ETag mismatch for {source_key}")
    destination = run(
        [
            aws,
            *endpoint_args,
            "s3api",
            "head-object",
            "--bucket",
            bucket,
            "--key",
            destination_key,
        ]
    )
    if destination.returncode == 0:
        raise FileExistsError(destination_key)
    tags = urlencode(
        {str(key): str(value) for key, value in dict(operation.get("copy_tags") or {}).items()}
    )
    copied = run(
        [
            aws,
            *endpoint_args,
            "s3api",
            "copy-object",
            "--bucket",
            bucket,
            "--key",
            destination_key,
            "--copy-source",
            quote(f"{bucket}/{source_key}", safe="/"),
            "--tagging-directive",
            "REPLACE",
            "--tagging",
            tags,
        ]
    )
    if copied.returncode != 0:
        raise RuntimeError(f"copy failed for {destination_key}: {copied.stderr}")


def _execute_rollback(
    operation: Mapping[str, Any],
    endpoint_url: str | None,
    aws_cli: str | None,
    runner: CommandRunner | None,
) -> None:
    bucket = _bucket_from_s3_uri(str(operation.get("destination_uri") or ""))
    source_key = str(operation.get("source_key") or "")
    destination_key = str(operation.get("destination_key") or "")
    expected_etag = str(operation.get("source_etag") or "").strip('"')
    run = runner or _run_command
    aws = aws_cli or os.environ.get("MAP_AWS_CLI") or "aws"
    endpoint_args = ["--endpoint-url", endpoint_url] if endpoint_url else []
    if not bucket or not destination_key:
        raise ValueError("rollback operation is missing destination bucket or key")
    source = run(
        [
            aws,
            *endpoint_args,
            "s3api",
            "head-object",
            "--bucket",
            bucket,
            "--key",
            source_key,
        ]
    )
    if source.returncode != 0:
        raise RuntimeError(f"source object check failed for {source_key}: {source.stderr}")
    source_payload = json.loads(source.stdout or "{}")
    actual_etag = str(source_payload.get("ETag") or "").strip('"')
    if expected_etag and actual_etag != expected_etag:
        raise ValueError(f"source ETag mismatch for {source_key}")
    destination = run(
        [
            aws,
            *endpoint_args,
            "s3api",
            "head-object",
            "--bucket",
            bucket,
            "--key",
            destination_key,
        ]
    )
    if destination.returncode != 0:
        raise FileNotFoundError(destination_key)
    deleted = run(
        [
            aws,
            *endpoint_args,
            "s3api",
            "delete-object",
            "--bucket",
            bucket,
            "--key",
            destination_key,
        ]
    )
    if deleted.returncode != 0:
        raise RuntimeError(f"rollback delete failed for {destination_key}: {deleted.stderr}")


def _bucket_from_s3_uri(uri: str) -> str:
    if not uri.startswith("s3://"):
        return ""
    return uri.removeprefix("s3://").split("/", 1)[0]


def _run_command(args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(args),
        check=False,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
