"""Regression coverage for the live PostGIS boundary export adapter."""

from __future__ import annotations

from pathlib import Path

import pytest

from map.ingestion.spatial_kml import parse_kml_polygons
from scripts.ihv_sorter.postgis_boundaries import export_boundary_rows


def test_export_boundary_rows_preserves_named_multipolygons(tmp_path: Path) -> None:
    """Exported PostGIS rows remain individually addressable by the KML loader."""
    rows = [
        (
            "Big 1/Still boundary",
            {
                "type": "MultiPolygon",
                "coordinates": [
                    [
                        [[-122.1, 38.1], [-122.0, 38.1], [-122.0, 38.0], [-122.1, 38.1]],
                    ],
                    [
                        [[-122.3, 38.3], [-122.2, 38.3], [-122.2, 38.2], [-122.3, 38.3]],
                    ],
                ],
            },
        ),
        (
            "C1",
            {
                "type": "Polygon",
                "coordinates": [
                    [[-122.5, 38.5], [-122.4, 38.5], [-122.4, 38.4], [-122.5, 38.5]],
                ],
            },
        ),
    ]

    assert export_boundary_rows(rows, tmp_path) == 2

    polygons = parse_kml_polygons(tmp_path)
    assert set(polygons) == {"Big 1/Still boundary", "C1"}
    assert len(polygons["Big 1/Still boundary"]) == 2
    assert len(polygons["C1"]) == 1


def test_export_boundary_rows_rejects_empty_geometry(tmp_path: Path) -> None:
    """Do not let an empty PostGIS geometry silently produce an unusable sorter input."""
    with pytest.raises(ValueError, match="no usable polygon rings"):
        export_boundary_rows(
            [("empty", {"type": "MultiPolygon", "coordinates": []})],
            tmp_path,
        )
