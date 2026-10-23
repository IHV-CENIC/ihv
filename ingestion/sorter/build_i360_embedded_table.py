"""Build a summarized embedded-metadata field table for sampled i360 dumps.

This one-off analysis script reads a fixed pair of ExifTool metadata dumps,
infers a coarse field category, storage format, and scope for each discovered
key, and writes the resulting catalog to ``metadata/I360_EMBEDDED.csv``. Each field binds
its count, first nonempty sample, and group evidence through private row projection.
"""

import csv
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
FIELD_CAPTURE_DIR = REPO_ROOT / "GIS" / "field_capture"
INPUT_FILES = [
    FIELD_CAPTURE_DIR / "metadata_dumps" / "VID_20260107_120100_00_023.exiftool.embedded.txt",
    FIELD_CAPTURE_DIR / "metadata_dumps" / "VID_20260107_120100_00_022.exiftool.embedded.txt",
]
OUT_FILE = REPO_ROOT / "metadata" / "I360_EMBEDDED.csv"

_KV_PATTERN = re.compile(r"^(?P<k>[^:]{1,80}?)\s*:\s*(?P<v>.*)$")
_GROUP_PATTERN = re.compile(r"^----\s*(.+?)\s*----$")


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


_DESCRIPTION_BY_KEY = {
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


def _infer_description(key: str) -> str:
    """Return a short description for a summarized metadata field.

    Args:
        key: ExifTool field name.

    Returns:
        The specific or prefix-based description, with a generic default.
    """
    if key in _DESCRIPTION_BY_KEY:
        return _DESCRIPTION_BY_KEY[key]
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


@dataclass
class _MetadataField:
    """Keep one field's sampled evidence together from scan through catalog projection.

    Attributes:
        name: ExifTool field name, retaining its original case.
        count: Occurrences across the input dumps.
        sample: First nonempty stripped value, or an empty string when none was seen.
        groups: ExifTool group counts with first-observed tie order.
    """

    name: str
    count: int = 0
    sample: str = ""
    groups: Counter[str] = field(default_factory=Counter)

    def observe(self, group: str, value: str) -> None:
        """Record one occurrence while retaining the first nonempty sample."""
        self.count += 1
        self.groups[group] += 1
        if not self.sample and value:
            self.sample = value

    def row(self) -> dict[str, object]:
        """Project complete catalog fields from this record's bound observations."""
        top_group = self.groups.most_common(1)[0][0]
        return {
            "field_name": self.name,
            "description": _infer_description(self.name),
            "category": _infer_category(self.name, top_group),
            "generic_format": _infer_format(self.name, self.sample),
            "sample_value": self.sample,
            "scope": _infer_scope(self.name, self.count),
            "occurrences_across_2_files": self.count,
            "primary_group": top_group,
        }


def write_metadata_catalog(input_files: list[Path], output_path: Path) -> int:
    """Scan ExifTool dumps and write their complete pipe-delimited field catalog.

    Args:
        input_files: Source dumps read in the supplied order.
        output_path: CSV destination, whose parent directory must already exist.

    Returns:
        Number of catalog rows, ordered by case-insensitive field name.

    Raises:
        OSError: If a source dump or the destination cannot be opened or written.
    """
    fields: dict[str, _MetadataField] = {}
    for path in input_files:
        current_group = "Unknown"
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            for raw_line in handle:
                line = raw_line.rstrip("\n")
                group_match = _GROUP_PATTERN.match(line.strip())
                if group_match:
                    current_group = group_match.group(1)
                    continue
                value_match = _KV_PATTERN.match(line)
                if not value_match:
                    continue
                key = value_match.group("k").strip()
                value = value_match.group("v").strip()
                if key not in fields:
                    fields[key] = _MetadataField(key)
                fields[key].observe(current_group, value)

    rows = [item.row() for item in sorted(fields.values(), key=lambda item: item.name.lower())]
    _write_summary_rows(rows, output_path)
    return len(rows)


def _write_summary_rows(rows: list[dict[str, object]], output_path: Path) -> None:
    """Write summarized metadata rows to the pipe-delimited output table.

    Args:
        rows: Prepared output rows.
        output_path: Destination CSV path.
    """

    with output_path.open("w", newline="", encoding="utf-8") as out_handle:
        writer = csv.DictWriter(
            out_handle,
            fieldnames=[
                "field_name",
                "description",
                "category",
                "generic_format",
                "sample_value",
                "scope",
                "occurrences_across_2_files",
                "primary_group",
            ],
            delimiter="|",
        )
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    """Scan the sampled i360 dumps and write the summarized field catalog."""

    row_count = write_metadata_catalog(INPUT_FILES, OUT_FILE)
    print(f"WROTE {OUT_FILE}")
    print(f"ROWS {row_count}")


__all__ = ["write_metadata_catalog", "main"]


if __name__ == "__main__":
    main()
