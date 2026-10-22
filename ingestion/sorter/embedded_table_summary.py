"""Project complete i360 embedded metadata catalog rows.

Keep category, generic representation, scope and description decisions private.
The builder retains sampled-file scanning and CSV output."""

from __future__ import annotations
from collections import Counter
import re


_TELEMETRY_KEYS = {
    "Time Code",
    "Accelerometer",
    "Angular Velocity",
    "Exposure Time",
    "GPS Date/Time",
    "GPS Latitude",
    "GPS Longitude",
    "GPS Speed",
    "GPS Track",
    "GPS Altitude",
    "Unknown 02",
}


def _infer_scope(key: str, count: int) -> str:
    """Classify a metadata field as header-level or per-frame.

    Args:
        key: ExifTool field name.
        count: Number of observed field occurrences.

    Returns:
        Per-frame for telemetry keys or at least 100 occurrences; otherwise header.
    """
    if key in _TELEMETRY_KEYS:
        return "per-frame"
    if count >= 100:
        return "per-frame"
    return "header"


def _infer_description(key: str) -> str:
    """Return a short description for a summarized metadata field.

    Args:
        key: ExifTool field name.

    Returns:
        The specific or prefix-based description, with a generic default.
    """
    explicit = {
        "ExifTool Version Number": "Version of ExifTool used for extraction.",
        "Warning": "Warning emitted during metadata parsing.",
        "File Name": "Source media file name.",
        "Directory": "Directory path containing the source media.",
        "File Size": "Filesystem file size reported by ExifTool.",
        "File Modification Date/Time": "Filesystem last modification timestamp.",
        "File Access Date/Time": "Filesystem last access timestamp.",
        "File Inode Change Date/Time": "Filesystem inode change timestamp.",
        "File Permissions": "Filesystem permission bits.",
        "File Type": "Detected file type.",
        "File Type Extension": "Canonical extension for detected file type.",
        "MIME Type": "Detected MIME type.",
        "Model": "Camera model identifier.",
        "Serial Number": "Camera serial number.",
        "Firmware": "Camera firmware version.",
        "Parameters": "Insta360 camera/lens calibration parameter vector.",
        "Preview TIFF": "Embedded preview image payload descriptor.",
        "Accelerometer": "Per-sample 3-axis acceleration vector.",
        "Angular Velocity": "Per-sample 3-axis gyroscope angular velocity vector.",
        "Time Code": "Per-sample internal timestamp.",
        "Exposure Time": "Per-frame exposure duration.",
        "GPS Date/Time": "UTC timestamp of GPS sample.",
        "GPS Latitude": "GPS latitude coordinate.",
        "GPS Longitude": "GPS longitude coordinate.",
        "GPS Speed": "GPS-derived speed at sample time.",
        "GPS Track": "GPS course/heading at sample time.",
        "GPS Altitude": "GPS altitude at sample time.",
        "Unknown 02": "Unknown Insta360 per-sample telemetry field.",
    }
    if key in explicit:
        return explicit[key]
    if key.startswith("Unknown "):
        return "Unidentified metadata atom/tag reported by ExifTool."
    if key.startswith("Track "):
        return "QuickTime track-level header field."
    if key.startswith("Media "):
        return "QuickTime media-level header field."
    if key.startswith("Audio "):
        return "Audio stream descriptor field."
    if key.startswith("Image ") or key.startswith("Source Image"):
        return "Video frame dimension descriptor."
    if key in {"Major Brand", "Minor Version", "Compatible Brands"}:
        return "Container compatibility branding field."
    if key in {"Create Date", "Modify Date"}:
        return "Container-level creation/modification timestamp."
    if key in {"Compressor ID", "Compressor Name"}:
        return "Codec/compressor identifier field."
    return "Metadata field extracted from container or embedded telemetry."


def build_summary_rows(
    field_counts: Counter[str],
    field_sample: dict[str, str],
    field_groups: dict[str, Counter[str]],
) -> list[dict[str, object]]:
    """Assemble complete metadata rows in case-insensitive field-name order.

    Args:
        field_counts: Occurrence counts for each sampled field.
        field_sample: First nonempty value for each sampled field.
        field_groups: ExifTool group counts for every field in field_counts.

    Returns:
        Complete category, format, description, scope, sample and count rows.

    Raises:
        KeyError: If a counted field has no group entry.
        IndexError: If a counted field has no observed group.
    """
    rows: list[dict[str, object]] = []
    for key in sorted(field_counts.keys(), key=lambda item: item.lower()):
        top_group = field_groups[key].most_common(1)[0][0]
        sample = field_sample.get(key, "")
        rows.append(
            {
                "field_name": key,
                "description": _infer_description(key),
                "category": _infer_category(key, top_group),
                "generic_format": _infer_format(key, sample),
                "sample_value": sample,
                "scope": _infer_scope(key, field_counts[key]),
                "occurrences_across_2_files": field_counts[key],
                "primary_group": top_group,
            }
        )
    return rows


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


def _infer_category(key: str, top_group: str) -> str:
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


def _infer_format(key: str, sample: str) -> str:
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


__all__ = ["build_summary_rows"]
