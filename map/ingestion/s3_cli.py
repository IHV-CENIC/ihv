"""Build and execute AWS CLI commands for map-ingestion S3 operations.

Map-ingestion modules use this owner for the executable, endpoint arguments,
and default text-mode execution contract. Callers add operation-specific
arguments and retain responsibility for retries and command-specific errors.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TypeAlias

AwsCliTextResult: TypeAlias = subprocess.CompletedProcess[str]
"""Completed text-mode result returned by an AWS CLI invocation."""

AwsCliTextRunner: TypeAlias = Callable[[Sequence[str]], AwsCliTextResult]
"""Callable contract for an AWS CLI command runner used by guarded actions."""


def aws_cli_base(endpoint_url: str | None) -> list[str]:
    """Build the base AWS CLI command for a configured endpoint.

    Args:
        endpoint_url: Optional S3-compatible endpoint override.

    Returns:
        The executable followed by any required endpoint arguments.
    """

    command = [_aws_cli_executable()]
    if endpoint_url:
        command.extend(["--endpoint-url", endpoint_url])
    return command


def run_aws_cli(command: Sequence[str]) -> AwsCliTextResult:
    """Run an AWS CLI command with decoded, captured standard streams.

    This helper deliberately does not raise for a nonzero exit status. Its
    callers apply the operation-specific retry, fallback, and error policies.

    Args:
        command: Fully constructed AWS CLI argument vector.

    Returns:
        The completed process result with text ``stdout`` and ``stderr``.
    """

    return subprocess.run(list(command), check=False, capture_output=True, text=True)


def _aws_cli_executable() -> str:
    """Return the AWS CLI executable path for local and in-cluster runs."""

    configured = os.environ.get("MAP_AWS_CLI")
    if configured:
        return configured
    dagster_home = os.environ.get("DAGSTER_HOME")
    if dagster_home:
        candidate = Path(dagster_home) / "venv" / "bin" / "aws"
        if candidate.exists():
            return str(candidate)
    virtual_env = os.environ.get("VIRTUAL_ENV")
    if virtual_env:
        candidate = Path(virtual_env) / "bin" / "aws"
        if candidate.exists():
            return str(candidate)
    packaged_candidate = Path("/opt/map-dagster-venv/bin/aws")
    if packaged_candidate.exists():
        return str(packaged_candidate)
    return "aws"


__all__ = ["AwsCliTextRunner", "aws_cli_base", "run_aws_cli"]
