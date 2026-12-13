"""Regression coverage for direct typed PostGIS boundary ownership."""

from __future__ import annotations

from pathlib import Path

import pytest

from ingestion.catalog.live.postgis_reference import spatial_boundary_polygons_from_records
from ingestion.catalog.live.spatial_boundary_source import (
    POSTGIS_BOUNDARY_SOURCE,
    load_spatial_boundary_snapshot,
)
from ingestion.spatial.spatial_kml import SpatialBoundaryPolygons


def _typed_boundaries() -> SpatialBoundaryPolygons:
    """Return one physical block and one overlapping route envelope."""

    return SpatialBoundaryPolygons(
        vineyard_blocks={"Ca": [[(-122.9, 38.4), (-122.8, 38.4), (-122.8, 38.5)]]},
        ugcs_route_boundaries={
            "Big 1 boundary": [[(-123.0, 38.3), (-122.7, 38.3), (-122.7, 38.6)]]
        },
    )


def test_postgis_records_preserve_distinct_boundary_categories() -> None:
    """Typed PostGIS rows cannot be conflated by a name or shared geometry."""

    geometry = {
        "type": "Polygon",
        "coordinates": [[[-122.9, 38.4], [-122.8, 38.4], [-122.8, 38.5]]],
    }
    boundaries = spatial_boundary_polygons_from_records(
        [
            {
                "boundary_name": "Ca",
                "boundary_type": "vineyard_block",
                "geometry": geometry,
            },
            {
                "boundary_name": "Ca boundary",
                "boundary_type": "ugcs_route_boundary",
                "geometry": geometry,
            },
        ]
    )

    assert set(boundaries.vineyard_blocks) == {"Ca"}
    assert set(boundaries.ugcs_route_boundaries) == {"Ca boundary"}


def test_current_snapshot_reads_postgis_and_fingerprints_both_categories(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A current snapshot is direct PostGIS data with category-sensitive identity."""

    boundaries = _typed_boundaries()
    monkeypatch.setattr(
        "ingestion.catalog.live.spatial_boundary_source.load_postgis_spatial_boundary_polygons",
        lambda: boundaries,
    )

    first = load_spatial_boundary_snapshot(POSTGIS_BOUNDARY_SOURCE)
    second = load_spatial_boundary_snapshot(POSTGIS_BOUNDARY_SOURCE)

    assert first is not None
    assert second is not None
    assert first.source == POSTGIS_BOUNDARY_SOURCE
    assert first.polygons == boundaries
    assert first.revision == second.revision

    monkeypatch.setattr(
        "ingestion.catalog.live.spatial_boundary_source.load_postgis_spatial_boundary_polygons",
        lambda: SpatialBoundaryPolygons(
            vineyard_blocks=boundaries.vineyard_blocks,
            ugcs_route_boundaries={
                "Renamed route": boundaries.ugcs_route_boundaries["Big 1 boundary"]
            },
        ),
    )
    changed = load_spatial_boundary_snapshot(POSTGIS_BOUNDARY_SOURCE)
    assert changed is not None
    assert changed.revision != first.revision


def test_current_snapshot_rejects_archive_paths() -> None:
    """Current GIS consumers must use explicit archive APIs for KML/KMZ data."""

    with pytest.raises(ValueError, match="explicit KML/KMZ archive function"):
        load_spatial_boundary_snapshot("GIS/archive.kmz")


def test_current_gis_runtime_has_no_kmz_reference_adapter() -> None:
    """Production report and sorter owners must query PostGIS without a KMZ bridge."""

    repo_root = Path(__file__).resolve().parents[4]
    runtime_paths = (
        "ingestion/catalog/live/spatial_boundary_source.py",
        "ingestion/sorting/metadata_report/report.py",
        "ingestion/sorting/metadata_report/fanout.py",
        "ingestion/intake/unsorted_intake.py",
        "ingestion/intake/spatial_classifier.py",
        "ingestion/dagster/dagster_media_environment.py",
        "ingestion/dagster/dagster_sorted_media_defaults.py",
        "ingestion/dagster/dagster_unsorted_media_defaults.py",
        "ingestion/dagster/dagster_production_config.py",
        "ingestion/sorter/orchestration_support.py",
        "ingestion/sorter/orchestration_run_setup.py",
        "ingestion/sorter/sorter_cli.py",
        "ingestion/sorter/sort_unsorted_media_by_block.py",
        "ingestion/sorter/k8s/sort-unsorted-job.yaml",
        "ingestion/sorter/k8s/sort-unsorted-cronjob.yaml",
    )
    forbidden = (
        ".kmz",
        "parse_kml_polygons",
        "parse_spatial_boundary_polygons",
        "postgis_boundaries",
    )

    for relative_path in runtime_paths:
        source = (repo_root / relative_path).read_text(encoding="utf-8").lower()
        assert not any(token in source for token in forbidden), relative_path
