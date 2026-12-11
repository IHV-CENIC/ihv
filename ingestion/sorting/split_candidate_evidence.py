"""Order GPS evidence and capture groups for split-candidate detection."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any

from ingestion.contracts.filename_metadata import (
    file_order_key as _filename_file_order_key,
    filename_metadata_timestamp as _filename_metadata_timestamp,
)
from ingestion.contracts.metadata_file_contracts import PRIMARY_MEDIA_KINDS
from ingestion.spatial.spatial_kml import Coordinate
from ingestion.spatial.spatial_points import valid_lon_lat_point
from common.io.json_helpers import mapping_or_empty as _mapping

SEQUENCE_RE = re.compile(r"_(?P<sequence>\d{4})(?:_|$)")


@dataclass(frozen=True)
class GpsEvidence:
    """One ordered GPS coordinate used by split-candidate block-section detection."""

    point: Coordinate
    relative_path: str
    source: str


@dataclass(frozen=True)
class CaptureGroup:
    """One primary media capture and its sibling file count."""

    primary_relative_path: str
    primary_timestamp: str
    media_file_count: int


def ordered_gps_evidence(files: Sequence[Mapping[str, Any]]) -> list[GpsEvidence]:
    """Return ordered GPS points, preferring sidecar metadata over embedded metadata.

    Args:
        files: Report files containing parsed filename and optional GPS metadata.

    Returns:
        Valid GPS evidence in canonical filename order from the preferred available source.
    """

    sidecar = _metadata_gps_evidence(files, "sidecar_gps_metadata", "sidecar_gps")
    if sidecar:
        return sidecar
    return _metadata_gps_evidence(files, "embedded_gps_metadata", "embedded_gps")


def capture_groups_by_evidence_index(
    files: Sequence[Mapping[str, Any]],
    evidence_count: int,
) -> dict[int, CaptureGroup]:
    """Return capture groups keyed by GPS evidence index when counts align exactly.

    Args:
        files: Report files to group into primary media captures.
        evidence_count: Number of ordered GPS samples that must match the capture count.

    Returns:
        Capture groups keyed by evidence index, or an empty mapping when the counts differ.
    """

    groups = _ordered_capture_groups(files)
    if len(groups) != evidence_count:
        return {}
    return {index: group for index, group in enumerate(groups)}


def _metadata_gps_evidence(
    files: Sequence[Mapping[str, Any]],
    metadata_key: str,
    source: str,
) -> list[GpsEvidence]:
    """Collect valid GPS points from one metadata payload field.

    Args:
        files: Report files to traverse in canonical filename order.
        metadata_key: File-record field containing GPS metadata.
        source: Evidence-source label recorded on each accepted point.

    Returns:
        Valid ordered GPS evidence from the selected metadata field.
    """

    evidence: list[GpsEvidence] = []
    for item in sorted(files, key=_filename_file_order_key):
        metadata = item.get(metadata_key)
        if not isinstance(metadata, Mapping):
            continue
        relative_path = str(item.get("relative_path") or "")
        for point in metadata.get("points") or []:
            parsed = _coerce_point(point)
            if parsed is not None:
                evidence.append(GpsEvidence(parsed, relative_path, source))
    return evidence


def _coerce_point(value: Any) -> Coordinate | None:
    """Return one valid ``(lon, lat)`` coordinate pair from a metadata value."""

    if not isinstance(value, Sequence) or isinstance(value, str) or len(value) < 2:
        return None
    try:
        return valid_lon_lat_point(value[0], value[1])
    except (TypeError, ValueError):
        return None


def _ordered_capture_groups(files: Sequence[Mapping[str, Any]]) -> list[CaptureGroup]:
    """Return primary media capture groups in filename order.

    Args:
        files: Report files containing media role, kind, path, and filename metadata.

    Returns:
        Primary capture records with sibling counts in canonical filename order.
    """

    grouped: dict[str, list[Mapping[str, Any]]] = {}
    for item in files:
        if str(item.get("role") or "") != "media":
            continue
        if str(item.get("media_kind") or "") not in PRIMARY_MEDIA_KINDS:
            continue
        key = _capture_group_key(item)
        grouped.setdefault(key, []).append(item)

    capture_groups = []
    for group in grouped.values():
        ordered = sorted(group, key=_filename_file_order_key)
        primary = _primary_media_record(ordered)
        capture_groups.append(
            (
                _filename_file_order_key(primary),
                CaptureGroup(
                    primary_relative_path=str(primary.get("relative_path") or ""),
                    primary_timestamp=_filename_metadata_timestamp(
                        primary.get("filename_metadata")
                    ),
                    media_file_count=len(ordered),
                ),
            )
        )
    return [group for _key, group in sorted(capture_groups, key=lambda item: item[0])]


def _capture_group_key(item: Mapping[str, Any]) -> str:
    """Return the grouping key for one media sibling capture."""

    file_name = str(item.get("file_name") or Path(str(item.get("relative_path") or "")).name)
    metadata = _mapping(item.get("filename_metadata"))
    sequence = ""
    match = SEQUENCE_RE.search(file_name)
    if match:
        sequence = match.group("sequence")
    if sequence and metadata.get("date_token"):
        return f"{metadata.get('date_token')}:{sequence}"
    if sequence:
        return f"sequence:{sequence}"
    return str(Path(file_name).with_suffix(""))


def _primary_media_record(files: Sequence[Mapping[str, Any]]) -> Mapping[str, Any]:
    """Return the media file that represents a capture group."""

    for item in files:
        if str(item.get("media_kind") or "") == "image":
            return item
    return files[0]


__all__ = [
    "CaptureGroup",
    "GpsEvidence",
    "capture_groups_by_evidence_index",
    "ordered_gps_evidence",
]
