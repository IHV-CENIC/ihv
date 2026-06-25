"""Order GPS evidence and capture groups for split-candidate detection."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any

from map.ingestion.spatial_kml import Coordinate
from map.ingestion.spatial_points import valid_lon_lat_point

MEDIA_KINDS_WITH_SPLIT_FILES = frozenset({"image", "raster", "video"})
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
    """Return ordered GPS points, preferring sidecar metadata over embedded metadata."""

    sidecar = _metadata_gps_evidence(files, "sidecar_gps_metadata", "sidecar_gps")
    if sidecar:
        return sidecar
    return _metadata_gps_evidence(files, "embedded_gps_metadata", "embedded_gps")


def capture_groups_by_evidence_index(
    files: Sequence[Mapping[str, Any]],
    evidence_count: int,
) -> dict[int, CaptureGroup]:
    """Return capture groups keyed by GPS evidence index when counts align exactly."""

    groups = _ordered_capture_groups(files)
    if len(groups) != evidence_count:
        return {}
    return {index: group for index, group in enumerate(groups)}


def _metadata_gps_evidence(
    files: Sequence[Mapping[str, Any]],
    metadata_key: str,
    source: str,
) -> list[GpsEvidence]:
    """Collect valid GPS points from one metadata payload field."""

    evidence: list[GpsEvidence] = []
    for item in sorted(files, key=_file_order_key):
        metadata = item.get(metadata_key)
        if not isinstance(metadata, Mapping):
            continue
        relative_path = str(item.get("relative_path") or "")
        for point in metadata.get("points") or []:
            parsed = _coerce_point(point)
            if parsed is not None:
                evidence.append(GpsEvidence(parsed, relative_path, source))
    return evidence


def _file_order_key(item: Mapping[str, Any]) -> tuple[str, str, int, str]:
    """Return stable ordering keys from filename metadata and source path."""

    filename_metadata = item.get("filename_metadata")
    metadata = filename_metadata if isinstance(filename_metadata, Mapping) else {}
    point_index = _positive_int(metadata.get("point_index"))
    return (
        str(metadata.get("date_token") or ""),
        str(metadata.get("time_token") or ""),
        point_index if point_index > 0 else 0,
        str(item.get("relative_path") or item.get("key") or ""),
    )


def _coerce_point(value: Any) -> Coordinate | None:
    """Return one valid ``(lon, lat)`` coordinate pair from a metadata value."""

    if not isinstance(value, Sequence) or isinstance(value, str) or len(value) < 2:
        return None
    try:
        return valid_lon_lat_point(value[0], value[1])
    except (TypeError, ValueError):
        return None


def _ordered_capture_groups(files: Sequence[Mapping[str, Any]]) -> list[CaptureGroup]:
    """Return primary media capture groups in filename order."""

    grouped: dict[str, list[Mapping[str, Any]]] = {}
    for item in files:
        if str(item.get("role") or "") != "media":
            continue
        if str(item.get("media_kind") or "") not in MEDIA_KINDS_WITH_SPLIT_FILES:
            continue
        key = _capture_group_key(item)
        grouped.setdefault(key, []).append(item)

    capture_groups = []
    for group in grouped.values():
        ordered = sorted(group, key=_file_order_key)
        primary = _primary_media_record(ordered)
        capture_groups.append(
            (
                _file_order_key(primary),
                CaptureGroup(
                    primary_relative_path=str(primary.get("relative_path") or ""),
                    primary_timestamp=_filename_timestamp(primary.get("filename_metadata")),
                    media_file_count=len(ordered),
                ),
            )
        )
    return [group for _key, group in sorted(capture_groups, key=lambda item: item[0])]


def _capture_group_key(item: Mapping[str, Any]) -> str:
    """Return the grouping key for one media sibling capture."""

    file_name = str(item.get("file_name") or Path(str(item.get("relative_path") or "")).name)
    metadata = item.get("filename_metadata")
    metadata = metadata if isinstance(metadata, Mapping) else {}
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


def _filename_timestamp(metadata: Any) -> str:
    """Render capture filename date/time metadata as an ISO-like timestamp."""

    if not isinstance(metadata, Mapping):
        return ""
    date_token = str(metadata.get("date_token") or "")
    if len(date_token) != 8 or not date_token.isdigit():
        return ""
    date_text = f"{date_token[:4]}-{date_token[4:6]}-{date_token[6:8]}"
    time_token = str(metadata.get("time_token") or "")
    if len(time_token) != 6 or not time_token.isdigit():
        return date_text
    return f"{date_text}T{time_token[:2]}:{time_token[2:4]}:{time_token[4:6]}"


def _positive_int(value: Any) -> int:
    """Return a positive integer from a metadata value, or zero."""

    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return 0
    return parsed if parsed > 0 else 0


__all__ = [
    "CaptureGroup",
    "GpsEvidence",
    "capture_groups_by_evidence_index",
    "ordered_gps_evidence",
]
