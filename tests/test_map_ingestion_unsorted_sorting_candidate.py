"""Tests for unsorted intake sorting-candidate destination planning."""

from __future__ import annotations

from map.ingestion.unsorted_sorting_candidate import build_sorting_candidate


def test_build_sorting_candidate_uses_review_segments_when_block_or_date_missing() -> None:
    """Use review path segments and explicit reasons when routing metadata is incomplete."""

    candidate = build_sorting_candidate(
        "ihv-cenic",
        "IHV_UPLOAD/_sorted_data/BLOCKS",
        block_id=None,
        capture_date=None,
        source="m3m",
        set_name="DJI_202603251450_001",
        classification={"confidence": "needs_review", "reasons": ["classification pending"]},
    )

    assert candidate == {
        "status": "needs_review",
        "destination_prefix": (
            "IHV_UPLOAD/_sorted_data/BLOCKS/_review/_unknown_date/m3m/DJI_202603251450_001/"
        ),
        "destination_uri": (
            "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/_review/_unknown_date/"
            "m3m/DJI_202603251450_001/"
        ),
        "block_id": None,
        "capture_date": None,
        "source": "m3m",
        "set_name": "DJI_202603251450_001",
        "reasons": [
            "classification pending",
            "block assignment requires GPS/GIS classification",
            "capture date requires metadata extraction or review",
        ],
    }


def test_build_sorting_candidate_keeps_route_boundary_match_in_review() -> None:
    """Route boundaries are not valid canonical block IDs for ready sorted destinations."""

    candidate = build_sorting_candidate(
        "ihv-cenic",
        "IHV_UPLOAD/_sorted_data/BLOCKS",
        block_id=None,
        capture_date="2026-06-03",
        source="m3m",
        set_name="DJI_202606031532_007",
        classification={
            "asset_class": "drone_multispectral",
            "confidence": "ready",
            "modality": "multispectral",
            "reasons": [],
        },
        spatial_assignment={
            "assignment_confidence": "high",
            "assignment_method": "gps_polygon_intersection",
            "block_id": "Big 2/Still boundary",
            "reasons": [],
        },
    )

    assert candidate == {
        "status": "needs_review",
        "destination_prefix": (
            "IHV_UPLOAD/_sorted_data/BLOCKS/_review/2026-06-03/m3m/"
            "DJI_202606031532_007/"
        ),
        "destination_uri": (
            "s3://ihv-cenic/IHV_UPLOAD/_sorted_data/BLOCKS/_review/2026-06-03/"
            "m3m/DJI_202606031532_007/"
        ),
        "block_id": None,
        "capture_date": "2026-06-03",
        "source": "m3m",
        "set_name": "DJI_202606031532_007",
        "reasons": [
            "route boundary Big 2/Still boundary requires field-block review",
        ],
    }
