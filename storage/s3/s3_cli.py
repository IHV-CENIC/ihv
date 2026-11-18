"""Build and execute AWS CLI commands for repository S3 workflows.

This module owns executable selection, endpoint arguments, captured text/byte execution, JSON
response validation, and paginated raw-object listing. Consumers retain their domain-specific
filtering, retry, and object-adaptation policies.
"""

from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Callable, Sequence
from typing import Any, TypeAlias

AwsCliTextResult: TypeAlias = subprocess.CompletedProcess[str]
"""Completed text-mode result returned by an AWS CLI invocation."""

AwsCliBytesResult: TypeAlias = subprocess.CompletedProcess[bytes]
"""Completed byte-mode result returned by an AWS CLI invocation."""

AwsCliTextRunner: TypeAlias = Callable[[Sequence[str]], AwsCliTextResult]
"""Callable contract for an AWS CLI command runner used by guarded actions."""


def aws_cli_base(
    endpoint_url: str | None,
    *,
    executable: str | None = None,
    profile: str | None = None,
) -> list[str]:
    """Build the base AWS CLI command for a configured endpoint.

    Args:
        endpoint_url: Optional S3-compatible endpoint override.
        executable: Optional explicit AWS CLI path or name. ``MAP_AWS_CLI`` remains the
            environment fallback.
        profile: Optional AWS CLI profile name.

    Returns:
        The configured executable followed by any endpoint arguments.
    """
    command = [executable or os.environ.get("MAP_AWS_CLI") or "aws"]
    if profile:
        command.extend(["--profile", profile])
    if endpoint_url:
        command.extend(["--endpoint-url", endpoint_url])
    return command


def run_aws_cli(command: Sequence[str]) -> AwsCliTextResult:
    """Run an AWS CLI command with decoded, captured standard streams.

    This helper deliberately does not raise for a nonzero exit status. Callers that do not use
    :func:`aws_cli_json` retain responsibility for operation-specific retry and error policy.

    Args:
        command: Fully constructed AWS CLI argument vector.

    Returns:
        The completed process result with text ``stdout`` and ``stderr``.
    """
    return subprocess.run(list(command), check=False, capture_output=True, text=True)


def run_aws_cli_bytes(command: Sequence[str]) -> AwsCliBytesResult:
    """Run an AWS CLI command with captured byte streams.

    Args:
        command: Fully constructed AWS CLI argument vector.

    Returns:
        The completed process result with byte ``stdout`` and ``stderr``.
    """
    return subprocess.run(list(command), check=False, capture_output=True)


def aws_cli_json(command: Sequence[str]) -> dict[str, Any]:
    """Run an AWS CLI command and return its object-shaped JSON response.

    Args:
        command: Fully constructed AWS CLI argument vector.

    Returns:
        Decoded JSON object from standard output.

    Raises:
        RuntimeError: If execution fails, the command exits unsuccessfully, or its output is
            invalid or not object-shaped JSON.
    """
    try:
        result = run_aws_cli(command)
    except OSError as exc:
        raise RuntimeError(f"Failed to execute AWS CLI: {exc}") from exc
    if result.returncode != 0:
        message = result.stderr.strip() or result.stdout.strip() or "unknown aws cli failure"
        raise RuntimeError(message)
    try:
        payload = json.loads(result.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Failed to decode AWS CLI JSON output: {exc}") from exc
    if not isinstance(payload, dict):
        raise RuntimeError("AWS CLI JSON output was not an object")
    return payload


def list_s3_objects(
    bucket: str,
    prefix: str,
    endpoint_url: str | None = None,
    *,
    executable: str | None = None,
    profile: str | None = None,
    global_options: Sequence[str] = (),
) -> list[dict[str, Any]]:
    """List every raw S3 object dictionary under a prefix.

    Args:
        bucket: Bucket to scan.
        prefix: Prefix to pass to ``list-objects-v2``.
        endpoint_url: Optional S3-compatible endpoint override.
        executable: Optional explicit AWS CLI path or name.
        profile: Optional AWS CLI profile name.
        global_options: Additional AWS CLI global options required by the consumer runtime.

    Returns:
        Raw object dictionaries from every valid AWS CLI pagination page. Consumer-specific
        placeholder and media filtering is intentionally outside this transport owner.
    """
    objects: list[dict[str, Any]] = []
    continuation_token: str | None = None
    while True:
        command = aws_cli_base(
            endpoint_url,
            executable=executable,
            profile=profile,
        )
        command.extend(global_options)
        command.extend(["s3api", "list-objects-v2", "--bucket", bucket])
        if prefix:
            command.extend(["--prefix", prefix])
        if continuation_token:
            command.extend(["--continuation-token", continuation_token])

        payload = aws_cli_json(command)
        contents = payload.get("Contents")
        if isinstance(contents, list):
            objects.extend(item for item in contents if isinstance(item, dict))
        if not payload.get("IsTruncated"):
            return objects
        token = payload.get("NextContinuationToken")
        continuation_token = str(token) if token is not None else None
        if not continuation_token:
            return objects


__all__ = [
    "AwsCliTextRunner",
    "aws_cli_base",
    "aws_cli_json",
    "list_s3_objects",
    "run_aws_cli",
    "run_aws_cli_bytes",
]
