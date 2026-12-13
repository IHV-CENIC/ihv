"""Persist and publish ingestion report artifacts through the AWS CLI.

This module owns S3 JSON transfer, same-parent batch downloads, final report publication,
endpoint configuration, and bounded retry policy. Generic local/S3 location dispatch and
best-effort cache behavior remain in :mod:`ingestion.storage.report_artifacts`.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import time
from typing import Any, Mapping

import common.s3.cli as _s3_cli
from common.io.json_helpers import load_json_object, write_json
from common.s3.uri import is_s3_uri as _is_s3_uri
from common.s3.uri import parse_s3_uri as _parse_s3_uri
from common.s3.uri import s3_uri as _s3_uri


AWS_CLI_RETRY_ATTEMPTS = 3
AWS_CLI_RETRY_DELAY_SECONDS = 2.0


def write_json_report(uri: str, report: Mapping[str, Any]) -> None:
    """Write a stable JSON payload to an S3 URI through the configured AWS CLI.

    Args:
        uri: Destination S3 URI.
        report: JSON-serializable report payload to upload.

    Raises:
        OSError: If the temporary JSON payload cannot be written.
        RuntimeError: If every configured AWS CLI attempt fails.
    """

    with tempfile.TemporaryDirectory(prefix="map-dagster-json-") as tmpdir:
        path = Path(tmpdir) / "payload.json"
        write_json(path, report, create_parents=True, sort_keys=True)
        _run_aws([*_s3_cli.aws_cli_base(_s3_endpoint_url()), "s3", "cp", str(path), uri])


def read_json_report(uri: str) -> dict[str, Any]:
    """Read and decode one JSON payload from S3 through the configured AWS CLI.

    Args:
        uri: Source S3 URI.

    Returns:
        The decoded JSON report payload.

    Raises:
        RuntimeError: If every configured AWS CLI attempt fails.
        json.JSONDecodeError: If the downloaded object is not valid JSON.
    """

    proc = _run_aws([*_s3_cli.aws_cli_base(_s3_endpoint_url()), "s3", "cp", uri, "-"])
    payload = json.loads(proc.stdout or "{}")
    return dict(payload) if isinstance(payload, Mapping) else payload


def read_json_reports(locations: list[str]) -> list[dict[str, Any]]:
    """Read S3 reports in order, using one filtered download for a shared parent prefix.

    Args:
        locations: S3 report URIs in requested output order.

    Returns:
        Decoded report payloads in the requested order.

    Raises:
        ValueError: If any location is not an S3 URI or omits its object key.
        RuntimeError: If every configured AWS CLI attempt fails.
        OSError: If a downloaded object cannot be read.
        json.JSONDecodeError: If a downloaded object is not valid JSON.
    """

    invalid_location = next(
        (location for location in locations if not _is_s3_uri(location)),
        None,
    )
    if invalid_location is not None:
        raise ValueError(f"S3 report location must be an S3 URI: {invalid_location}")
    missing_key = next((uri for uri in locations if not _parse_s3_uri(uri)[1]), None)
    if missing_key is not None:
        raise ValueError(f"S3 report URI must include bucket and key: {missing_key}")
    batched = _read_json_reports_from_one_parent(locations) if len(locations) > 1 else None
    if batched is not None:
        return batched
    return [read_json_report(location) for location in locations]


def publish_local_artifacts_to_s3(
    artifacts: Mapping[str, str | Path],
    destination_root: str | Path | None,
) -> dict[str, str]:
    """Copy local final artifacts into one S3 root and return their published URIs.

    Args:
        artifacts: Artifact names mapped to local paths or already-published S3 URIs.
        destination_root: Destination ``s3://`` root. An empty value disables publication.

    Returns:
        Artifact names mapped to their S3 URIs. Empty or missing artifact locations are
        omitted.

    Raises:
        ValueError: If a nonempty destination root is not an S3 URI.
        RuntimeError: If an AWS CLI copy command fails after the configured retries.
    """

    root = str(destination_root or "").rstrip("/")
    if not root:
        return {}
    if not _is_s3_uri(root):
        raise ValueError(f"final report root must be an S3 URI: {root}")
    published: dict[str, str] = {}
    for name, artifact in artifacts.items():
        location = str(artifact)
        if not location:
            continue
        if _is_s3_uri(location):
            published[name] = location
            continue
        source = Path(location)
        destination = f"{root}/{source.name}"
        _run_aws(
            [
                *_s3_cli.aws_cli_base(_s3_endpoint_url()),
                "s3",
                "cp",
                str(source),
                destination,
                "--only-show-errors",
            ]
        )
        published[name] = destination
    return published


def _read_json_reports_from_one_parent(
    locations: list[str],
) -> list[dict[str, Any]] | None:
    """Batch-read reports that share one S3 parent prefix.

    The copy excludes every object first and then includes only the requested names, so other
    objects and subfolders under the parent stay in S3.

    Args:
        locations: S3 report URIs to retrieve.

    Returns:
        Decoded payloads in requested order, or ``None`` when the URIs do not share one bucket
        and parent prefix.

    Raises:
        OSError: If a downloaded object cannot be read.
        ValueError: If a downloaded payload is not an object.
        RuntimeError: If every configured AWS CLI attempt fails.
        json.JSONDecodeError: If a downloaded object is not valid JSON.
    """

    parsed = [_parse_s3_uri(location) for location in locations]
    buckets = {bucket for bucket, _key in parsed}
    parent_keys = {key.rsplit("/", 1)[0] for _bucket, key in parsed if "/" in key}
    if len(buckets) != 1 or len(parent_keys) != 1:
        return None
    bucket = next(iter(buckets))
    parent_key = next(iter(parent_keys))
    with tempfile.TemporaryDirectory(prefix="map-dagster-s3-json-") as tmpdir:
        parent_uri = _s3_uri(bucket, f"{parent_key}/")
        names = sorted({Path(key).name for _bucket, key in parsed})
        _run_aws(
            [
                *_s3_cli.aws_cli_base(_s3_endpoint_url()),
                "s3",
                "cp",
                "--recursive",
                parent_uri,
                tmpdir,
                "--exclude",
                "*",
                *(arg for name in names for arg in ("--include", name)),
                "--only-show-errors",
            ]
        )
        payloads: list[dict[str, Any]] = []
        for _bucket, key in parsed:
            path = Path(tmpdir) / Path(key).name
            payloads.append(load_json_object(path))
        return payloads


def _s3_endpoint_url() -> str | None:
    """Return the canonical ``S3_ENDPOINT_URL`` for artifact operations.

    Returns:
        The configured endpoint override, or ``None`` for the AWS CLI default.
    """

    return os.environ.get("S3_ENDPOINT_URL")


def _run_aws(command: list[str]) -> _s3_cli.AwsCliTextResult:
    """Run one AWS CLI command and retry transient failures.

    Args:
        command: Fully assembled AWS CLI command.

    Returns:
        Successful decoded AWS CLI result.

    Raises:
        RuntimeError: If every configured command attempt fails.
    """

    last_message = ""
    for attempt in range(1, AWS_CLI_RETRY_ATTEMPTS + 1):
        proc = _s3_cli.run_aws_cli(command)
        if proc.returncode == 0:
            return proc
        last_message = (proc.stderr or proc.stdout or "").strip()
        if attempt < AWS_CLI_RETRY_ATTEMPTS:
            time.sleep(AWS_CLI_RETRY_DELAY_SECONDS * attempt)
    raise RuntimeError(last_message or f"AWS CLI command failed: {' '.join(command)}")


__all__ = [
    "publish_local_artifacts_to_s3",
    "read_json_report",
    "read_json_reports",
    "write_json_report",
]
