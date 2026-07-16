"""Resolve AWS CLI commands for map-ingestion S3 operations.

All map-ingestion modules that execute the AWS CLI use this owner to select the
same executable and optional endpoint arguments. S3 inventory, artifact, and
temporary-materialization modules add their operation-specific arguments.
"""

from __future__ import annotations

import os
from pathlib import Path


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


__all__ = ["aws_cli_base"]
