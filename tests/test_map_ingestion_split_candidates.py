"""Tests for report-level split-candidate detection."""

from __future__ import annotations

from map.ingestion.split_candidates import build_split_candidate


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
        block_polygons=_split_polygons(),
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
                        [-122.4401, 38.5001],
                        [-122.4402, 38.5002],
                    ]
                },
            }
        ],
        block_polygons={
            **_split_polygons(),
            "Big 1/Still boundary": [
                [
                    (-122.46, 38.48),
                    (-122.38, 38.48),
                    (-122.38, 38.52),
                    (-122.46, 38.52),
                ]
            ],
        },
        spatial_assignment={
            "assignment_method": "multi_block_gps_intersection",
            "block_counts": {"Big 1/Still boundary": 4, "H4": 2, "H5": 2},
            "block_id": None,
        },
    )

    assert candidate is not None
    assert candidate["blocks"] == ["H4", "H5"]
    assert [section["block_id"] for section in candidate["sections"]] == ["H4", "H5"]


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
        block_polygons=_split_polygons(),
        spatial_assignment={
            "assignment_method": "multi_block_gps_intersection",
            "block_counts": {"H4": 2, "H5": 2},
            "block_id": None,
        },
    )

    assert candidate is None


def _split_polygons() -> dict[str, list[list[tuple[float, float]]]]:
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
