"""Normalize catalog-grouping evidence for ready unsorted I360 video sets.

The intake record remains the report contract. This module only recognizes a
ready I360 video record and converts its path and embedded-GPS fields into the
typed evidence that adjacency policy can evaluate.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from math import asin, cos, radians, sin, sqrt
import re
from typing import Any, Mapping, Sequence

I360_SEGMENT_SET_RE = re.compile(
    r"^(?P<parent>.+)/(?P<date>20\d{6})_(?P<time>\d{6})_(?P<seq>\d{3})$"
)


@dataclass(frozen=True)
class I360SegmentEvidence:
    """Normalized path, time, and GPS evidence for one eligible I360 segment."""

    parent: str
    capture_date: str
    block_id: str
    first_point: tuple[float, float]
    last_point: tuple[float, float]
    start_at: datetime
    token: str


@dataclass(frozen=True)
class I360SegmentMember:
    """A mutable intake record paired with its immutable grouping evidence."""

    record: dict[str, Any]
    evidence: I360SegmentEvidence


def i360_segment_evidence(record: Mapping[str, Any]) -> I360SegmentEvidence | None:
    """Return grouping evidence when ``record`` is an eligible ready I360 video set."""

    candidate = record.get("sorting_candidate")
    extracted = record.get("extracted_metadata")
    classification = record.get("classification")
    if not (
        isinstance(candidate, Mapping)
        and isinstance(extracted, Mapping)
        and isinstance(classification, Mapping)
    ):
        return None
    if str(extracted.get("source") or "").lower() != "i360":
        return None
    if str(classification.get("asset_class") or "") != "i360_row_video":
        return None
    if str(candidate.get("status") or "") != "ready":
        return None
    block_id = str(candidate.get("block_id") or "").strip()
    capture_date = str(candidate.get("capture_date") or "").strip()
    match = I360_SEGMENT_SET_RE.match(str(record.get("relative_set_path") or ""))
    if not match or not block_id or not capture_date:
        return None
    start_at = _parse_i360_start(match.group("date"), match.group("time"))
    summary = extracted.get("embedded_gps_summary")
    if not isinstance(summary, Mapping):
        return None
    first_point = _point_from_value(summary.get("first_point"))
    last_point = _point_from_value(summary.get("last_point"))
    if start_at is None or first_point is None or last_point is None:
        return None
    return I360SegmentEvidence(
        parent=match.group("parent"),
        capture_date=capture_date,
        block_id=block_id,
        first_point=first_point,
        last_point=last_point,
        start_at=start_at,
        token=f"{match.group('date')}_{match.group('time')}_{match.group('seq')}",
    )


def handoff_distance_meters(
    left: tuple[float, float],
    right: tuple[float, float],
) -> float:
    """Return the haversine distance between two ``(lon, lat)`` points in meters."""

    lon1, lat1 = left
    lon2, lat2 = right
    radius_m = 6_371_000.0
    lat_delta = radians(lat2 - lat1)
    lon_delta = radians(lon2 - lon1)
    lat1_r = radians(lat1)
    lat2_r = radians(lat2)
    a = sin(lat_delta / 2) ** 2 + cos(lat1_r) * cos(lat2_r) * sin(lon_delta / 2) ** 2
    return 2 * radius_m * asin(sqrt(a))


def _parse_i360_start(date_token: str, time_token: str) -> datetime | None:
    """Parse the timestamp embedded in an I360 segment set path."""

    try:
        return datetime.strptime(f"{date_token}{time_token}", "%Y%m%d%H%M%S")
    except ValueError:
        return None


def _point_from_value(value: Any) -> tuple[float, float] | None:
    """Coerce a two-item coordinate payload into a ``(lon, lat)`` tuple."""

    if not isinstance(value, Sequence) or isinstance(value, str) or len(value) < 2:
        return None
    try:
        return (float(value[0]), float(value[1]))
    except (TypeError, ValueError):
        return None


__all__ = [
    "I360SegmentEvidence",
    "I360SegmentMember",
    "handoff_distance_meters",
    "i360_segment_evidence",
]
