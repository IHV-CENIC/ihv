"""Tests for GPS-footprint boundary containment and field adjacency."""

from __future__ import annotations

from pathlib import Path

from ingestion.spatial.footprints import boundary_fit
from ingestion.spatial.footprints import boundary_geometry
from ingestion.spatial.footprints import capture_geometry as spatial_capture_geometry
from ingestion.spatial.footprints import geometry as footprints_geometry
from ingestion.spatial import spatial_record_candidates
from ingestion.spatial.footprints.boundary_fit import build_boundary_fit_analysis
from ingestion.spatial.footprints.capture_geometry import build_capture_geometry
from ingestion.spatial.spatial_kml import SpatialBoundaryPolygons


def test_spatial_geometry_owners_are_direct() -> None:
    """Keep capture construction, record projection, and boundary policy separate."""

    assert footprints_geometry.__all__ == [
        "build_convex_footprint_segments",
        "convex_footprint_polygon",
        "footprint_geojson",
    ]
    assert boundary_geometry.__all__ == ["boundary_match", "field_components"]
    assert boundary_fit.__all__ == [
        "FIELD_ADJACENCY_TOLERANCE_M",
        "HIGH_IDENTITY_RATIO",
        "MEDIUM_IDENTITY_RATIO",
        "boundary_fit_best_match",
        "build_boundary_fit_analysis",
        "field_block_match_by_id",
    ]
    for implementation_name in (
        "boundary_match",
        "build_convex_footprint_segments",
        "convex_footprint_polygon",
        "field_components",
        "footprint_geojson",
    ):
        assert not hasattr(boundary_fit, implementation_name)
    assert spatial_capture_geometry.__all__ == [
        "build_capture_geometry",
        "points_from_capture_geometry",
    ]
    assert spatial_record_candidates.__all__ == [
        "build_spatial_record_candidates",
        "capture_path_route_id",
    ]
    assert not hasattr(spatial_capture_geometry, "convex_footprint_polygon")
    assert "build_spatial_record_candidates" not in spatial_capture_geometry.__dict__
    assert "build_capture_geometry" not in spatial_record_candidates.__dict__
    assert "spatial_asset_id" not in spatial_record_candidates.__dict__
    capture_source = Path(spatial_capture_geometry.__file__).read_text(encoding="utf-8")
    assert "from ingestion.spatial.footprints.geometry import" in capture_source
    assert "from ingestion.spatial.footprints.boundary_fit import" not in capture_source
    assert not Path("ingestion/spatial_geometry.py").exists()

    direct_consumers = {
        "ingestion/intake/single_block_source_grouping.py": "footprints.capture_geometry",
        "ingestion/intake/unsorted/set_record_analysis.py": "footprints.capture_geometry",
        "ingestion/intake/unsorted/extracted_metadata.py": "spatial_record_candidates",
    }
    for path, owner in direct_consumers.items():
        source = Path(path).read_text(encoding="utf-8")
        assert f"from ingestion.spatial.{owner} import" in source
        assert "spatial_geometry" not in source
    classifier_source = Path("ingestion/intake/spatial_classifier.py").read_text(
        encoding="utf-8"
    )
    assert "from ingestion.spatial.footprints.capture_geometry import" in classifier_source
    assert "from ingestion.spatial.spatial_record_candidates import" in classifier_source
    assert "spatial_geometry" not in classifier_source


def test_capture_geometry_serializes_geojson_ordered_bounds() -> None:
    """Capture bounds retain min-longitude, min-latitude, max-longitude, max-latitude order."""

    geometry = build_capture_geometry(
        [(-122.5, 38.4), (-122.1, 38.2)],
        [(-122.3, 38.8)],
    )

    assert geometry is not None
    assert geometry["bbox"] == [-122.5, 38.2, -122.1, 38.8]


def test_boundary_fit_selects_smallest_contained_field() -> None:
    """A field fully inside a footprint outranks a larger partial UgCS boundary."""

    boundaries = SpatialBoundaryPolygons(
        vineyard_blocks={
            "H5": [[(-122.41, 38.49), (-122.39, 38.49), (-122.39, 38.51), (-122.41, 38.51)]]
        },
        ugcs_route_boundaries={
            "Big 1/Still boundary": [
                [(-122.44, 38.48), (-122.36, 38.48), (-122.36, 38.52), (-122.44, 38.52)]
            ]
        },
    )
    points = [
        (-122.412, 38.488),
        (-122.388, 38.488),
        (-122.388, 38.512),
        (-122.412, 38.512),
    ]

    fit = build_boundary_fit_analysis(points, boundaries)

    assert fit is not None
    assert fit["contained_field_blocks"] == ["H5"]
    assert fit["contained_route_boundaries"] == []
    assert fit["smallest_contained_field_block"]["block_id"] == "H5"
    assert fit["smallest_contained_field_block"]["contained"] is True


def test_boundary_fit_components_distinguish_nonadjacent_fields() -> None:
    """Touching fields share a component while a separated field is a split signal."""

    polygons = {
        "A": [[(0.0, 0.0), (0.001, 0.0), (0.001, 0.001), (0.0, 0.001)]],
        "B": [[(0.001, 0.0), (0.002, 0.0), (0.002, 0.001), (0.001, 0.001)]],
        "C": [[(0.01, 0.0), (0.011, 0.0), (0.011, 0.001), (0.01, 0.001)]],
    }
    points = [(-0.001, -0.001), (0.012, -0.001), (0.012, 0.002), (-0.001, 0.002)]

    fit = build_boundary_fit_analysis(points, _boundaries(polygons))

    assert fit is not None
    assert fit["contained_field_blocks"] == ["A", "B", "C"]
    assert fit["contained_field_block_components"] == [["A", "B"], ["C"]]
    assert fit["contained_field_blocks_connected"] is False


def test_boundary_fit_drops_short_endpoint_after_implausible_jump() -> None:
    """A detached landing point must not stretch the footprint across another block."""

    polygons = {
        "F": [_square(-122.0, 38.5, 0.00004)],
        "G": [_square(-121.998, 38.5, 0.00002)],
    }
    points = [*_capture_ring(-122.0, 38.5), (-121.996, 38.5)]

    fit = build_boundary_fit_analysis(points, _boundaries(polygons))

    assert fit is not None
    assert fit["contained_field_blocks"] == ["F"]
    assert [item["block_id"] for item in fit["field_blocks"]] == ["F"]
    assert fit["footprint_input_point_count"] == 9
    assert fit["footprint_point_count"] == 8
    assert fit["point_filter"]["excluded_ranges"] == [
        {
            "start_index": 8,
            "end_index": 8,
            "point_count": 1,
            "reason": "short_disconnected_endpoint_segment",
        }
    ]
    assert fit["point_filter"]["discontinuities"][0]["distance_m"] > 300


def test_boundary_fit_keeps_substantive_disconnected_segments_without_bridging() -> None:
    """Separate capture runs remain visible without filling the empty area between them."""

    polygons = {
        "A": [_square(-122.0, 38.5, 0.00003)],
        "B": [_square(-121.998, 38.5, 0.00002)],
        "C": [_square(-121.996, 38.5, 0.00003)],
    }
    points = [
        *_capture_ring(-122.0, 38.5)[:6],
        *_capture_ring(-121.996, 38.5)[:6],
    ]

    fit = build_boundary_fit_analysis(points, _boundaries(polygons))

    assert fit is not None
    assert fit["footprint"]["type"] == "GeometryCollection"
    assert [item["type"] for item in fit["footprint"]["geometries"]] == [
        "Polygon",
        "Polygon",
    ]
    assert fit["footprint_segment_count"] == 2
    assert fit["contained_field_blocks"] == ["A", "C"]
    assert [item["block_id"] for item in fit["field_blocks"]] == ["A", "C"]
    assert fit["point_filter"]["excluded_point_count"] == 0


def test_boundary_fit_keeps_short_disconnected_typed_route_evidence() -> None:
    """A short second-route segment survives even when its label matches a field label."""

    boundaries = SpatialBoundaryPolygons(
        vineyard_blocks={"shared": [_square(-122.0, 38.5, 0.00003)]},
        ugcs_route_boundaries={"shared": [_square(-121.996, 38.5, 0.00003)]},
    )
    points = [
        *_capture_ring(-122.0, 38.5),
        *_capture_corners(-121.996, 38.5),
    ]

    fit = build_boundary_fit_analysis(points, boundaries)

    assert fit is not None
    assert fit["footprint_segment_count"] == 2
    assert fit["point_filter"]["excluded_point_count"] == 0
    assert fit["contained_field_blocks"] == ["shared"]
    assert fit["contained_route_boundaries"] == ["shared"]
    assert fit["smallest_contained_field_block"]["boundary_type"] == "vineyard_block"
    assert fit["smallest_contained_route_boundary"]["boundary_type"] == "ugcs_route_boundary"


def test_boundary_fit_trims_known_home_block_points_at_sequence_start() -> None:
    """A few leading H2/H4/I samples do not expand a different field's footprint."""

    polygons = {
        "F": [_square(-122.0, 38.5, 0.00004)],
        "H4": [_square(-122.0005, 38.5, 0.00004)],
    }
    points = [
        (-122.00051, 38.5),
        (-122.00049, 38.5),
        *_capture_ring(-122.0, 38.5)[:6],
        (-122.0, 38.5),
    ]

    fit = build_boundary_fit_analysis(points, _boundaries(polygons))

    assert fit is not None
    assert fit["contained_field_blocks"] == ["F"]
    assert fit["footprint_point_count"] == 7
    assert fit["point_filter"]["excluded_ranges"] == [
        {
            "start_index": 0,
            "end_index": 1,
            "point_count": 2,
            "reason": "home_block_endpoint",
        }
    ]


def _square(lon: float, lat: float, radius: float) -> list[tuple[float, float]]:
    """Return a closed square ring centered on one point."""

    corners = [
        (lon - radius, lat - radius),
        (lon + radius, lat - radius),
        (lon + radius, lat + radius),
        (lon - radius, lat + radius),
    ]
    return [*corners, corners[0]]


def _boundaries(
    block_polygons: dict[str, list[list[tuple[float, float]]]],
) -> SpatialBoundaryPolygons:
    """Wrap block polygons as vineyard-only boundaries, with no route boundaries."""

    return SpatialBoundaryPolygons.vineyard_only(block_polygons)


def _capture_ring(lon: float, lat: float) -> list[tuple[float, float]]:
    """Return a small closed capture ring centered on one point."""

    radius = 0.00008
    return [
        (lon - radius, lat - radius),
        (lon, lat - radius),
        (lon + radius, lat - radius),
        (lon + radius, lat + radius),
        (lon, lat + radius),
        (lon - radius, lat + radius),
        (lon - radius, lat),
        (lon + radius, lat),
    ]


def _capture_corners(lon: float, lat: float) -> list[tuple[float, float]]:
    """Return four footprint corners plus one interior boundary-evidence point."""

    radius = 0.00008
    return [
        (lon - radius, lat - radius),
        (lon + radius, lat - radius),
        (lon + radius, lat + radius),
        (lon - radius, lat + radius),
        (lon, lat),
    ]
