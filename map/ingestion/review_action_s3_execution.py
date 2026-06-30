"""Runtime dispatcher for guarded S3 review actions."""

from __future__ import annotations

import os
from typing import Mapping

from map.ingestion.review_action_cli_s3 import (
    CommandRunner,
    execute_copy_operation_cli_s3,
    execute_rollback_operation_cli_s3,
    execute_source_delete_cli_s3,
)
from map.ingestion.review_action_python_s3 import (
    execute_copy_operation_python_s3,
    execute_source_delete_python_s3,
)
from map.ingestion.review_action_s3_destinations import operation_size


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
            return execute_copy_operation_python_s3(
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
    return execute_copy_operation_cli_s3(
        operation,
        candidate,
        endpoint_url,
        aws_cli,
        runner,
    )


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
            return execute_source_delete_python_s3(
                bucket,
                source_key,
                expected_etag,
                endpoint_url,
            )
        except ModuleNotFoundError:
            pass
    return execute_source_delete_cli_s3(
        operation,
        candidate,
        endpoint_url,
        aws_cli,
        runner,
    )


def execute_rollback_operation(
    operation: Mapping[str, object],
    endpoint_url: str | None,
    aws_cli: str | None,
    runner: CommandRunner | None,
) -> None:
    """Execute one guarded rollback destination-delete operation."""

    execute_rollback_operation_cli_s3(operation, endpoint_url, aws_cli, runner)


def _prefer_python_s3_runtime() -> bool:
    """Return whether copy execution should use the Python S3 client instead of AWS CLI."""

    return os.environ.get("MAP_REVIEW_ACTION_S3_RUNTIME", "boto3").lower() != "cli"


__all__ = [
    "CommandRunner",
    "execute_copy_operation",
    "execute_source_delete_operation",
    "execute_rollback_operation",
]
