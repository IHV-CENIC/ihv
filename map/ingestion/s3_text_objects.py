"""Bounded S3 text-object loading for ingestion sidecar parsing."""

from __future__ import annotations

import subprocess

import scripts.s3_cli as _s3_cli
from scripts.s3_uri import s3_uri as _s3_uri


def load_s3_text_object(
    bucket: str,
    key: str,
    endpoint_url: str | None,
    max_bytes: int,
) -> str | None:
    """Load a bounded text sidecar object from S3.

    Args:
        bucket: Bucket containing the sidecar object.
        key: Object key to load.
        endpoint_url: Optional S3 endpoint override.
        max_bytes: Maximum byte count to accept before abandoning the load.

    Returns:
        The decoded text payload, or ``None`` when the object cannot be loaded or is too large.
    """

    command = _s3_cli.aws_cli_base(endpoint_url)
    command.extend(["s3", "cp", _s3_uri(bucket, key), "-"])
    proc = subprocess.run(command, check=False, capture_output=True)
    if proc.returncode != 0 or len(proc.stdout) > max_bytes:
        return None
    return proc.stdout.decode("utf-8", errors="replace")
