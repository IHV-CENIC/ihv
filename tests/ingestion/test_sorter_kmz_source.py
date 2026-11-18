"""Placemark naming, filtering, and extraction regressions for the sorter KMZ source."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from tests.support.kmz_test_support import write_kmz_doc
from ingestion.sorter import kmz_source
from ingestion.sorter.kmz_source import (
    MINIMUM_POLYGON_POINTS,
    _placemark_name_and_size,
    _unique_file_stem,
)


def _placemark(name: str | None, points: int) -> str:
    """Render one placemark holding a coordinate list of the given length."""

    label = "" if name is None else f"<name>{name}</name>"
    coordinates = " ".join(f"-122.{index},38.{index},0" for index in range(points))
    return (
        f"<Placemark>{label}<Polygon><outerBoundaryIs><LinearRing>"
        f"<coordinates>{coordinates}</coordinates>"
        "</LinearRing></outerBoundaryIs></Polygon></Placemark>"
    )


def _write_kmz(path: Path, placemarks: str) -> Path:
    """Write one KMZ document wrapping the given placemark markup."""

    return write_kmz_doc(
        path,
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<kml xmlns="http://www.opengis.net/kml/2.2">'
        f"<Document>{placemarks}</Document></kml>",
    )


def test_placemark_name_and_size_keeps_the_first_name_and_largest_geometry() -> None:
    """Take the first usable name and the largest coordinate list in the placemark."""

    placemark = ET.fromstring(
        "<Placemark><name>  </name><name>Block A</name><name>Later</name>"
        "<Polygon><coordinates>-1,1,0 -2,2,0</coordinates></Polygon>"
        "<Polygon><coordinates>-1,1,0 -2,2,0 -3,3,0 -4,4,0</coordinates></Polygon>"
        "</Placemark>"
    )

    assert _placemark_name_and_size(placemark) == ("Block A", 4)


def test_placemark_name_and_size_reports_a_nameless_placemark() -> None:
    """Report None when no name element carries usable text."""

    placemark = ET.fromstring("<Placemark><name>   </name><Polygon/></Placemark>")

    assert _placemark_name_and_size(placemark) == (None, 0)


def test_unique_file_stem_sanitizes_and_numbers_repeats() -> None:
    """Replace unsafe characters, keep the first stem bare, and number every repeat."""

    counts: dict[str, int] = {}

    assert _unique_file_stem("Block/A 1", counts) == "Block_A_1"
    assert _unique_file_stem("Block/A 1", counts) == "Block_A_1_2"
    assert _unique_file_stem("Block/A 1", counts) == "Block_A_1_3"
    assert _unique_file_stem("../../escape", counts) == "escape"
    assert _unique_file_stem(None, counts) == "placemark"
    assert _unique_file_stem("...---...", counts) == "placemark_2"


def test_extract_skips_geometries_below_the_polygon_minimum(tmp_path: Path) -> None:
    """Write only the placemarks whose largest coordinate list can close a polygon."""

    kmz_path = _write_kmz(
        tmp_path / "blocks.kmz",
        _placemark("Too Small", MINIMUM_POLYGON_POINTS - 1)
        + _placemark("Big Enough", MINIMUM_POLYGON_POINTS),
    )
    output_dir = tmp_path / "out"
    output_dir.mkdir()

    assert kmz_source.extract_kmz_placemarks(kmz_path, output_dir) == 1
    assert [path.name for path in output_dir.iterdir()] == ["Big_Enough.kml"]


def test_extract_numbers_repeated_placemark_names(tmp_path: Path) -> None:
    """Keep two placemarks that share a name in two separate files."""

    kmz_path = _write_kmz(
        tmp_path / "blocks.kmz",
        _placemark("Block A", 4) + _placemark("Block A", 4) + _placemark(None, 4),
    )
    output_dir = tmp_path / "out"
    output_dir.mkdir()

    assert kmz_source.extract_kmz_placemarks(kmz_path, output_dir) == 3
    assert sorted(path.name for path in output_dir.iterdir()) == [
        "Block_A.kml",
        "Block_A_2.kml",
        "placemark.kml",
    ]


def test_extract_rejects_an_archive_with_no_usable_polygon(tmp_path: Path) -> None:
    """Name the archive when it holds nothing the block pipeline can ingest."""

    kmz_path = _write_kmz(tmp_path / "empty.kmz", _placemark("Line Only", 2))
    output_dir = tmp_path / "out"
    output_dir.mkdir()

    with pytest.raises(SystemExit, match="No polygon placemarks found in"):
        kmz_source.extract_kmz_placemarks(kmz_path, output_dir)

    assert list(output_dir.iterdir()) == []
