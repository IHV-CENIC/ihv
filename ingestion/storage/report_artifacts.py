"""Dispatch local or S3-backed report artifact persistence.

Dagster report coordinators and the intake and sorting set-report caches use this module for
artifact-location normalization, local JSON persistence, remote dispatch, and best-effort
optional cache behavior. S3 transfer, publication, endpoint, and retry mechanics belong to
:mod:`ingestion.storage.s3_report_artifacts`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

import ingestion.storage.s3_report_artifacts as _artifact_s3
from common.io.json_helpers import load_json_object, write_json
from storage.s3.s3_uri import is_s3_uri as _is_s3_uri

ArtifactLocation = str | Path


def write_json_report(location: ArtifactLocation, report: Mapping[str, Any]) -> None:
    """Write one report payload as stable JSON to a local path or S3 URI.

    Args:
        location: Local file path or ``s3://`` URI for the report.
        report: JSON-serializable report payload to persist.

    Raises:
        OSError: If the local payload cannot be written.
        RuntimeError: If S3 transport exhausts its retry policy.
    """

    if _is_s3_uri(location):
        _artifact_s3.write_json_report(str(location), report)
        return
    write_json(Path(location), report, create_parents=True, sort_keys=True)


def read_json_report(location: ArtifactLocation) -> dict[str, Any]:
    """Read one JSON report from a local path or S3 URI.

    Args:
        location: Local file path or ``s3://`` URI for the report.

    Returns:
        The decoded report payload.

    Raises:
        OSError: If the local payload cannot be read.
        RuntimeError: If S3 transport exhausts its retry policy.
        json.JSONDecodeError: If the stored payload is not valid JSON.
        ValueError: If a local payload is not an object.
    """

    if _is_s3_uri(location):
        return _artifact_s3.read_json_report(str(location))
    return load_json_object(Path(location))


def read_json_reports(locations: list[str]) -> list[dict[str, Any]]:
    """Read multiple report payloads, batching a shared S3 parent when possible.

    Args:
        locations: Report locations in the order their decoded payloads should be returned.

    Returns:
        Decoded report payloads in the requested order.

    Raises:
        OSError: If a local or downloaded payload cannot be read.
        RuntimeError: If S3 transport exhausts its retry policy.
        ValueError: If an S3 report URI omits its object key or a local payload is not an
            object.
        json.JSONDecodeError: If a stored payload is not valid JSON.
    """

    if not locations:
        return []
    if all(_is_s3_uri(location) for location in locations):
        return _artifact_s3.read_json_reports(locations)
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
    except (OSError, RuntimeError, ValueError):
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


__all__ = [
    "ArtifactLocation",
    "join_artifact_uri",
    "read_json_report",
    "read_json_reports",
    "read_optional_json_report",
    "write_json_report",
    "write_optional_json_report",
]
