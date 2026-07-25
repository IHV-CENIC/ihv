"""Normalize action-grouping evidence for ready I360 video sets.

The intake record remains the report contract. This module only recognizes a
ready I360 video record and converts its path and embedded-GPS fields into the
typed evidence that adjacency policy can evaluate.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import re
from typing import Any, Mapping

I360_SEGMENT_SET_RE = re.compile(
    r"^(?P<parent>.+)/(?P<date>20\d{6})_(?P<time>\d{6})_(?P<seq>\d{3})$"
)


@dataclass(frozen=True)
class I360SegmentEvidence:
    """Normalized path, time, and GPS evidence for one eligible I360 segment."""

    parent: str
    capture_date: str
    block_id: str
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
    if start_at is None:
        return None
    return I360SegmentEvidence(
        parent=match.group("parent"),
        capture_date=capture_date,
        block_id=block_id,
        start_at=start_at,
        token=f"{match.group('date')}_{match.group('time')}_{match.group('seq')}",
    )


def _parse_i360_start(date_token: str, time_token: str) -> datetime | None:
    """Parse the timestamp embedded in an I360 segment set path."""

    try:
        return datetime.strptime(f"{date_token}{time_token}", "%Y%m%d%H%M%S")
    except ValueError:
        return None


__all__ = [
    "I360SegmentEvidence",
    "I360SegmentMember",
    "i360_segment_evidence",
]
