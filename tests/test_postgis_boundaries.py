"""Regression coverage for the live PostGIS boundary export adapter."""

from __future__ import annotations

from pathlib import Path
from zipfile import ZipFile

import pytest

from map.ingestion.spatial_kml import parse_kml_polygons
from scripts.ihv_sorter.postgis_boundaries import export_boundary_rows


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


def test_boundary_owners_do_not_restore_the_legacy_blocks_extract() -> None:
    """Keep runtime defaults and launch templates on KMZ boundary sources."""
    repo_root = Path(__file__).resolve().parents[1]
    owners = {
        "sorter_cli": "scripts/ihv_sorter/sorter_cli.py",
        "run_setup": "scripts/ihv_sorter/orchestration_run_setup.py",
        "postgis_export": "scripts/ihv_sorter/postgis_boundaries.py",
        "ugcs_summary": "GIS/scripts/extract_ugcs_route_summaries.py",
        "manual_job": "mcp/k8s/sort-unsorted-job.yaml",
        "nightly_job": "mcp/k8s/sort-unsorted-cronjob.yaml",
    }
    sources = {
        name: (repo_root / relative_path).read_text(encoding="utf-8")
        for name, relative_path in owners.items()
    }

    assert all("GIS/BLOCKS" not in source for source in sources.values())
    assert "--kml-dir" not in sources["sorter_cli"]
    assert "--boundary-source" in sources["sorter_cli"]
    assert "--boundary-source" in sources["ugcs_summary"]
    assert "--output-kmz" in sources["postgis_export"]
    assert 'SORTER_BOUNDARY_TYPE = "vineyard_block"' in sources["postgis_export"]
    assert "POSTGIS_BOUNDARY_TYPE" not in sources["postgis_export"]
