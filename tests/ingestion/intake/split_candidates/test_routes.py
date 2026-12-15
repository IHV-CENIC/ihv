"""Tests for route eligibility and field precedence in split candidates."""

from __future__ import annotations

from ingestion.spatial.spatial_capture_context import SpatialCaptureContext
from ingestion.intake.split_candidates.report import build_split_candidate
from tests.support.split_candidate_test_support import boundaries as _boundaries
from tests.support.block_polygon_test_support import split_polygons as _split_polygons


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


MINI_RGB_CONTEXT = SpatialCaptureContext.from_values(
    source="mini",
    asset_class="drone_rgb_image",
    modality="rgb",
)


def test_build_split_candidate_prefers_field_sections_over_route_boundaries() -> None:
    """Overlapping route boundaries should not hide field-block split sections."""

    candidate = build_split_candidate(
        [
            {
                "relative_path": "H4/2026-03-25/m3m/DJI_001/flight.SRT",
                "filename_metadata": {},
                "sidecar_gps_metadata": {
                    "points": [
                        [-122.4001, 38.5001],
                        [-122.4002, 38.5002],
                        [-122.4201, 38.5001],
                        [-122.4401, 38.5001],
                        [-122.4402, 38.5002],
                    ]
                },
            }
        ],
        spatial_boundaries=_boundaries(
            _split_polygons(),
            route_boundary_polygons={
                "Big 1/Still boundary": [
                    [
                        (-122.46, 38.48),
                        (-122.38, 38.48),
                        (-122.38, 38.52),
                        (-122.46, 38.52),
                    ]
                ],
            },
        ),
        spatial_assignment={
            "assignment_method": "multi_block_gps_intersection",
            "block_counts": {"H4": 2, "H5": 2},
            "block_id": None,
        },
        capture_context=M3M_MULTISPECTRAL_CONTEXT,
    )

    assert candidate is not None
    assert candidate["blocks"] == ["H4", "H5"]
    assert [section["block_id"] for section in candidate["sections"]] == ["H4", "H5"]
    assert candidate["route_boundary_counts"] == {"Big 1/Still boundary": 1}


def test_build_split_candidate_filters_big_route_boundaries_for_mini_sets() -> None:
    """Big-number route boundaries should not appear in mini split evidence."""

    candidate = build_split_candidate(
        [
            {
                "relative_path": "H4/2026-03-25/mini/DJI_001/flight.SRT",
                "filename_metadata": {},
                "sidecar_gps_metadata": {
                    "points": [
                        [-122.4001, 38.5001],
                        [-122.4002, 38.5002],
                        [-122.4201, 38.5001],
                        [-122.4401, 38.5001],
                        [-122.4402, 38.5002],
                    ]
                },
            }
        ],
        spatial_boundaries=_boundaries(
            _split_polygons(),
            route_boundary_polygons={
                "Big 1/Still boundary": [
                    [
                        (-122.46, 38.48),
                        (-122.38, 38.48),
                        (-122.38, 38.52),
                        (-122.46, 38.52),
                    ]
                ],
            },
        ),
        spatial_assignment={
            "assignment_method": "multi_block_gps_intersection",
            "block_counts": {"H4": 2, "H5": 2},
            "block_id": None,
        },
        capture_context=MINI_RGB_CONTEXT,
    )

    assert candidate is not None
    assert candidate["blocks"] == ["H4", "H5"]
    assert candidate["route_boundary_counts"] == {}
    assert candidate["route_boundary_point_count"] == 0


def test_build_split_candidate_rejects_route_boundary_without_second_field_block() -> None:
    """Route-only gaps inside one field block should not be split targets."""

    candidate = build_split_candidate(
        [
            {
                "relative_path": "H4/2026-03-25/m3m/DJI_001/flight.SRT",
                "filename_metadata": {},
                "sidecar_gps_metadata": {
                    "points": [
                        [-122.4001, 38.5001],
                        [-122.4002, 38.5002],
                        [-122.4201, 38.5001],
                        [-122.4202, 38.5002],
                        [-122.4003, 38.5003],
                        [-122.4004, 38.5004],
                    ]
                },
            }
        ],
        spatial_boundaries=_boundaries(
            _split_polygons(),
            route_boundary_polygons={
                "Big 1/Still boundary": [
                    [
                        (-122.46, 38.48),
                        (-122.38, 38.48),
                        (-122.38, 38.52),
                        (-122.46, 38.52),
                    ]
                ],
            },
        ),
        spatial_assignment={
            "assignment_method": "multi_block_gps_intersection",
            "block_counts": {"H4": 4},
            "route_boundary_counts": {"Big 1/Still boundary": 6},
            "block_id": None,
        },
        capture_context=M3M_MULTISPECTRAL_CONTEXT,
    )

    assert candidate is None
