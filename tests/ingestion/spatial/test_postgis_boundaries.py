"""Regression coverage for direct PostGIS reads and explicit KMZ interchange export."""

from __future__ import annotations

from pathlib import Path
from zipfile import ZipFile

import pytest
from ingestion.spatial import geojson_polygon_geometry
from ingestion.catalog.live import postgis_reference
from ingestion.spatial.geojson_polygon_geometry import (
    outer_rings_from_geojson,
    polygon_groups_from_geojson,
)
from ingestion.spatial.spatial_kml import parse_kml_polygons
from ingestion.spatial.postgis_boundaries import export_boundary_rows

OUTER_RING = [
    [-122.5, 38.5],
    [-122.4, 38.5],
    [-122.4, 38.4],
    [-122.5, 38.5],
]
INNER_RING = [
    [-122.48, 38.48],
    [-122.46, 38.48],
    [-122.46, 38.46],
    [-122.48, 38.48],
]


def test_geojson_polygon_owner_preserves_groups_holes_and_outer_projection() -> None:
    """Keep PostGIS polygon decoding on one typed direct contract."""
    geometry = {
        "type": "GeometryCollection",
        "geometries": [
            {
                "type": "Polygon",
                "coordinates": [OUTER_RING, INNER_RING],
            },
            {
                "type": "MultiPolygon",
                "coordinates": [[[[-122.3, 38.3], [-122.2, 38.3], [-122.2, 38.2]]]],
            },
        ],
    }

    polygon_groups = polygon_groups_from_geojson(geometry)

    assert polygon_groups == [
        [
            [tuple(point) for point in OUTER_RING],
            [tuple(point) for point in INNER_RING],
        ],
        [[(-122.3, 38.3), (-122.2, 38.3), (-122.2, 38.2)]],
    ]
    assert outer_rings_from_geojson(geometry) == [
        [tuple(point) for point in OUTER_RING],
        [(-122.3, 38.3), (-122.2, 38.3), (-122.2, 38.2)],
    ]
    assert geojson_polygon_geometry.__all__ == [
        "Coordinate",
        "GeoJsonGeometry",
        "PolygonRings",
        "outer_rings_from_geojson",
        "polygon_groups_from_geojson",
    ]


def test_geojson_polygon_owner_rejects_unsupported_or_non_object_geometry() -> None:
    """Fail closed instead of silently dropping a non-polygon PostGIS boundary."""
    with pytest.raises(ValueError, match="Unsupported PostGIS geometry type"):
        polygon_groups_from_geojson({"type": "LineString", "coordinates": []})
    with pytest.raises(ValueError, match="non-object GeoJSON geometry"):
        polygon_groups_from_geojson("[]")


def test_export_boundary_rows_preserves_named_multipolygons(tmp_path: Path) -> None:
    """Exported PostGIS rows remain individually addressable from one KMZ."""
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

    output_kmz = tmp_path / "boundaries.kmz"
    assert export_boundary_rows(rows, output_kmz) == 2

    with ZipFile(output_kmz) as archive:
        assert archive.namelist() == ["doc.kml"]

    polygons = parse_kml_polygons(output_kmz)
    assert set(polygons) == {"Big 1/Still boundary", "C1"}
    assert len(polygons["Big 1/Still boundary"]) == 2
    assert len(polygons["C1"]) == 1


def test_export_boundary_rows_rejects_empty_geometry(tmp_path: Path) -> None:
    """Do not let an empty PostGIS geometry silently produce an unusable sorter input."""
    with pytest.raises(ValueError, match="no usable polygon rings"):
        export_boundary_rows(
            [("empty", {"type": "MultiPolygon", "coordinates": []})],
            tmp_path / "boundaries.kmz",
        )


def test_export_boundary_rows_requires_a_kmz_output(tmp_path: Path) -> None:
    """Do not restore the per-block KML-directory output compatibility path."""
    with pytest.raises(ValueError, match="must be a .kmz file"):
        export_boundary_rows([], tmp_path / "blocks")


def test_boundary_owners_keep_current_runtime_directly_on_postgis() -> None:
    """Keep current runtime owners direct while retaining the explicit KMZ exporter."""
    repo_root = Path(__file__).resolve().parents[3]
    owners = {
        "sorter_cli": "ingestion/sorter/sorter_cli.py",
        "sorter_run": "ingestion/sorter/sort_unsorted_media_by_block.py",
        "postgis_export": "ingestion/spatial/postgis_boundaries.py",
        "postgis_reference": "ingestion/catalog/live/postgis_reference.py",
        "geojson_geometry": "ingestion/spatial/geojson_polygon_geometry.py",
        "ugcs_summary": "gis/ugcs/extract_route_summaries.py",
        "manual_job": "ingestion/deploy/sorter/k8s/sort-unsorted-job.yaml",
        "nightly_job": "ingestion/deploy/sorter/k8s/sort-unsorted-cronjob.yaml",
    }
    sources = {
        name: (repo_root / relative_path).read_text(encoding="utf-8")
        for name, relative_path in owners.items()
    }

    assert all("GIS/BLOCKS" not in source for source in sources.values())
    assert "--kml-dir" not in sources["sorter_cli"]
    assert "--boundary-source" not in sources["sorter_cli"]
    assert "--archive-boundary-source" in sources["ugcs_summary"]
    assert "--output-kmz" in sources["postgis_export"]
    assert 'SORTER_BOUNDARY_TYPE = "vineyard_block"' in sources["postgis_export"]
    assert "POSTGIS_BOUNDARY_TYPE" not in sources["postgis_export"]
    assert "def _geometry_rings" not in sources["postgis_export"]
    assert "def _normalize_polygon" not in sources["postgis_export"]
    assert "polygon_groups_from_geojson" in sources["postgis_export"]
    assert "def geometry_polygons" not in sources["postgis_reference"]
    assert "outer_rings_from_geojson" in sources["postgis_reference"]
    assert "geometry_polygons" not in postgis_reference.__dict__
    for name in ("manual_job", "nightly_job"):
        assert "postgis_boundaries" not in sources[name]
        assert ".kmz" not in sources[name]
