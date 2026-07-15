"""Temporary S3 materialization for opt-in external metadata extraction."""

from __future__ import annotations

from pathlib import Path
import subprocess

from map.ingestion.s3_inventory import _aws_cli_base


def download_s3_object(
    bucket: str,
    key: str,
    destination: Path,
    endpoint_url: str | None,
) -> None:
    """Download one S3 object to a caller-owned temporary path.

    Raises:
        OSError: If the configured AWS CLI cannot retrieve the object.
    """

    destination.parent.mkdir(parents=True, exist_ok=True)
    command = _aws_cli_base(endpoint_url)
    command.extend(["s3", "cp", f"s3://{bucket}/{key}", str(destination)])
    completed = subprocess.run(command, check=False, capture_output=True, text=True)
    if completed.returncode == 0:
        return
    detail = (completed.stderr or completed.stdout or "S3 download failed").strip()
    raise OSError(detail)


__all__ = ["download_s3_object"]
