"""Regression tests for the i360 embedded metadata table builder paths."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from scripts.ihv_sorter.build_i360_embedded_table import INPUT_FILES, OUT_FILE, REPO_ROOT
from scripts.ihv_sorter import embedded_table_field_policy as field_policy
from scripts.ihv_sorter import embedded_table_summary as summary
from scripts.ihv_sorter.embedded_table_summary import build_summary_rows


TEST_REPO_ROOT = Path(__file__).resolve().parents[1]


def test_builder_uses_repo_relative_input_and_output_paths() -> None:
    """Keep the builder anchored to checked-in samples and the metadata output path."""

    expected_inputs = [
        (
            TEST_REPO_ROOT
            / "GIS"
            / "field_capture"
            / "metadata_dumps"
            / "VID_20260107_120100_00_023.exiftool.embedded.txt"
        ),
        (
            TEST_REPO_ROOT
            / "GIS"
            / "field_capture"
            / "metadata_dumps"
            / "VID_20260107_120100_00_022.exiftool.embedded.txt"
        ),
    ]

    assert REPO_ROOT == TEST_REPO_ROOT
    assert INPUT_FILES == expected_inputs
    assert all(path.is_file() for path in INPUT_FILES)
    assert OUT_FILE == TEST_REPO_ROOT / "metadata" / "I360_EMBEDDED.csv"


def test_build_summary_rows_preserves_embedded_field_classification() -> None:
    """Keep the extracted summary-row helper aligned on field scope and formatting."""
    rows = build_summary_rows(
        Counter(
            {
                "GPS Latitude": 250,
                "Parameters": 1,
                "Unknown 05": 1,
            }
        ),
        {
            "GPS Latitude": "38 deg 27' 36.1\" N",
            "Parameters": "1 2 3",
            "Unknown 05": "Binary data 32 bytes",
        },
        {
            "GPS Latitude": Counter({"Insta360": 250}),
            "Parameters": Counter({"Insta360": 1}),
            "Unknown 05": Counter({"UserData": 1}),
        },
    )

    by_name = {row["field_name"]: row for row in rows}

    assert by_name["GPS Latitude"]["category"] == "GPS telemetry"
    assert by_name["GPS Latitude"]["generic_format"] == (
        "DMS with hemisphere (DD deg MM' SS.SS\" N/W)"
    )
    assert by_name["GPS Latitude"]["scope"] == "per-frame"
    assert by_name["GPS Latitude"]["description"] == "GPS latitude coordinate."
    assert by_name["Parameters"]["category"] == "Insta360 metadata"
    assert by_name["Parameters"]["generic_format"] == "Space-separated numeric vector"
    assert by_name["Parameters"]["scope"] == "header"
    assert by_name["Unknown 05"]["category"] == "Container header"
    assert by_name["Unknown 05"]["generic_format"] == "Binary blob descriptor string"
    assert by_name["Unknown 05"]["description"] == (
        "Unidentified metadata atom/tag reported by ExifTool."
    )


def test_embedded_field_policy_is_direct_without_summary_forwarding() -> None:
    """Keep category and format inference public only from their policy owner."""

    assert field_policy.__all__ == ["infer_category", "infer_format"]
    assert summary.__all__ == [
        "TELEMETRY_KEYS",
        "build_summary_rows",
        "infer_description",
        "infer_scope",
    ]
    assert not hasattr(summary, "infer_category")
    assert not hasattr(summary, "infer_format")
    source = Path(summary.__file__).read_text(encoding="utf-8")
    assert "_field_policy.infer_category(" in source
    assert "_field_policy.infer_format(" in source
