"""Read, write, and publish local or S3-backed Dagster report artifacts.

Dagster report coordinators and caches use this module for artifact location
normalization, JSON persistence, optional cache transport, S3 transfers, and
retry behavior. Workflow modules keep report assembly and Dagster-specific
configuration separate from this transport boundary.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import time
from typing import Any, Mapping

import map.ingestion.s3_cli as _s3_cli
from map.ingestion.s3_paths import is_s3_uri as _is_s3_uri
from map.ingestion.s3_paths import parse_s3_uri as _parse_s3_uri
from scripts.json_helpers import write_json

ArtifactLocation = str | Path
AWS_CLI_RETRY_ATTEMPTS = 3
AWS_CLI_RETRY_DELAY_SECONDS = 2.0


def write_json_report(location: ArtifactLocation, report: Mapping[str, Any]) -> None:
    """Write one report payload as stable JSON to a local path or S3 URI.

    Args:
        location: Local file path or ``s3://`` URI for the report.
        report: JSON-serializable report payload to persist.
    """

    if _is_s3_uri(location):
        _write_s3_json_report(str(location), report)
        return
    write_json(Path(location), report, create_parents=True, sort_keys=True)


def read_json_report(location: ArtifactLocation) -> dict[str, Any]:
    """Read one JSON report from a local path or S3 URI.

    Args:
        location: Local file path or ``s3://`` URI for the report.

    Returns:
        The decoded report payload.
    """

    if _is_s3_uri(location):
        return _read_s3_json_report(str(location))
    payload = json.loads(Path(location).read_text(encoding="utf-8"))
    return dict(payload) if isinstance(payload, Mapping) else payload


def read_json_reports(locations: list[str]) -> list[dict[str, Any]]:
    """Read multiple report payloads, batching a shared S3 parent when possible.

    Args:
        locations: Report locations in the order their decoded payloads should be returned.

    Returns:
        Decoded report payloads in the requested order.
    """

    if not locations:
        return []
    if all(_is_s3_uri(location) for location in locations):
        batched = _read_s3_json_reports_from_one_parent(locations)
        if batched is not None:
            return batched
    return [read_json_report(location) for location in locations]


def read_optional_json_report(location: ArtifactLocation | None) -> dict[str, Any] | None:
    """Read one cache-style JSON payload without failing its caller on cache unavailability.

    Args:
        location: Optional local path or S3 URI for a cached JSON payload.

    Returns:
        A decoded mapping when the cache entry exists and is readable; otherwise
        ``None`` for disabled, missing, malformed, or unavailable entries.
    """

    if location is None or (not _is_s3_uri(location) and not Path(location).exists()):
        return None
    try:
        payload = read_json_report(location)
    except (OSError, RuntimeError, json.JSONDecodeError):
        return None
    return dict(payload) if isinstance(payload, Mapping) else None


def write_optional_json_report(
    location: ArtifactLocation | None,
    report: Mapping[str, Any],
) -> None:
    """Write one cache-style payload without failing its caller on cache unavailability.

    Args:
        location: Optional local path or S3 URI for a cached JSON payload.
        report: JSON-serializable cache payload to persist.
    """

    if location is None:
        return
    try:
        write_json_report(location, report)
    except (OSError, RuntimeError):
        return


def publish_local_artifacts_to_s3(
    artifacts: Mapping[str, ArtifactLocation],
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
        destination = str(join_artifact_uri(root, source.name))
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


def join_artifact_uri(root: str | Path, *parts: str) -> ArtifactLocation:
    """Join path parts under a local root or S3 URI root.

    Args:
        root: Local filesystem root or ``s3://`` URI root.
        *parts: Optional slash-padded path components to append below ``root``.

    Returns:
        A ``Path`` for local roots or normalized S3 URI for remote roots.
    """

    root_text = str(root).rstrip("/")
    clean_parts = [str(part).strip("/") for part in parts if str(part).strip("/")]
    if _is_s3_uri(root_text):
        suffix = "/".join(clean_parts)
        return f"{root_text}/{suffix}" if suffix else root_text
    return Path(root_text).joinpath(*clean_parts)


def _write_s3_json_report(uri: str, report: Mapping[str, Any]) -> None:
    """Write a JSON payload to S3 through the configured AWS CLI.

    Args:
        uri: Destination S3 URI.
        report: JSON-serializable report payload to upload.
    """

    with tempfile.TemporaryDirectory(prefix="map-dagster-json-") as tmpdir:
        path = Path(tmpdir) / "payload.json"
        write_json(path, report, create_parents=True, sort_keys=True)
        _run_aws([*_s3_cli.aws_cli_base(_s3_endpoint_url()), "s3", "cp", str(path), uri])


def _read_s3_json_report(uri: str) -> dict[str, Any]:
    """Read and decode a JSON payload from S3 through the configured AWS CLI.

    Args:
        uri: Source S3 URI.

    Returns:
        The decoded JSON report payload.
    """

    proc = _run_aws([*_s3_cli.aws_cli_base(_s3_endpoint_url()), "s3", "cp", uri, "-"])
    payload = json.loads(proc.stdout or "{}")
    return dict(payload) if isinstance(payload, Mapping) else payload


def _read_s3_json_reports_from_one_parent(
    locations: list[str],
) -> list[dict[str, Any]] | None:
    """Batch-read reports that share one S3 parent prefix.

    Args:
        locations: S3 report URIs to retrieve.

    Returns:
        Decoded payloads in the requested order, or ``None`` when the URIs do not share one
        bucket and parent prefix.
    """

    parsed = [_parse_s3_uri(location) for location in locations]
    if any(not key for _bucket, key in parsed):
        invalid_location = next(
            location for location, (_bucket, key) in zip(locations, parsed) if not key
        )
        raise ValueError(f"S3 report URI must include bucket and key: {invalid_location}")
    buckets = {bucket for bucket, _key in parsed}
    parent_keys = {key.rsplit("/", 1)[0] for _bucket, key in parsed if "/" in key}
    if len(buckets) != 1 or len(parent_keys) != 1:
        return None
    bucket = next(iter(buckets))
    parent_key = next(iter(parent_keys))
    with tempfile.TemporaryDirectory(prefix="map-dagster-s3-json-") as tmpdir:
        parent_uri = f"s3://{bucket}/{parent_key}/"
        _run_aws(
            [
                *_s3_cli.aws_cli_base(_s3_endpoint_url()),
                "s3",
                "cp",
                "--recursive",
                parent_uri,
                tmpdir,
                "--only-show-errors",
            ]
        )
        payloads: list[dict[str, Any]] = []
        for _bucket, key in parsed:
            path = Path(tmpdir) / Path(key).name
            payload = json.loads(path.read_text(encoding="utf-8"))
            payloads.append(dict(payload) if isinstance(payload, Mapping) else payload)
        return payloads


def _s3_endpoint_url() -> str | None:
    """Return the canonical ``S3_ENDPOINT_URL`` for artifact operations."""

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
    "ArtifactLocation",
    "join_artifact_uri",
    "publish_local_artifacts_to_s3",
    "read_json_report",
    "read_json_reports",
    "read_optional_json_report",
    "write_json_report",
    "write_optional_json_report",
]
