"""Build a summarized embedded-metadata field table for sampled i360 dumps.

This one-off analysis script reads a fixed pair of ExifTool metadata dumps,
infers a coarse field category, storage format, and scope for each discovered
key, and writes the resulting catalog to ``metadata/I360_EMBEDDED.csv``.
"""

import csv
import re
from collections import Counter, defaultdict
from pathlib import Path

from . import embedded_table_summary

REPO_ROOT = Path(__file__).resolve().parents[2]
FIELD_CAPTURE_DIR = REPO_ROOT / "GIS" / "field_capture"
INPUT_FILES = [
    FIELD_CAPTURE_DIR / "metadata_dumps" / "VID_20260107_120100_00_023.exiftool.embedded.txt",
    FIELD_CAPTURE_DIR / "metadata_dumps" / "VID_20260107_120100_00_022.exiftool.embedded.txt",
]
OUT_FILE = REPO_ROOT / "metadata" / "I360_EMBEDDED.csv"

kv_re = re.compile(r"^(?P<k>[^:]{1,80}?)\s*:\s*(?P<v>.*)$")
group_re = re.compile(r"^----\s*(.+?)\s*----$")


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
    rows = embedded_table_summary.build_summary_rows(
        field_counts,
        field_sample,
        field_groups,
    )
    write_summary_rows(rows, OUT_FILE)
    print(f"WROTE {OUT_FILE}")
    print(f"ROWS {len(rows)}")


if __name__ == "__main__":
    main()
