"""Tests for report-level split-candidate detection."""

from __future__ import annotations

from map.ingestion.spatial_capture_context import SpatialCaptureContext
from map.ingestion.spatial_kml import SpatialBoundaryPolygons
from map.ingestion.split_candidates import build_split_candidate
from map.ingestion.split_candidate_policy import SplitCandidatePolicy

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
I360_CONTEXT = SpatialCaptureContext.from_values(
    source="i360",
    asset_class="i360_row_video",
    modality="360",
)


def test_build_split_candidate_detects_contiguous_block_sections() -> None:
    """Ordered multi-block GPS evidence should produce a split review candidate."""

    candidate = build_split_candidate(
        [
            {
                "relative_path": "H4/2026-03-25/m3m/DJI_001/flight.SRT",
                "filename_metadata": {},
                "sidecar_gps_metadata": {
                    "points": [
                        [-122.4001, 38.5001],
                        [-122.4002, 38.5002],
                        [-122.4401, 38.5001],
                        [-122.4402, 38.5002],
                    ]
                },
            }
        ],
        spatial_boundaries=_boundaries(_split_polygons()),
        spatial_assignment={
            "assignment_method": "multi_block_gps_intersection",
            "block_counts": {"H4": 2, "H5": 2},
            "block_id": None,
        },
    )

    assert candidate is not None
    assert candidate["action"] == "split_block"
    assert candidate["blocks"] == ["H4", "H5"]
    assert candidate["overlap_ratio"] == 0.0
    assert candidate["section_count"] == 2
    assert [section["block_id"] for section in candidate["sections"]] == ["H4", "H5"]
    assert candidate["candidate"] is False
    assert candidate["potential_candidate"] is True
    assert candidate["requires_adjacent_set_context_blocks"] == ["H4", "H5"]


def test_build_split_candidate_requires_independently_contained_route_footprints() -> None:
    """Two complete ordered route footprints produce an actionable split candidate."""

    polygons = {
        "H4": [
            [(-122.402, 38.498), (-122.398, 38.498), (-122.398, 38.502), (-122.402, 38.502)]
        ],
        "H5": [
            [(-122.442, 38.498), (-122.438, 38.498), (-122.438, 38.502), (-122.442, 38.502)]
        ],
    }
    points = [
        [-122.403, 38.497],
        [-122.397, 38.497],
        [-122.397, 38.503],
        [-122.4005, 38.4995],
        [-122.3995, 38.5005],
        [-122.403, 38.503],
        [-122.403, 38.500],
        [-122.443, 38.497],
        [-122.437, 38.497],
        [-122.4405, 38.4995],
        [-122.4395, 38.5005],
        [-122.437, 38.503],
        [-122.443, 38.503],
    ]

    candidate = build_split_candidate(
        [
            {
                "relative_path": "H4/2026-03-25/m3m/DJI_001/flight.SRT",
                "filename_metadata": {},
                "sidecar_gps_metadata": {"points": points},
            }
        ],
        spatial_boundaries=_boundaries(polygons),
        spatial_assignment={
            "assignment_method": "gps_footprint_contains_field_block",
            "block_counts": {"H4": 2, "H5": 2},
            "block_id": "H4",
        },
    )

    assert candidate is not None
    assert candidate["candidate"] is True
    assert candidate["route_boundary_verified"] is True
    assert candidate["requires_adjacent_set_context_blocks"] == []
    assert [
        section["route_footprint"]["target_boundary_contained"]
        for section in candidate["sections"]
    ] == [True, True]


def test_build_split_candidate_suppresses_dominant_field_block_flicker() -> None:
    """Small adjacent-block blips should not turn a >95% field fit into split rows."""

    block_sequence = (
        ["H4"] * 80 + ["H5"] + ["H4"] * 5 + ["H5"] + ["H4"] * 5 + ["H5"] + ["H4"] * 5 + ["H5"]
    )

    candidate = build_split_candidate(
        [
            {
                "relative_path": "H4/2026-03-25/m3m/DJI_001/flight.SRT",
                "filename_metadata": {},
                "sidecar_gps_metadata": {
                    "points": _points_for_blocks(block_sequence),
                },
            }
        ],
        spatial_boundaries=_boundaries(_split_polygons()),
        spatial_assignment={
            "assignment_method": "multi_block_gps_intersection",
            "block_counts": {"H4": 95, "H5": 4},
            "block_id": None,
        },
    )

    assert candidate is None


def test_build_split_candidate_rejects_i360_context() -> None:
    """I360 row captures should never generate split candidates."""

    candidate = build_split_candidate(
        [
            {
                "relative_path": "I360/20260602_120557_001/video.insv",
                "filename_metadata": {},
                "sidecar_gps_metadata": {
                    "points": [
                        [-122.4001, 38.5001],
                        [-122.4002, 38.5002],
                        [-122.4401, 38.5001],
                        [-122.4402, 38.5002],
                    ]
                },
            }
        ],
        spatial_boundaries=_boundaries(_split_polygons()),
        spatial_assignment={
            "assignment_method": "multi_block_gps_intersection",
            "block_counts": {"H4": 2, "H5": 2},
            "block_id": None,
        },
        capture_context=I360_CONTEXT,
    )

    assert candidate is None


def test_build_split_candidate_rejects_more_than_three_sections() -> None:
    """Repeated scan-pattern sections are not actionable split candidates."""

    candidate = build_split_candidate(
        [
            {
                "relative_path": "M3M/DJI_001/flight.SRT",
                "filename_metadata": {},
                "sidecar_gps_metadata": {
                    "points": [
                        [-122.4001, 38.5001],
                        [-122.4401, 38.5001],
                        [-122.4002, 38.5002],
                        [-122.4402, 38.5002],
                    ]
                },
            }
        ],
        spatial_boundaries=_boundaries(_split_polygons()),
        spatial_assignment={
            "assignment_method": "multi_block_gps_intersection",
            "block_counts": {"H4": 2, "H5": 2},
            "block_id": None,
        },
        policy=SplitCandidatePolicy(max_overlap_ratio=0.5),
    )

    assert candidate is None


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


def test_build_split_candidate_ignores_small_home_point_context() -> None:
    """Tiny home-point runs should be duplicated with splits, not become split blocks."""

    candidate = build_split_candidate(
        [
            *_media_files("M3M/DJI_001", 5),
            {
                "relative_path": "M3M/DJI_001/DJI_001_Timestamp.MRK",
                "role": "sidecar",
                "filename_metadata": {},
                "sidecar_gps_metadata": {
                    "points": [
                        [0.5, 0.5],
                        [0.6, 0.5],
                        [5.5, 0.5],
                        [10.5, 0.5],
                        [10.6, 0.5],
                    ]
                },
            },
        ],
        spatial_boundaries=_boundaries(
            {
                "G": [[(0, 0), (1, 0), (1, 1), (0, 1)]],
                "H2": [[(5, 0), (6, 0), (6, 1), (5, 1)]],
                "N": [[(10, 0), (11, 0), (11, 1), (10, 1)]],
            }
        ),
        spatial_assignment={
            "assignment_method": "multi_block_gps_intersection",
            "block_counts": {"G": 2, "H2": 1, "N": 2},
            "block_id": None,
        },
    )

    assert candidate is not None
    assert candidate["blocks"] == ["G", "N"]
    assert candidate["context_block_counts"] == {"H2": 1}
    assert candidate["shared_context"]["media_file_count"] == 1
    assert candidate["duplicated_sidecar_file_count"] == 1
    assert [section["block_id"] for section in candidate["sections"]] == ["G", "N"]
    assert candidate["sections"][0]["start_file"].endswith("DJI_20260303150001_0001_D.JPG")
    assert candidate["sections"][0]["end_file"].endswith("DJI_20260303150002_0002_D.JPG")
    assert candidate["sections"][1]["start_file"].endswith("DJI_20260303150004_0004_D.JPG")
    assert candidate["sections"][1]["end_file"].endswith("DJI_20260303150005_0005_D.JPG")


def test_build_split_candidate_rejects_high_overlap_revisits() -> None:
    """Alternating block evidence is more likely truly mixed than a clean split."""

    candidate = build_split_candidate(
        [
            {
                "relative_path": "H4/2026-03-25/m3m/DJI_001/flight.SRT",
                "filename_metadata": {},
                "sidecar_gps_metadata": {
                    "points": [
                        [-122.4001, 38.5001],
                        [-122.4401, 38.5001],
                        [-122.4002, 38.5002],
                        [-122.4402, 38.5002],
                    ]
                },
            }
        ],
        spatial_boundaries=_boundaries(_split_polygons()),
        spatial_assignment={
            "assignment_method": "multi_block_gps_intersection",
            "block_counts": {"H4": 2, "H5": 2},
            "block_id": None,
        },
    )

    assert candidate is None


def test_build_split_candidate_uses_custom_overlap_policy() -> None:
    """Callers can tune thresholds through one policy object when needed."""

    candidate = build_split_candidate(
        [
            {
                "relative_path": "H4/2026-03-25/m3m/DJI_001/flight.SRT",
                "filename_metadata": {},
                "sidecar_gps_metadata": {
                    "points": [
                        [-122.4001, 38.5001],
                        [-122.4401, 38.5001],
                        [-122.4002, 38.5002],
                        [-122.4402, 38.5002],
                    ]
                },
            }
        ],
        spatial_boundaries=_boundaries(_split_polygons()),
        spatial_assignment={
            "assignment_method": "multi_block_gps_intersection",
            "block_counts": {"H4": 2, "H5": 2},
            "block_id": None,
        },
        policy=SplitCandidatePolicy(max_overlap_ratio=0.5, max_split_section_count=4),
    )

    assert candidate is not None
    assert candidate["overlap_ratio"] == 0.5
    assert candidate["section_count"] == 4


def test_build_split_candidate_marks_nonadjacent_contained_fields() -> None:
    """Disconnected fully contained fields are split candidates without ordered points."""

    candidate = build_split_candidate(
        [],
        spatial_boundaries=_boundaries(_split_polygons()),
        spatial_assignment={
            "assignment_method": "multi_block_boundary_containment",
            "block_counts": {},
            "block_id": None,
            "boundary_fit": {
                "contained_field_blocks": ["H4", "H5"],
                "contained_field_block_components": [["H4"], ["H5"]],
            },
        },
    )

    assert candidate == {
        "action": "split_block",
        "candidate": True,
        "boundary_fit_only": True,
        "blocks": ["H4", "H5"],
        "block_components": [["H4"], ["H5"]],
        "section_count": 0,
        "sections": [],
        "message": (
            "GPS footprint fully contains physically nonadjacent field blocks; "
            "split review required: H4, H5"
        ),
    }


def _split_polygons() -> dict[str, list[list[tuple[float, float]]]]:
    """Return two adjacent block polygons that a capture can straddle."""

    return {
        "H4": [
            [
                (-122.41, 38.49),
                (-122.39, 38.49),
                (-122.39, 38.51),
                (-122.41, 38.51),
            ]
        ],
        "H5": [
            [
                (-122.45, 38.49),
                (-122.43, 38.49),
                (-122.43, 38.51),
                (-122.45, 38.51),
            ]
        ],
    }


def _boundaries(
    block_polygons: dict[str, list[list[tuple[float, float]]]],
    *,
    route_boundary_polygons: dict[str, list[list[tuple[float, float]]]] | None = None,
) -> SpatialBoundaryPolygons:
    """Build boundaries from block polygons, with optional route boundaries."""

    return SpatialBoundaryPolygons(
        vineyard_blocks=block_polygons,
        ugcs_route_boundaries=route_boundary_polygons or {},
    )


def _points_for_blocks(block_ids: list[str]) -> list[list[float]]:
    points = {
        "H4": [-122.4001, 38.5001],
        "H5": [-122.4401, 38.5001],
    }
    return [points[block_id] for block_id in block_ids]


def _media_files(parent: str, count: int) -> list[dict[str, object]]:
    """Build a run of sequential drone media files under one set parent."""

    return [
        {
            "relative_path": (f"{parent}/DJI_202603031500{index:02d}_{index:04d}_D.JPG"),
            "file_name": f"DJI_202603031500{index:02d}_{index:04d}_D.JPG",
            "role": "media",
            "media_kind": "image",
            "filename_metadata": {
                "date_token": "20260303",
                "time_token": f"1500{index:02d}",
            },
        }
        for index in range(1, count + 1)
    ]
