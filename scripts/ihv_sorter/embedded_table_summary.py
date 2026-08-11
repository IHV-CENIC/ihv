"""Pure summary-row helpers for the sampled i360 embedded metadata catalog."""

from __future__ import annotations

from collections import Counter

import scripts.ihv_sorter.embedded_table_field_policy as _field_policy


TELEMETRY_KEYS = {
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


def infer_scope(key: str, count: int) -> str:
    """Classify a metadata field as header-level or per-frame."""
    if key in TELEMETRY_KEYS:
        return "per-frame"
    if count >= 100:
        return "per-frame"
    return "header"


def infer_description(key: str) -> str:
    """Return a short description for a summarized metadata field."""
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
    """Assemble the summarized table rows for the output CSV."""
    rows: list[dict[str, object]] = []
    for key in sorted(field_counts.keys(), key=lambda item: item.lower()):
        top_group = field_groups[key].most_common(1)[0][0]
        sample = field_sample.get(key, "")
        rows.append(
            {
                "field_name": key,
                "description": infer_description(key),
                "category": _field_policy.infer_category(key, top_group),
                "generic_format": _field_policy.infer_format(key, sample),
                "sample_value": sample,
                "scope": infer_scope(key, field_counts[key]),
                "occurrences_across_2_files": field_counts[key],
                "primary_group": top_group,
            }
        )
    return rows


__all__ = [
    "TELEMETRY_KEYS",
    "build_summary_rows",
    "infer_description",
    "infer_scope",
]
