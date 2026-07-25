"""Tests for map ingestion spatial assignment helpers."""

from __future__ import annotations

from pathlib import Path
from zipfile import ZipFile

import map.ingestion.spatial_assignment as spatial_assignment_module
from map.ingestion.spatial_assignment import (
    assign_points_to_block,
    candidate_block_id_for_assignment,
)
from map.ingestion.spatial_capture_context import SpatialCaptureContext
from map.ingestion.spatial_kml import parse_kml_polygons
from scripts.ihv_sorter.kml_blocks import blocks_for_point


def test_spatial_assignment_exposes_only_assignment_apis() -> None:
    """Keep delegated geometry and payload helpers off the assignment owner surface."""

    assert spatial_assignment_module.__all__ == [
        "assign_points_to_block",
        "candidate_block_id_for_assignment",
    ]
    for name in {
        "AUTO_SORT_ASSIGNMENT_CONFIDENCES",
        "BlockPolygons",
        "Coordinate",
        "Mapping",
        "Sequence",
        "SpatialCaptureContext",
        "best_fit_suggestion",
        "build_best_fit_analysis",
        "build_block_assignment",
        "build_block_bounds",
        "build_review_assignment",
        "count_point_block_hits",
        "is_route_boundary",
        "is_weak_route_boundary_best_fit",
        "nearest_block_across_points",
        "ranked_block_counts",
        "split_takeoff_landing_outlier_counts",
        "valid_lon_lat_points",
    }:
        assert not hasattr(spatial_assignment_module, name)


M3M_MULTISPECTRAL_CONTEXT = SpatialCaptureContext.from_values(
    source="m3m",
    asset_class="drone_multispectral",
    modality="multispectral",
    average_altitude_m=80.0,
    altitude_summary={
        "altitude_count": 1,
        "average_altitude_m": 80.0,
        "altitude_reference": "relative",
        "altitude_reference_counts": {"relative": 1},
    },
)
LOW_ALTITUDE_M3M_MULTISPECTRAL_CONTEXT = SpatialCaptureContext.from_values(
    source="m3m",
    asset_class="drone_multispectral",
    modality="multispectral",
    average_altitude_m=50.0,
    altitude_summary={
        "altitude_count": 1,
        "average_altitude_m": 50.0,
        "altitude_reference": "relative",
        "altitude_reference_counts": {"relative": 1},
    },
)
MINI_RGB_CONTEXT = SpatialCaptureContext.from_values(
    source="mini",
    asset_class="drone_rgb_image",
    modality="rgb",
)
I360_CONTEXT = SpatialCaptureContext.from_values(
    source="i360",
    asset_class="i360_row_video",
    modality="i360",
)


def test_assign_points_to_block_from_single_polygon() -> None:
    """GPS points inside one block produce a high-confidence assignment."""

    polygons = {
        "H4": [[(-122.41, 38.49), (-122.39, 38.49), (-122.39, 38.51), (-122.41, 38.51)]]
    }

    assignment = assign_points_to_block(
        [(-122.4001, 38.5001), (-122.4002, 38.5002)],
        polygons,
        boundary_source="fixture",
    )

    assert assignment == {
        "assignment_confidence": "high",
        "assignment_method": "gps_polygon_intersection",
        "block_counts": {"H4": 2},
        "block_id": "H4",
        "boundary_source": "fixture",
        "point_count": 2,
        "reasons": [],
        "suggested_block_id": "H4",
        "unmatched_point_count": 0,
    }


def test_assign_points_to_block_keeps_multi_block_hits_in_review() -> None:
    """Multi-block GPS evidence should not auto-route a destructive sorting candidate."""

    polygons = {
        "A": [[(-122.42, 38.49), (-122.40, 38.49), (-122.40, 38.51), (-122.42, 38.51)]],
        "B": [[(-122.40, 38.49), (-122.38, 38.49), (-122.38, 38.51), (-122.40, 38.51)]],
    }

    assignment = assign_points_to_block(
        [(-122.4100, 38.5000), (-122.3900, 38.5000), (-122.4101, 38.5001)],
        polygons,
    )

    assert assignment["assignment_confidence"] == "needs_review"
    assert assignment["assignment_method"] == "multi_block_gps_intersection"
    assert assignment["block_id"] is None
    assert assignment["suggested_block_id"] == "A"
    assert assignment["reasons"] == ["GPS points intersect multiple blocks"]


def test_i360_majority_gps_hits_assign_one_block() -> None:
    """I360 videos route to their sole majority GPS block instead of splitting."""

    polygons = {
        "A": [[(-122.42, 38.49), (-122.40, 38.49), (-122.40, 38.51), (-122.42, 38.51)]],
        "B": [[(-122.40, 38.49), (-122.38, 38.49), (-122.38, 38.51), (-122.40, 38.51)]],
    }

    assignment = assign_points_to_block(
        [(-122.4100, 38.5000), (-122.4101, 38.5001), (-122.3900, 38.5000)],
        polygons,
        capture_context=I360_CONTEXT,
    )

    assert assignment["assignment_confidence"] == "high"
    assert assignment["assignment_method"] == "i360_majority_gps_polygon_intersection"
    assert assignment["block_id"] == "A"
    assert assignment["block_counts"] == {"A": 2, "B": 1}
    assert candidate_block_id_for_assignment(assignment) == "A"


def test_i360_needs_a_majority_of_all_gps_points() -> None:
    """A few in-block I360 hits cannot outweigh mostly outside-polygon GPS."""

    polygons = {
        "A": [[(-122.42, 38.49), (-122.40, 38.49), (-122.40, 38.51), (-122.42, 38.51)]],
        "B": [[(-122.40, 38.49), (-122.38, 38.49), (-122.38, 38.51), (-122.40, 38.51)]],
    }

    assignment = assign_points_to_block(
        [(-122.4100, 38.5000), (-122.3900, 38.5000), (-122.3600, 38.5000)] * 2,
        polygons,
        capture_context=I360_CONTEXT,
    )

    assert assignment["assignment_confidence"] == "needs_review"
    assert assignment["assignment_method"] == "tied_gps_block_counts"
    assert assignment["block_id"] is None


def test_assign_points_to_block_best_fit_prefers_field_block_over_route_boundary() -> None:
    """A single field block should not be hidden by an overlapping UgCS route boundary."""

    polygons = {
        "Big 1/Still boundary": [
            [(-122.43, 38.48), (-122.38, 38.48), (-122.38, 38.52), (-122.43, 38.52)]
        ],
        "H5": [[(-122.41, 38.49), (-122.39, 38.49), (-122.39, 38.51), (-122.41, 38.51)]],
    }

    assignment = assign_points_to_block(
        [(-122.4001, 38.5001), (-122.4002, 38.5002)],
        polygons,
        capture_context=M3M_MULTISPECTRAL_CONTEXT,
    )

    assert assignment["assignment_method"] == "tied_gps_block_counts"
    assert assignment["block_id"] is None
    assert assignment["suggested_block_id"] == "H5"
    assert assignment["best_fit"]["block_id"] == "H5"
    assert assignment["best_fit"]["boundary_kind"] == "field_block"
    assert assignment["best_fit"]["confidence"] == "high"


def test_assign_points_to_block_best_fit_selects_route_when_no_field_dominates() -> None:
    """A multi-field set can fit a UgCS route boundary better than either field block."""

    polygons = {
        "Big 1/Still boundary": [
            [(-122.46, 38.48), (-122.38, 38.48), (-122.38, 38.52), (-122.46, 38.52)]
        ],
        "H4": [[(-122.45, 38.49), (-122.43, 38.49), (-122.43, 38.51), (-122.45, 38.51)]],
        "H5": [[(-122.41, 38.49), (-122.39, 38.49), (-122.39, 38.51), (-122.41, 38.51)]],
    }

    assignment = assign_points_to_block(
        [
            (-122.4401, 38.5001),
            (-122.4402, 38.5002),
            (-122.4001, 38.5001),
            (-122.4002, 38.5002),
        ],
        polygons,
        capture_context=M3M_MULTISPECTRAL_CONTEXT,
    )

    assert assignment["assignment_method"] == "multi_block_gps_intersection"
    assert assignment["block_id"] is None
    assert assignment["suggested_block_id"] == "Big 1/Still boundary"
    assert assignment["best_fit"]["block_id"] == "Big 1/Still boundary"
    assert assignment["best_fit"]["boundary_kind"] == "route_boundary"
    assert assignment["best_fit"]["field_block_counts"] == {"H4": 2, "H5": 2}


def test_assign_points_to_block_filters_big_route_boundaries_for_mini_sets() -> None:
    """Big-number route boundaries should not affect mini or i360 block assignment."""

    polygons = {
        "Big 1/Still boundary": [
            [(-122.43, 38.48), (-122.38, 38.48), (-122.38, 38.52), (-122.43, 38.52)]
        ],
        "H5": [[(-122.41, 38.49), (-122.39, 38.49), (-122.39, 38.51), (-122.41, 38.51)]],
    }

    assignment = assign_points_to_block(
        [(-122.4001, 38.5001), (-122.4002, 38.5002)],
        polygons,
        capture_context=MINI_RGB_CONTEXT,
    )

    assert assignment["assignment_method"] == "gps_polygon_intersection"
    assert assignment["block_id"] == "H5"
    assert assignment["block_counts"] == {"H5": 2}
    assert "best_fit" not in assignment

    i360_assignment = assign_points_to_block(
        [(-122.4001, 38.5001), (-122.4002, 38.5002)],
        polygons,
        capture_context=I360_CONTEXT,
    )

    assert i360_assignment["assignment_method"] == "gps_polygon_intersection"
    assert i360_assignment["block_id"] == "H5"
    assert i360_assignment["block_counts"] == {"H5": 2}
    assert "best_fit" not in i360_assignment


def test_assign_points_to_block_filters_big_routes_without_high_agl_altitude() -> None:
    """M3M multispectral sets need >50 m average altitude to use Big routes."""

    polygons = {
        "Big 1/Still boundary": [
            [(-122.43, 38.48), (-122.38, 38.48), (-122.38, 38.52), (-122.43, 38.52)]
        ],
        "H5": [[(-122.41, 38.49), (-122.39, 38.49), (-122.39, 38.51), (-122.41, 38.51)]],
    }

    assignment = assign_points_to_block(
        [(-122.4001, 38.5001), (-122.4002, 38.5002)],
        polygons,
        capture_context=LOW_ALTITUDE_M3M_MULTISPECTRAL_CONTEXT,
    )

    assert assignment["assignment_method"] == "gps_polygon_intersection"
    assert assignment["block_id"] == "H5"
    assert assignment["block_counts"] == {"H5": 2}
    assert "best_fit" not in assignment


def test_dominant_route_boundary_is_not_sorting_candidate_block() -> None:
    """Route boundary matches are report evidence, not canonical sorting blocks."""

    polygons = {
        "Big 2/Still boundary": [
            [(-122.45, 38.49), (-122.43, 38.49), (-122.43, 38.51), (-122.45, 38.51)]
        ],
    }

    assignment = assign_points_to_block(
        [(-122.4401, 38.5001), (-122.4402, 38.5002)],
        polygons,
        capture_context=M3M_MULTISPECTRAL_CONTEXT,
    )

    assert assignment["assignment_confidence"] == "high"
    assert assignment["assignment_method"] == "gps_polygon_intersection"
    assert assignment["block_id"] == "Big 2/Still boundary"
    assert assignment["best_fit"]["boundary_kind"] == "route_boundary"
    assert candidate_block_id_for_assignment(assignment) is None


def test_weak_single_route_boundary_stays_in_review() -> None:
    """Sparse route-boundary hits should not become ready sorting candidates."""

    polygons = {
        "Big 2/Still boundary": [
            [(-122.45, 38.49), (-122.43, 38.49), (-122.43, 38.51), (-122.45, 38.51)]
        ],
    }
    points = [(-122.4401, 38.5001), *[(-122.4001, 38.5001)] * 99]

    assignment = assign_points_to_block(
        points,
        polygons,
        capture_context=M3M_MULTISPECTRAL_CONTEXT,
    )

    assert assignment["assignment_confidence"] == "needs_review"
    assert assignment["assignment_method"] == "weak_route_boundary_fit"
    assert assignment["block_id"] is None
    assert assignment["suggested_block_id"] == "Big 2/Still boundary"
    assert assignment["best_fit"]["block_id"] == "Big 2/Still boundary"
    assert assignment["best_fit"]["confidence"] == "low"
    assert candidate_block_id_for_assignment(assignment) is None


def test_assign_points_to_block_ignores_tiny_takeoff_landing_block_outliers() -> None:
    """Tiny H2/H4/I tails should not make an otherwise clean flight mixed."""

    polygons = {
        "H4": [[(-122.45, 38.49), (-122.43, 38.49), (-122.43, 38.51), (-122.45, 38.51)]],
        "H5": [[(-122.41, 38.49), (-122.39, 38.49), (-122.39, 38.51), (-122.41, 38.51)]],
    }
    h5_points = [(-122.4001, 38.5001)] * 119
    h4_takeoff_point = [(-122.4401, 38.5001)]

    assignment = assign_points_to_block(h5_points + h4_takeoff_point, polygons)

    assert assignment["assignment_confidence"] == "high"
    assert assignment["assignment_method"] == "gps_polygon_intersection"
    assert assignment["block_id"] == "H5"
    assert assignment["block_counts"] == {"H5": 119}
    assert assignment["ignored_block_counts"] == {"H4": 1}
    assert assignment["ignored_block_outlier_threshold_ratio"] == 0.01


def test_assign_points_to_block_keeps_one_percent_takeoff_landing_hits_in_review() -> None:
    """The takeoff/landing outlier rule is strict and only applies below 1%."""

    polygons = {
        "H4": [[(-122.45, 38.49), (-122.43, 38.49), (-122.43, 38.51), (-122.45, 38.51)]],
        "H5": [[(-122.41, 38.49), (-122.39, 38.49), (-122.39, 38.51), (-122.41, 38.51)]],
    }
    h5_points = [(-122.4001, 38.5001)] * 99
    h4_takeoff_point = [(-122.4401, 38.5001)]

    assignment = assign_points_to_block(h5_points + h4_takeoff_point, polygons)

    assert assignment["assignment_confidence"] == "needs_review"
    assert assignment["assignment_method"] == "multi_block_gps_intersection"
    assert assignment["block_id"] is None
    assert assignment["block_counts"] == {"H4": 1, "H5": 99}
    assert "ignored_block_counts" not in assignment


def test_assign_points_to_block_applies_outlier_ratio_to_combined_tail() -> None:
    """Multiple tiny launch/landing blocks are compared as one combined tail."""

    polygons = {
        "H2": [[(-122.48, 38.49), (-122.46, 38.49), (-122.46, 38.51), (-122.48, 38.51)]],
        "H4": [[(-122.45, 38.49), (-122.43, 38.49), (-122.43, 38.51), (-122.45, 38.51)]],
        "H5": [[(-122.41, 38.49), (-122.39, 38.49), (-122.39, 38.51), (-122.41, 38.51)]],
    }
    h5_points = [(-122.4001, 38.5001)] * 198
    launch_landing_points = [(-122.4701, 38.5001), (-122.4401, 38.5001)]

    assignment = assign_points_to_block(h5_points + launch_landing_points, polygons)

    assert assignment["assignment_confidence"] == "needs_review"
    assert assignment["assignment_method"] == "multi_block_gps_intersection"
    assert assignment["block_counts"] == {"H2": 1, "H4": 1, "H5": 198}
    assert "ignored_block_counts" not in assignment


def test_assign_points_to_block_uses_shared_nearest_block_geometry() -> None:
    """GPS points outside polygons still receive a nearest-block review suggestion."""

    polygons = {
        "H4": [[(-122.41, 38.49), (-122.39, 38.49), (-122.39, 38.51), (-122.41, 38.51)]]
    }

    assignment = assign_points_to_block([(-122.38, 38.52)], polygons)

    assert assignment["assignment_method"] == "nearest_block_review"
    assert assignment["suggested_block_id"] == "H4"
    assert assignment["nearest_block"] == "H4"
    assert assignment["nearest_block_distance_m"] > 0


def test_parse_kml_polygons_loads_block_files(tmp_path: Path) -> None:
    """KML block fixtures load into the same polygon shape used by assignment."""

    (tmp_path / "B_North.kml").write_text(
        """
        <kml>
          <Document>
            <name>B North.kml</name>
            <Placemark>
              <Polygon>
                <outerBoundaryIs>
                  <LinearRing>
                    <coordinates>
                      -122.41,38.49,0 -122.39,38.49,0
                      -122.39,38.51,0 -122.41,38.51,0
                    </coordinates>
                  </LinearRing>
                </outerBoundaryIs>
              </Polygon>
            </Placemark>
          </Document>
        </kml>
        """,
        encoding="utf-8",
    )

    polygons = parse_kml_polygons(tmp_path)

    assert sorted(polygons) == ["B North"]
    assert blocks_for_point(-122.4001, 38.5001, polygons) == ["B North"]


def test_parse_kml_polygons_loads_block_placemarks_from_kmz(tmp_path: Path) -> None:
    """The current KMZ boundary source is parsed from polygon placemarks."""

    kmz_path = tmp_path / "IHV.kmz"
    doc_kml = """
    <kml>
      <Document>
        <Placemark>
          <name>Sensor Point</name>
          <Point><coordinates>-122.4,38.5,0</coordinates></Point>
        </Placemark>
        <Placemark>
          <name>H4</name>
          <Polygon>
            <outerBoundaryIs>
              <LinearRing>
                <coordinates>
                  -122.41,38.49,0 -122.39,38.49,0
                  -122.39,38.51,0 -122.41,38.51,0
                </coordinates>
              </LinearRing>
            </outerBoundaryIs>
          </Polygon>
        </Placemark>
      </Document>
    </kml>
    """
    with ZipFile(kmz_path, "w") as archive:
        archive.writestr("doc.kml", doc_kml)

    polygons = parse_kml_polygons(kmz_path)

    assert sorted(polygons) == ["H4"]
    assert blocks_for_point(-122.4001, 38.5001, polygons) == ["H4"]


def test_current_ihv_kmz_loads_block_boundaries() -> None:
    """Keep map ingestion pointed at the checked-in current vineyard KMZ."""

    polygons = parse_kml_polygons(Path("GIS/IHV-2026-06-24.kmz"))

    assert len(polygons) >= 30
    assert "H4" in polygons
    assert "Sensor Point" not in polygons
