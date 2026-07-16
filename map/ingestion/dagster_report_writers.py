"""Shared report-writing helpers for map Dagster payload builders."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
from typing import Any, Mapping

import map.ingestion.s3_cli as _s3_cli
from scripts.json_helpers import write_json

ArtifactLocation = str | Path
AWS_CLI_RETRY_ATTEMPTS = 3
AWS_CLI_RETRY_DELAY_SECONDS = 2.0


def positive_int_or_none(value: Any) -> int | None:
    """Convert a Dagster integer config value where zero means unbounded."""

    count = int(value or 0)
    return count if count > 0 else None


def write_configured_report(
    config: Mapping[str, Any],
    output_path_key: str,
    report: dict[str, Any],
) -> tuple[ArtifactLocation, dict[str, Any]]:
    """Write one report to its configured output path and return the stable pair."""

    location = str(config[output_path_key])
    if is_s3_uri(location):
        write_json_report(location, report)
        return location, report
    path = Path(location)
    write_json_report(path, report)
    return path, report


def write_json_report(location: ArtifactLocation, report: Mapping[str, Any]) -> None:
    """Write one report payload as stable JSON, creating parent directories."""

    if is_s3_uri(location):
        _write_s3_json_report(str(location), report)
        return
    write_json(Path(location), report, create_parents=True, sort_keys=True)


def read_json_report(location: ArtifactLocation) -> dict[str, Any]:
    """Read one JSON report from a local path or S3 URI."""

    if is_s3_uri(location):
        return _read_s3_json_report(str(location))
    payload = json.loads(Path(location).read_text(encoding="utf-8"))
    return dict(payload) if isinstance(payload, Mapping) else payload


def read_json_reports(locations: list[str]) -> list[dict[str, Any]]:
    """Read multiple JSON reports, batching same-prefix S3 downloads when possible."""

    if not locations:
        return []
    if all(is_s3_uri(location) for location in locations):
        batched = _read_s3_json_reports_from_one_parent(locations)
        if batched is not None:
            return batched
    return [read_json_report(location) for location in locations]


def partial_report_artifact_path(
    partial_output_root: str | Path,
    run_id: str,
    relative_set_path: str,
) -> ArtifactLocation:
    """Return the shared artifact path for one per-set partial report.

    Args:
        partial_output_root: Local path or S3 URI where run partials are stored.
        run_id: Dagster run ID used to isolate one fan-out run.
        relative_set_path: Source set path emitted as the dynamic mapping value.

    Returns:
        A local path or S3 URI for the per-set JSON partial report.
    """

    return join_artifact_uri(
        str(partial_output_root),
        run_id,
        f"{set_mapping_key(relative_set_path)}.json",
    )


def set_mapping_key(relative_set_path: str) -> str:
    """Return a stable Dagster dynamic mapping key for one media set path.

    Args:
        relative_set_path: S3-relative set path to encode for Dagster fan-out.

    Returns:
        A slugged key with a short digest so similar paths remain distinct.
    """

    slug = re.sub(r"[^A-Za-z0-9_]+", "_", relative_set_path.strip("/")).strip("_")
    digest = hashlib.sha1(relative_set_path.encode("utf-8")).hexdigest()[:10]
    return f"set_{slug[:80]}_{digest}"


def publish_local_artifacts_to_s3(
    artifacts: Mapping[str, ArtifactLocation],
    destination_root: str | Path | None,
) -> dict[str, str]:
    """Copy local final artifacts into one S3 root and return uploaded URIs."""

    root = str(destination_root or "").rstrip("/")
    if not root:
        return {}
    if not is_s3_uri(root):
        raise ValueError(f"final report root must be an S3 URI: {root}")
    published: dict[str, str] = {}
    for name, artifact in artifacts.items():
        location = str(artifact)
        if not location:
            continue
        if is_s3_uri(location):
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
    """Join path parts under a local root or S3 URI root."""

    root_text = str(root).rstrip("/")
    clean_parts = [str(part).strip("/") for part in parts if str(part).strip("/")]
    if is_s3_uri(root_text):
        suffix = "/".join(clean_parts)
        return f"{root_text}/{suffix}" if suffix else root_text
    return Path(root_text).joinpath(*clean_parts)


def is_s3_uri(location: ArtifactLocation | None) -> bool:
    """Return whether a location string is an S3 URI."""

    return str(location or "").startswith("s3://")


def _write_s3_json_report(uri: str, report: Mapping[str, Any]) -> None:
    """Write a JSON payload to S3 via the configured AWS CLI."""

    with tempfile.TemporaryDirectory(prefix="map-dagster-json-") as tmpdir:
        path = Path(tmpdir) / "payload.json"
        write_json(path, report, create_parents=True, sort_keys=True)
        _run_aws([*_s3_cli.aws_cli_base(_s3_endpoint_url()), "s3", "cp", str(path), uri])


def _read_s3_json_report(uri: str) -> dict[str, Any]:
    """Read a JSON payload from S3 via the configured AWS CLI."""

    proc = _run_aws(
        [*_s3_cli.aws_cli_base(_s3_endpoint_url()), "s3", "cp", uri, "-"],
        capture_output=True,
    )
    payload = json.loads(proc.stdout or "{}")
    return dict(payload) if isinstance(payload, Mapping) else payload


def _read_s3_json_reports_from_one_parent(
    locations: list[str],
) -> list[dict[str, Any]] | None:
    """Batch-read reports that share the same S3 parent prefix."""

    parsed = [_split_s3_uri(location) for location in locations]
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


def _split_s3_uri(uri: str) -> tuple[str, str]:
    """Return bucket and key from a valid S3 URI."""

    if not is_s3_uri(uri):
        raise ValueError(f"not an S3 URI: {uri}")
    bucket_and_key = uri[len("s3://") :]
    bucket, _, key = bucket_and_key.partition("/")
    if not bucket or not key:
        raise ValueError(f"S3 URI must include bucket and key: {uri}")
    return bucket, key


def _s3_endpoint_url() -> str | None:
    """Return the configured S3 endpoint URL for artifact operations."""

    return os.environ.get("S3_ENDPOINT_URL") or os.environ.get("AWS_ENDPOINT_URL")


def _run_aws(
    command: list[str],
    *,
    capture_output: bool = False,
) -> subprocess.CompletedProcess[str]:
    """Run one AWS CLI command and raise a useful error on failure."""

    should_capture_output = True if not capture_output else capture_output
    last_message = ""
    for attempt in range(1, AWS_CLI_RETRY_ATTEMPTS + 1):
        proc = subprocess.run(
            command,
            check=False,
            capture_output=should_capture_output,
            text=True,
        )
        if proc.returncode == 0:
            return proc
        last_message = (proc.stderr or proc.stdout or "").strip()
        if attempt < AWS_CLI_RETRY_ATTEMPTS:
            time.sleep(AWS_CLI_RETRY_DELAY_SECONDS * attempt)
    raise RuntimeError(last_message or f"AWS CLI command failed: {' '.join(command)}")
