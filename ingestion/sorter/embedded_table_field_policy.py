"""Classify i360 embedded metadata fields and their generic representations."""

from __future__ import annotations

import re


_CATEGORY_BY_KEY = {
    "Accelerometer": "IMU telemetry",
    "Angular Velocity": "IMU telemetry",
    "Exposure Time": "Timed telemetry",
    "Time Code": "Timed telemetry",
}
_STREAM_HEADER_KEYS = {
    "Image Width",
    "Image Height",
    "Compressor ID",
    "Compressor Name",
    "Bit Depth",
    "Video Frame Rate",
    "Audio Format",
    "Audio Channels",
    "Audio Sample Rate",
    "Audio Bits Per Sample",
    "Balance",
}
_CATEGORY_BY_GROUP = {
    "System": "File system",
    "File": "File format",
    "QuickTime": "Container header",
    "UserData": "Container header",
    "Insta360": "Insta360 metadata",
    "ExifTool": "Extraction metadata",
}
_INTEGER_KEYS = {
    "Time Scale",
    "Track Layer",
    "Bit Depth",
    "Audio Channels",
    "Audio Sample Rate",
    "Media Time Scale",
}
_FORMAT_BY_KEY = {
    "GPS Latitude": "DMS with hemisphere (DD deg MM' SS.SS\" N/W)",
    "GPS Longitude": "DMS with hemisphere (DD deg MM' SS.SS\" N/W)",
    "GPS Date/Time": "UTC datetime with fractional seconds (YYYY:MM:DD HH:MM:SS.sZ)",
    **{
        key: "Datetime (YYYY:MM:DD HH:MM:SS±TZ)"
        for key in {
            "Create Date",
            "Modify Date",
            "Track Create Date",
            "Track Modify Date",
            "Media Create Date",
            "Media Modify Date",
            "File Modification Date/Time",
            "File Access Date/Time",
            "File Inode Change Date/Time",
        }
    },
    **{
        key: "Floating-point number"
        for key in {
            "GPS Speed",
            "GPS Track",
            "Preferred Rate",
            "Video Frame Rate",
            "Time Code",
        }
    },
    "Exposure Time": "Fraction (1/N)",
    **{
        key: "Space-separated numeric vector"
        for key in {
            "Accelerometer",
            "Angular Velocity",
            "Matrix Structure",
            "Op Color",
            "Parameters",
        }
    },
}
_NUMERIC_PATTERN = re.compile(r"[-+]?\d+(\.\d+)?")


def infer_category(key: str, top_group: str) -> str:
    """Map a field and its dominant ExifTool group to a readable category.

    Args:
        key: ExifTool field name.
        top_group: Dominant ExifTool group for the sampled field.

    Returns:
        Stable human-readable category used by the embedded metadata catalog.
    """

    if key.lower().startswith("gps "):
        return "GPS telemetry"
    if category := _CATEGORY_BY_KEY.get(key):
        return category
    if key.startswith("Track ") or key in _STREAM_HEADER_KEYS:
        return "Track/stream header"
    if category := _CATEGORY_BY_GROUP.get(top_group):
        return category
    if top_group.startswith("Track"):
        return "Track/stream header"
    return "Other"


def infer_format(key: str, sample: str) -> str:
    """Infer a generic representation format from a field name and sample.

    Args:
        key: ExifTool field name.
        sample: Representative value from the sampled metadata dumps.

    Returns:
        Stable representation label used by the embedded metadata catalog.
    """

    normalized_sample = (sample or "").strip()
    if inferred_format := _FORMAT_BY_KEY.get(key):
        return inferred_format
    if key == "Duration" or key.endswith("Duration"):
        return "Duration (H:MM:SS or seconds with unit)"
    if _is_integer_field(key):
        return "Integer"
    if key.startswith("Unknown") and "Binary data" in normalized_sample:
        return "Binary blob descriptor string"
    if normalized_sample.endswith("%"):
        return "Percentage string"
    if _NUMERIC_PATTERN.fullmatch(normalized_sample):
        return "Numeric (int/float)"
    return "Free text"


def _is_integer_field(key: str) -> bool:
    """Return whether a field name follows the catalog's integer policy."""

    return "Size" in key or "Offset" in key or key.endswith("ID") or key in _INTEGER_KEYS


__all__ = ["infer_category", "infer_format"]
