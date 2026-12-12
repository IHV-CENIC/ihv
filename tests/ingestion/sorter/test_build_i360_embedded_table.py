"""Regression tests for the i360 embedded metadata table builder paths."""

from __future__ import annotations

import csv
from pathlib import Path

from ingestion.sorter.build_i360_embedded_table import INPUT_FILES, OUT_FILE, REPO_ROOT
from ingestion.sorter.build_i360_embedded_table import write_metadata_catalog


TEST_REPO_ROOT = Path(__file__).resolve().parents[3]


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


def test_complete_catalog_preserves_embedded_field_classification(tmp_path: Path) -> None:
    """Scan real dump text and retain complete catalog classification, scope, and formats."""
    first = tmp_path / "first.txt"
    second = tmp_path / "second.txt"
    first.write_text(
        "---- Insta360 ----\n"
        + "GPS Latitude: 38 deg 27' 36.1\" N\n" * 200
        + "Parameters: 1 2 3\n"
    )
    second.write_text(
        "---- Insta360 ----\n"
        + "GPS Latitude: 38 deg 27' 36.1\" N\n" * 50
        + "---- UserData ----\nUnknown 05: Binary data 32 bytes\n"
    )
    before = [path.read_bytes() for path in (first, second)]
    output = tmp_path / "catalog.csv"
    assert write_metadata_catalog([first, second], output) == 3
    assert [path.read_bytes() for path in (first, second)] == before
    with output.open(newline="") as handle:
        by_name = {row["field_name"]: row for row in csv.DictReader(handle, delimiter="|")}
    assert by_name["GPS Latitude"]["category"] == "GPS telemetry"
    assert (
        by_name["GPS Latitude"]["generic_format"]
        == "DMS with hemisphere (DD deg MM' SS.SS\" N/W)"
    )
    assert by_name["GPS Latitude"]["scope"] == "per-frame"
    assert by_name["GPS Latitude"]["description"] == "GPS latitude coordinate."
    assert by_name["GPS Latitude"]["occurrences_across_2_files"] == "250"
    assert by_name["Parameters"]["category"] == "Insta360 metadata"
    assert by_name["Parameters"]["generic_format"] == "Space-separated numeric vector"
    assert by_name["Parameters"]["scope"] == "header"
    assert by_name["Unknown 05"]["category"] == "Container header"
    assert by_name["Unknown 05"]["generic_format"] == "Binary blob descriptor string"
    assert (
        by_name["Unknown 05"]["description"]
        == "Unidentified metadata atom/tag reported by ExifTool."
    )


def test_complete_catalog_retains_first_sample_and_first_group_tie(tmp_path: Path) -> None:
    """Keep first nonempty samples, group tie order, and stable field sorting."""
    source = tmp_path / "sample.txt"
    source.write_text(
        '---- QuickTime ----\nAlpha: \nAlpha: first|quoted" sample\n'
        "alpha: 5%\nEmpty: \n---- File ----\nAlpha: later\nAlpha: last\n"
        + "Repeated: 5\n"
        * 100
    )
    output = tmp_path / "catalog.csv"
    assert write_metadata_catalog([source], output) == 4
    with output.open(newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter="|"))
    assert [row["field_name"] for row in rows] == ["Alpha", "alpha", "Empty", "Repeated"]
    assert rows[0]["sample_value"] == 'first|quoted" sample'
    assert rows[0]["primary_group"] == "QuickTime"
    assert rows[0]["occurrences_across_2_files"] == "4"
    assert rows[1]["generic_format"] == "Percentage string"
    assert rows[2]["sample_value"] == ""
    assert rows[3]["scope"] == "per-frame"


def test_complete_catalog_reproduces_checked_in_table(tmp_path: Path) -> None:
    """Build the retained metadata table from both checked-in source dumps."""
    target = tmp_path / "catalog.csv"
    assert write_metadata_catalog(INPUT_FILES, target) > 0
    assert target.read_bytes() == OUT_FILE.read_bytes()
