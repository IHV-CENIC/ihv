"""Parse and normalize filename metadata shared by ingestion report consumers.

Sorted and unsorted scanners create the metadata tokens here. Review-table and split-candidate
owners reuse the same date, timestamp, and ordering contracts instead of interpreting those
tokens independently.
"""

from __future__ import annotations

from collections.abc import Mapping
import re
from typing import Any

from common.io.json_helpers import mapping_or_empty as _mapping
from common.values.numeric_values import positive_int_or_zero as _positive_int
from common.values.text_values import report_text as _text

_FILENAME_DATETIME_RE = re.compile(r"(?P<date>20\d{6})[_-]?(?P<time>\d{6})?")
_POINT_RE = re.compile(r"(?:^|_)point(?P<point>\d+)(?:\.|_|$)", re.IGNORECASE)
_MS_BAND_RE = re.compile(r"_MS_(?P<band>G|R|RE|NIR)(?:_|\.|$)", re.IGNORECASE)
_CAMERA_SUFFIX_RE = re.compile(r"_(?P<camera>[DF])(?:_|\.|$)", re.IGNORECASE)


def parse_filename_metadata(file_name: str) -> dict[str, Any]:
    """Extract structured capture hints encoded in a media or sidecar filename.

    Args:
        file_name: Basename to inspect for capture date/time, point, band, and camera tokens.

    Returns:
        The recognized token values. Unrecognized fields are omitted.
    """

    match = _FILENAME_DATETIME_RE.search(file_name)
    metadata: dict[str, Any] = {}
    if match:
        metadata["date_token"] = match.group("date")
        metadata["time_token"] = match.group("time")
    point = _POINT_RE.search(file_name)
    if point:
        metadata["point_index"] = int(point.group("point"))
    band = _MS_BAND_RE.search(file_name)
    if band:
        metadata["multispectral_band"] = band.group("band").upper()
    camera = _CAMERA_SUFFIX_RE.search(file_name)
    if camera:
        metadata["camera_suffix"] = camera.group("camera").upper()
    return metadata


def filename_metadata_date(metadata: Mapping[str, Any]) -> str | None:
    """Render a filename date token in ``YYYY-MM-DD`` form.

    Args:
        metadata: Filename metadata containing an optional ``date_token``.

    Returns:
        The rendered date, or ``None`` when no date token is present.
    """

    token = metadata.get("date_token")
    if token is None:
        return None
    text = str(token)
    return f"{text[:4]}-{text[4:6]}-{text[6:8]}"


def filename_metadata_timestamp(metadata: Any) -> str:
    """Render validated filename date/time tokens as an ISO-like timestamp.

    Args:
        metadata: Filename metadata expected to contain numeric date and optional time tokens.

    Returns:
        A date-time, a date when the time token is invalid, or an empty string when the date
        token is invalid.
    """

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


def file_order_key(item: Mapping[str, Any]) -> tuple[str, str, int, str]:
    """Build the canonical capture ordering key for one report file record.

    Args:
        item: Report file containing filename metadata and a relative path or S3 key.

    Returns:
        Date, time, positive point index, and source-path values suitable for stable sorting.
    """

    metadata = _mapping(item.get("filename_metadata"))
    return (
        _text(metadata.get("date_token")),
        _text(metadata.get("time_token")),
        _positive_int(metadata.get("point_index")),
        _text(item.get("relative_path") or item.get("key")),
    )


__all__ = [
    "file_order_key",
    "filename_metadata_date",
    "filename_metadata_timestamp",
    "parse_filename_metadata",
]
