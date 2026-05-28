"""Build a summarized embedded-metadata field table for sampled i360 dumps.

This one-off analysis script reads a fixed pair of ExifTool metadata dumps,
infers a coarse field category, storage format, and scope for each discovered
key, and writes the resulting catalog to a pipe-delimited CSV file at the repo
root.
"""

import csv
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path("/Users/josephording/Downloads/ihv")
INPUT_FILES = [
    ROOT / "tmp/metadata_dumps/VID_20260107_120100_00_023.exiftool.embedded.txt",
    ROOT / "tmp/metadata_dumps/VID_20260107_120100_00_022.exiftool.embedded.txt",
]
OUT_FILE = ROOT / "I360_EMBEDDED.csv"

kv_re = re.compile(r"^(?P<k>[^:]{1,80}?)\s*:\s*(?P<v>.*)$")
group_re = re.compile(r"^----\s*(.+?)\s*----$")

telemetry_keys = {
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
    """Classify a metadata field as header-level or per-frame.

    Args:
        key: Metadata field name reported by ExifTool.
        count: Number of times the field appeared across the sampled files.

    Returns:
        A coarse scope label describing whether the field is repeated for many
        samples or only appears in a file/header context.
    """

    if key in telemetry_keys:
        return "per-frame"
    if count >= 100:
        return "per-frame"
    return "header"


def infer_category(key: str, top_group: str) -> str:
    """Map a field and its dominant ExifTool group to a readable category.

    Args:
        key: Metadata field name reported by ExifTool.
        top_group: Most common group heading that contained the field.

    Returns:
        A broad category string used in the generated summary table.
    """

    lower_key = key.lower()
    if lower_key.startswith("gps "):
        return "GPS telemetry"
    if key in {"Accelerometer", "Angular Velocity"}:
        return "IMU telemetry"
    if key in {"Exposure Time", "Time Code"}:
        return "Timed telemetry"
    if key.startswith("Track ") or key in {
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
    }:
        return "Track/stream header"
    if top_group == "System":
        return "File system"
    if top_group == "File":
        return "File format"
    if top_group in {"QuickTime", "UserData"}:
        return "Container header"
    if top_group == "Insta360":
        return "Insta360 metadata"
    if top_group.startswith("Track"):
        return "Track/stream header"
    if top_group == "ExifTool":
        return "Extraction metadata"
    return "Other"


def infer_format(key: str, sample: str) -> str:
    """Infer a generic representation format from a field name and sample.

    Args:
        key: Metadata field name reported by ExifTool.
        sample: Example string value captured for the field.

    Returns:
        A human-readable description of the field's apparent data format.
    """

    sample = (sample or "").strip()
    if key in {"GPS Latitude", "GPS Longitude"}:
        return "DMS with hemisphere (DD deg MM' SS.SS\" N/W)"
    if key == "GPS Date/Time":
        return "UTC datetime with fractional seconds (YYYY:MM:DD HH:MM:SS.sZ)"
    if key in {
        "Create Date",
        "Modify Date",
        "Track Create Date",
        "Track Modify Date",
        "Media Create Date",
        "Media Modify Date",
        "File Modification Date/Time",
        "File Access Date/Time",
        "File Inode Change Date/Time",
    }:
        return "Datetime (YYYY:MM:DD HH:MM:SS±TZ)"
    if key == "Duration" or key.endswith("Duration"):
        return "Duration (H:MM:SS or seconds with unit)"
    if key in {"GPS Speed", "GPS Track", "Preferred Rate", "Video Frame Rate", "Time Code"}:
        return "Floating-point number"
    if (
        "Size" in key
        or "Offset" in key
        or key.endswith("ID")
        or key
        in {
            "Time Scale",
            "Track Layer",
            "Bit Depth",
            "Audio Channels",
            "Audio Sample Rate",
            "Media Time Scale",
        }
    ):
        return "Integer"
    if key == "Exposure Time":
        return "Fraction (1/N)"
    if key in {
        "Accelerometer",
        "Angular Velocity",
        "Matrix Structure",
        "Op Color",
        "Parameters",
    }:
        return "Space-separated numeric vector"
    if key.startswith("Unknown") and "Binary data" in sample:
        return "Binary blob descriptor string"
    if sample.endswith("%"):
        return "Percentage string"
    if re.fullmatch(r"[-+]?\d+(\.\d+)?", sample):
        return "Numeric (int/float)"
    return "Free text"


def infer_description(key: str) -> str:
    """Return a short description for a summarized metadata field.

    Args:
        key: Metadata field name reported by ExifTool.

    Returns:
        A human-readable explanation of the field's meaning in the output
        catalog.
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


def scan_metadata_fields(
    input_files: list[Path],
) -> tuple[Counter[str], dict[str, str], dict[str, Counter[str]]]:
    """Scan sampled ExifTool dumps and aggregate per-field evidence.

    Args:
        input_files: ExifTool dump files to summarize.

    Returns:
        Field occurrence counts, first non-empty sample values, and dominant
        ExifTool group counts for each discovered field.
    """

    field_counts: Counter[str] = Counter()
    field_sample: dict[str, str] = {}
    field_groups: dict[str, Counter[str]] = defaultdict(Counter)

    for path in input_files:
        current_group = "Unknown"
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            for raw_line in handle:
                line = raw_line.rstrip("\n")
                group_match = group_re.match(line.strip())
                if group_match:
                    current_group = group_match.group(1)
                    continue
                value_match = kv_re.match(line)
                if not value_match:
                    continue
                key = value_match.group("k").strip()
                value = value_match.group("v").strip()
                field_counts[key] += 1
                field_groups[key][current_group] += 1
                if key not in field_sample and value:
                    field_sample[key] = value

    return field_counts, field_sample, field_groups


def build_summary_rows(
    field_counts: Counter[str],
    field_sample: dict[str, str],
    field_groups: dict[str, Counter[str]],
) -> list[dict[str, object]]:
    """Assemble the summarized table rows for the output CSV.

    Args:
        field_counts: Occurrence counts for each discovered metadata field.
        field_sample: First non-empty sample value captured for each field.
        field_groups: Group counts describing which ExifTool section owned each field.

    Returns:
        Output-table rows ready for `csv.DictWriter`.
    """

    rows: list[dict[str, object]] = []
    for key in sorted(field_counts.keys(), key=lambda item: item.lower()):
        top_group = field_groups[key].most_common(1)[0][0]
        sample = field_sample.get(key, "")
        rows.append(
            {
                "field_name": key,
                "description": infer_description(key),
                "category": infer_category(key, top_group),
                "generic_format": infer_format(key, sample),
                "sample_value": sample,
                "scope": infer_scope(key, field_counts[key]),
                "occurrences_across_2_files": field_counts[key],
                "primary_group": top_group,
            }
        )
    return rows


def write_summary_rows(rows: list[dict[str, object]], output_path: Path) -> None:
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

    field_counts, field_sample, field_groups = scan_metadata_fields(INPUT_FILES)
    rows = build_summary_rows(field_counts, field_sample, field_groups)
    write_summary_rows(rows, OUT_FILE)
    print(f"WROTE {OUT_FILE}")
    print(f"ROWS {len(rows)}")


if __name__ == "__main__":
    main()
